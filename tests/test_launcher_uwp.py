"""UWP prototype (scripts/launcher_uwp.py): ownership is required, packages are checked, nothing unsafe is unpacked."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import launcher_uwp as uwp


def block_map(files):
    entries = []
    for name, data in files.items():
        blocks = ''.join('<Block Hash="%s"/>' % base64.b64encode(hashlib.sha256(data[i:i + 65536]).digest()).decode()
                         for i in range(0, len(data), 65536))
        entries.append('<File Name="%s" Size="%d" LfhSize="30">%s</File>' % (name.replace('/', '\\'), len(data), blocks))
    return ('<BlockMap xmlns="http://schemas.microsoft.com/appx/2010/blockmap" HashMethod="http://www.w3.org/2001/04/xmlenc#sha256">'
            + ''.join(entries) + '</BlockMap>')


class UWPTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.folder, ignore_errors=True))

    def test_catalogue_keeps_only_well_formed_release_builds(self):
        payload = [['1.19.83.1', '383FA522-5568-48D1-94FA-DD44B31F02B3', 0], ['1.20.0.20', 'aaaaaaaa-5568-48d1-94fa-dd44b31f02b3', 2],
                   ['../1.0', '383fa522-5568-48d1-94fa-dd44b31f02b3', 0], ['1.16.221.1', 'not-an-id', 0],
                   ['1.16.221.1', 'bc9ded47-a0be-4bcd-a008-2f1c247a22ef', 0]]
        response = unittest.mock.MagicMock()
        response.__enter__.return_value = response
        with patch.object(uwp, 'STATE', self.folder), patch.object(uwp, 'fetch', return_value=response), \
                patch('json.load', return_value=payload):
            builds = uwp.catalogue()
        self.assertEqual(builds, [{'version': '1.19.83.1', 'updateId': '383fa522-5568-48d1-94fa-dd44b31f02b3'},
                                  {'version': '1.16.221.1', 'updateId': 'bc9ded47-a0be-4bcd-a008-2f1c247a22ef'}])

    def test_package_names_are_decoded_and_traversal_is_refused(self):
        self.assertEqual(uwp.package_name('data/gui/edit%400.5x.png'), 'data/gui/edit@0.5x.png')
        for name in ('../escape', '/absolute', 'a/%2E%2E/b', 'back\\slash'):
            with self.assertRaises(RuntimeError, msg=name):
                uwp.package_name(name)

    def test_block_map_detects_a_changed_file(self):
        files = {'Minecraft.Windows.exe': os.urandom(70000), 'data/a.txt': b'hello'}
        for name, data in files.items():
            (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_bytes(data)
        (self.folder / 'AppxBlockMap.xml').write_text(block_map(files))
        self.assertEqual(uwp.verify_block_map(self.folder), 2)
        (self.folder / 'data/a.txt').write_bytes(b'hellO')
        with self.assertRaises(RuntimeError):
            uwp.verify_block_map(self.folder)

    def fake_xodus(self, body):
        script = self.folder / ('xodus-%d' % len(list(self.folder.glob('xodus-*'))))
        script.write_text('#!/bin/sh\n' + body)
        script.chmod(0o755)
        return script

    def test_ownership_requires_an_issued_licence_and_deletes_its_keys(self):
        state = self.folder / 'state'
        state.mkdir()
        granted = self.fake_xodus('mkdir -p "$3" && printf k > "$3/key.cik"\n')
        refused = self.fake_xodus('echo "licensing: entitlement not found" >&2; exit 1\n')
        with patch.object(uwp, 'STATE', state):
            uwp.verify_ownership(granted, os.environ.copy())
            self.assertEqual(list(state.iterdir()), [])  # the licence's keys are gone
            with self.assertRaisesRegex(RuntimeError, 'did not issue'):
                uwp.verify_ownership(refused, os.environ.copy())
        empty = self.fake_xodus('exit 0\n')  # success without a licence is not ownership
        with patch.object(uwp, 'STATE', state), self.assertRaises(RuntimeError):
            uwp.verify_ownership(empty, os.environ.copy())

    def test_download_checks_ownership_before_windows_update(self):
        calls = []
        with patch.object(uwp, 'STATE', self.folder / 'state'), patch.object(uwp, 'GAMES', self.folder / 'games'), \
                patch.object(uwp, 'catalogue', return_value=[{'version': '1.19.83.1', 'updateId': '383fa522-5568-48d1-94fa-dd44b31f02b3'}]), \
                patch.object(uwp, 'verify_ownership', side_effect=RuntimeError('not owned')), \
                patch.object(uwp, 'resolve', side_effect=lambda *a: calls.append(a)), patch('builtins.print'):
            with self.assertRaisesRegex(RuntimeError, 'not owned'):
                uwp.download('1.19.83.1', 'xodus', {})
        self.assertEqual(calls, [])

    def test_licence_reaches_the_game_only_when_microsoft_issues_it_now(self):
        with patch('builtins.print'):
            with patch.object(uwp, 'verify_ownership', return_value=None):
                self.assertTrue(uwp.launch_licence('xodus', {}))
            for error in (RuntimeError('Microsoft did not issue a licence (401)'), OSError('no xodus'),
                          __import__('subprocess').TimeoutExpired('xodus', 180)):
                with patch.object(uwp, 'verify_ownership', side_effect=error):
                    self.assertFalse(uwp.launch_licence('xodus', {}))
        game = self.folder / 'build-0.16.1.0'
        build = {'version': '0.16.1.0', 'executable': 'Minecraft.Win10.DX11.exe'}
        for licensed in (True, False):
            seen = {}
            # a value inherited from the launcher's own environment never reaches the game
            with patch.object(uwp, 'record', return_value=build), patch.object(uwp, 'prepare_prefix', return_value=self.folder), \
                    patch.object(uwp, 'launch_environment', return_value={'WINEDLLOVERRIDES': '', 'BLOCKINTOSH_STORE_LICENCE': 'verified'}), \
                    patch('launcher_process.run_streamed', side_effect=lambda command, env, cwd: seen.update(env) or 0), \
                    patch.object(uwp, 'hosted', return_value='wine'), patch('builtins.print'):
                uwp.play(game, 'default', licensed=licensed)
            self.assertEqual(seen.get('BLOCKINTOSH_STORE_LICENCE'), 'verified' if licensed else None)

    def test_launch_runs_in_the_windows_10_host_with_overlay_and_quit(self):
        import launcher_game_host, launcher_overlay, launcher_quit
        env = {'WINEDLLOVERRIDES': '', 'WINEPREFIX': str(self.folder)}
        with patch.object(launcher_game_host, 'executable', return_value=Path('/host/MinecraftGameHost')) as executable, \
                patch.object(launcher_game_host, 'prepare_session') as session, \
                patch.object(launcher_overlay, 'configure_launch') as overlay, patch('builtins.print'):
            self.assertEqual(uwp.hosted(Path('/wine/bin/wine'), env, 'default', Path('/games/build')), Path('/host/MinecraftGameHost'))
        self.assertEqual(executable.call_args[0][1], launcher_game_host.UWP_BUNDLE)
        self.assertEqual((env['BOM_GAME_HOST_EXEC'], env['BOM_WINE_EXEC'], env['BOM_GAME_DIR']),
                         ('/host/MinecraftGameHost', '/wine/bin/wine', '/games/build'))
        session.assert_called_once()
        overlay.assert_called_once_with('default', env)
        # no host built: plain Wine, nothing hosted
        env = {}
        with patch.object(launcher_game_host, 'executable', side_effect=RuntimeError('missing\nrebuild')), \
                patch('builtins.print'):
            self.assertEqual(uwp.hosted('wine', env, 'default', Path('/games/build')), 'wine')
        self.assertNotIn('BOM_GAME_HOST_EXEC', env)
        # the quit shortcut's marker makes it a normal exit
        build = {'version': '0.16.1.0', 'executable': 'Minecraft.Win10.DX11.exe'}
        def quit_by_shortcut(command, env, cwd):
            launcher_quit.request(self.folder)
            return 137
        with patch.object(uwp, 'record', return_value=build), patch.object(uwp, 'prepare_prefix', return_value=self.folder), \
                patch.object(uwp, 'launch_environment', return_value={'WINEDLLOVERRIDES': ''}), \
                patch.object(uwp, 'hosted', return_value='host'), \
                patch('launcher_process.run_streamed', side_effect=quit_by_shortcut), patch('builtins.print'):
            self.assertEqual(uwp.play(self.folder / 'build', 'default'), 0)
        self.assertFalse(launcher_quit.marker(self.folder).exists())

    def test_unpack_rejects_unsafe_members(self):
        archive = self.folder / 'bad.appx'
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('../outside.txt', b'x')
        with self.assertRaises(RuntimeError):
            uwp.unpack(archive, self.folder / 'out')
        self.assertFalse((self.folder / 'outside.txt').exists())

    def test_record_needs_marker_and_executable(self):
        game = self.folder / 'build-1.19.83.1'
        game.mkdir()
        self.assertIsNone(uwp.record(game))
        (game / uwp.MARKER).write_text(json.dumps({'version': '1.19.83.1', 'packageVersion': '1.19.8301.0'}))
        self.assertIsNone(uwp.record(game))
        (game / 'Minecraft.Windows.exe').write_bytes(b'MZ')
        self.assertEqual(uwp.record(game)['edition'], 'uwp')
        self.assertEqual(uwp.record(game)['executable'], 'Minecraft.Windows.exe')

    def test_old_builds_use_the_executable_their_manifest_names(self):
        manifest = ('<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"><Applications>'
                    '<Application Id="App" Executable="%s"/></Applications></Package>')
        game = self.folder / 'build-0.16.1.0'
        game.mkdir()
        (game / uwp.MARKER).write_text(json.dumps({'version': '0.16.1.0', 'packageVersion': '0.1601.0.0'}))
        (game / 'AppxManifest.xml').write_text(manifest % 'Minecraft.Win10.DX11.exe')
        self.assertIsNone(uwp.record(game))   # named, but not there
        (game / 'Minecraft.Win10.DX11.exe').write_bytes(b'MZ')
        self.assertEqual(uwp.record(game)['executable'], 'Minecraft.Win10.DX11.exe')
        # never a path out of the build folder, nor anything but an .exe
        for name in ('../Minecraft.Win10.DX11.exe', 'sub\\Minecraft.exe', 'run.bat'):
            (game / 'AppxManifest.xml').write_text(manifest % name)
            self.assertIsNone(uwp.executable(game), name)

    def test_profile_prefixes_are_named_safely_and_listed_for_sign_out(self):
        with patch.object(uwp, 'STATE', self.folder):
            self.assertEqual(uwp.prefix_for('../x y').name, '.._x_y')
            self.assertEqual(uwp.prefix_for('../x y').parent, self.folder / 'prefixes')
            ready = uwp.prefix_for('ready')
            ready.mkdir(parents=True)
            (ready / 'system.reg').write_text('WINE REGISTRY Version 2\n')
            uwp.prefix_for('empty').mkdir()
            self.assertEqual(uwp.prefixes(), [ready])

    def test_experiment_setting_keeps_other_settings(self):
        settings = self.folder / 'launcher-settings.json'
        settings.write_text(json.dumps({'runtimeCompatibilityRetry': True}))
        with patch.object(uwp, 'SETTINGS', settings), patch.object(uwp, 'available', return_value=True), \
                patch.dict(os.environ, {}, clear=False):
            os.environ.pop('BOM_UWP_PROTOTYPE', None)
            uwp.set_enabled(True)
            self.assertTrue(uwp.enabled())
            uwp.set_enabled(False)
            self.assertFalse(uwp.enabled())
            self.assertTrue(json.loads(settings.read_text())['runtimeCompatibilityRetry'])
        with patch.object(uwp, 'SETTINGS', settings), patch.object(uwp, 'available', return_value=False), \
                self.assertRaises(RuntimeError):
            uwp.set_enabled(True)

    def test_pinned_microsoft_root(self):
        self.assertIsNotNone(uwp.microsoft_context())

    def test_launcher_has_art_for_builds_without_their_own(self):
        # Windows 10 Edition builds have no hbui menu art; the launcher finds them by the marker and shows its own.
        sources = ROOT / 'native/BedrockOnMacOS/Sources/BedrockOnMacOS'
        art = sources / 'Resources/windows10-edition-art.png'
        self.assertTrue(art.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
        swift = (sources / 'LauncherImages.swift').read_text()
        self.assertIn('"' + art.name + '"', swift)
        self.assertIn('"' + uwp.MARKER + '"', swift)


if __name__ == '__main__':
    unittest.main()
