"""The ARM handoff/file picker must stay clean until the final Wine spawn."""
from contextlib import contextmanager
import itertools
import json
import os
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import launcher_file_picker as picker
import launcher_game_host as host
import launcher_video as video
import launcher_diagnostics as diagnostics
import launcher_process
import launcher_arke_shutdown


class HandoffTests(unittest.TestCase):
    def test_injects_only_final_wine_or_game_host_and_preserves_picker_environment(self):
        for game_mode, fex, arke, returncode in itertools.product((False, True), (False, True), (False, True), (0, 9, 37, -11)):
            with self.subTest(game_mode=game_mode, fex=fex, arke=arke, returncode=returncode), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                ram, game = root / 'verified-ram', root / 'licensed-game'
                ram.mkdir(); game.mkdir()
                image = game / 'probe.exe'; image.write_bytes(b'diagnostic PE fixture')
                if arke:
                    mod = game / 'mods/arke/arke.dll'
                    mod.parent.mkdir(parents=True); mod.touch()
                gdk = root / 'gdk.dll'; gdk.touch()
                helper = root / 'libBlockintoshMetal.dylib'; helper.touch()
                wine, game_host = root / 'runtime/bin/wine', root / 'GameHost'
                native_wine = root / 'runtime/lib/wine/aarch64-unix/wine'
                native_wine.parent.mkdir(parents=True)
                native_wine.touch()
                ntname = '\\??\\Z:' + str(image).replace('/', '\\')
                launched = []

                def run(command, **kwargs):
                    if command[0] == '/usr/sbin/diskutil':
                        result = {'DeviceIdentifier': 'disk-fixture', 'MountPoint': str(ram)}
                    elif command[0] == '/usr/bin/hdiutil':
                        result = {'images': [{'image-path': 'ram://fixture',
                                              'system-entities': [{'dev-entry': '/dev/disk-fixture'}]}]}
                    else:
                        launched.append((command, kwargs))
                        return subprocess.CompletedProcess(command, returncode)
                    return subprocess.CompletedProcess(command, 0, stdout=plistlib.dumps(result))

                def stream(command, **kwargs):
                    launched.append((command, kwargs))
                    if returncode == 9:
                        for line in ('[arke] enabled', '[LeviLamina] Disabling mods...',
                                     '[LeviLamina] Disabling arke v0.1.0',
                                     'mullion: flight record of exception in dxcompiler.dll+0x3ca320 in /game.flight'):
                            kwargs['on_line'](line)
                    return returncode

                @contextmanager
                def file_picker(env):
                    self.assertNotIn('DYLD_INSERT_LIBRARIES', env)
                    self.assertEqual(env[video.HELPER_ENVIRONMENT], str(helper))
                    yield dict(env, BOM_FILE_PICKER_DIR='Z:\\fixture-picker')

                with image.open('rb') as source:
                    events = root / 'launch.events.jsonl'; events.touch()
                    env = {'XODUS_RAMDISK_DIR': str(ram), 'BOM_GAME_DIR': str(game),
                           'BOM_WINE_EXEC': str(wine), 'BOM_GDK_DLL': str(gdk), 'WINEPREFIX': str(root / 'prefix'),
                           'WINE_DLL_FILE_MAP': str(source.fileno()) + ':' + ntname,
                           video.HELPER_ENVIRONMENT: str(helper), 'BOM_METAL_MAX_FPS': '120',
                           'BOM_LAUNCH_EVENTS': str(events), 'BOM_LAUNCH_ATTEMPT': 'fixture',
                           'D3DM_MTL4': '0', 'WINEDEBUG': '-all,+seh,+bomruntime', 'PRIVATE_TOKEN': 'secret'}
                    if fex: env['BOM_CPU_RUNTIME'] = 'metalsharp-fex'
                    if game_mode: env['BOM_GAME_HOST_EXEC'] = str(game_host)
                    with patch.dict(os.environ, env, clear=True), \
                            patch.object(video, 'HELPER', helper), \
                            patch.object(subprocess, 'run', side_effect=run), \
                            patch.object(launcher_process, 'run_streamed', side_effect=stream), \
                            patch.object(launcher_arke_shutdown, 'stop_prefix', return_value=True), \
                            patch.object(picker, 'native_file_picker', file_picker), \
                            patch.object(host, 'executable', return_value=game_host), \
                            patch.object(sys, 'argv', ['wine-handoff.py', ntname]):
                        with self.assertRaises(SystemExit) as exit_code:
                            runpy.run_path(str(ROOT / 'scripts/wine-handoff.py'), run_name='__main__')
                        expected = 0 if arke and returncode == 9 else diagnostics.exit_status(returncode)
                        self.assertEqual(exit_code.exception.code, expected)
                self.assertEqual(len(launched), 1)
                command, options = launched[0]
                self.assertEqual(command[0], str(native_wine if game_mode and fex else
                                                 game_host if game_mode else wine))
                if game_mode and fex:
                    self.assertEqual(command[1:3], ['start.exe', '/exec'])
                    self.assertTrue(command[3].startswith('Z:\\'))
                    self.assertEqual(options['env']['BOM_GAME_HOST_CHAIN'], '1')
                    self.assertEqual(options['env']['BOM_GAME_HOST_EXEC'], str(game_host))
                    self.assertEqual(options['env']['BOM_GAME_HOST_TARGET'], command[3])
                    self.assertEqual(options['env']['WINELOADERNOEXEC'], '1')
                else:
                    self.assertNotIn('start.exe', command)
                self.assertEqual(options['env']['DYLD_INSERT_LIBRARIES'], str(helper))
                self.assertEqual(options['env']['BOM_FILE_PICKER_DIR'], 'Z:\\fixture-picker')
                self.assertEqual(options['env']['BOM_METAL_MAX_FPS'], '120')
                self.assertNotIn(video.HELPER_ENVIRONMENT, options['env'])
                self.assertEqual(options['cwd'], ram / 'BedrockOnMacOS')
                snapshots = [json.loads(line) for line in events.read_text().splitlines()]
                self.assertEqual(snapshots[0]['environment']['DYLD_INSERT_LIBRARIES'], options['env']['DYLD_INSERT_LIBRARIES'])
                self.assertEqual(snapshots[0]['environment']['D3DM_MTL4'], '0')
                self.assertEqual(snapshots[0]['environment']['WINEDEBUG'], '-all,+seh,+bomruntime')
                self.assertNotIn('PRIVATE_TOKEN', snapshots[0]['environment'])
                self.assertEqual(snapshots[1]['returncode'], returncode)
