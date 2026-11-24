"""Cmd+Opt+Q quits: the request marker, prefix-scoped stop, options.txt repair and the overlay's launch details."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_overlay as overlay
import launcher_quit as quit

OPTIONS = ''.join(f'setting_{i}:{i}\n' for i in range(40)).encode()


class QuitTests(unittest.TestCase):
    def test_marker_is_consumed_once(self):
        with tempfile.TemporaryDirectory() as prefix:
            self.assertFalse(quit.consume(prefix))
            quit.request(prefix)
            self.assertTrue(quit.consume(prefix))
            self.assertFalse(quit.consume(prefix))

    def test_damage_is_an_empty_missing_or_cut_short_file(self):
        self.assertTrue(quit.damaged(OPTIONS, None))
        self.assertTrue(quit.damaged(OPTIONS, b''))
        self.assertTrue(quit.damaged(OPTIONS, OPTIONS[:100]))
        self.assertFalse(quit.damaged(OPTIONS, OPTIONS.replace(b'setting_3:3', b'setting_3:9')))
        # the game's own additions and small option files are left alone
        self.assertFalse(quit.damaged(OPTIONS, OPTIONS + b'new_setting:1\n'))
        self.assertFalse(quit.damaged(b'a:1\nb:2\n', b'a:1\n'))
        self.assertFalse(quit.damaged(b'', b''))

    def test_repair_restores_a_damaged_file_and_keeps_the_damaged_copy(self):
        with tempfile.TemporaryDirectory() as root:
            good, cut = Path(root) / 'a/options.txt', Path(root) / 'b/options.txt'
            for path in (good, cut):
                path.parent.mkdir()
            good.write_bytes(OPTIONS.replace(b':5\n', b':6\n'))
            cut.write_bytes(b'setting_0:0\n')
            restored = quit.repair_options({good: OPTIONS, cut: OPTIONS}, emit=lambda _: None)
            self.assertEqual(restored, [cut])
            self.assertEqual(cut.read_bytes(), OPTIONS)
            self.assertNotEqual(good.read_bytes(), OPTIONS)
            self.assertEqual([p.read_bytes() for p in cut.parent.glob('options.damaged-*.txt')], [b'setting_0:0\n'])

    def test_launch_recovers_a_cut_short_file_from_the_newest_launcher_copy(self):
        with tempfile.TemporaryDirectory() as root:
            prefix = Path(root) / 'prefix'
            folders = [prefix / 'drive_c/users/crossover/AppData/Roaming/Minecraft Bedrock/Users' / user /
                       'games/com.mojang/minecraftpe' for user in ('123', 'Shared')]
            for folder in folders:
                folder.mkdir(parents=True)
            cut, intact = (folder / 'options.txt' for folder in folders)
            cut.write_bytes(b'setting_0:0\n')
            (folders[0] / 'options.before-launcher-100.txt').write_bytes(OPTIONS.replace(b':5\n', b':old\n'))
            (folders[0] / 'options.before-launcher-200.txt').write_bytes(OPTIONS)
            intact.write_bytes(OPTIONS.replace(b':5\n', b':6\n'))  # the player's own changes stay
            (folders[1] / 'options.before-launcher-100.txt').write_bytes(OPTIONS)
            messages = []
            restored = quit.recover_options(prefix, emit=messages.append)
            self.assertEqual([path.resolve() for path in restored], [cut.resolve()])
            self.assertEqual(cut.read_bytes(), OPTIONS)
            self.assertEqual(intact.read_bytes(), OPTIONS.replace(b':5\n', b':6\n'))
            self.assertEqual([p.read_bytes() for p in folders[0].glob('options.damaged-*.txt')], [b'setting_0:0\n'])
            self.assertIn('options.before-launcher-200.txt', messages[0])
            # nothing to compare against: a folder without launcher copies is left as it is
            (folders[0] / 'options.before-launcher-100.txt').unlink()
            (folders[0] / 'options.before-launcher-200.txt').unlink()
            cut.write_bytes(b'')
            self.assertEqual(quit.recover_options(prefix, emit=messages.append), [])

    def test_stop_prefix_kills_then_waits_on_that_prefix_alone(self):
        calls = []

        def run(command, env, **_):
            calls.append((command, env['WINEPREFIX'], 'DYLD_INSERT_LIBRARIES' in env))
            return SimpleNamespace(returncode=0)
        with tempfile.TemporaryDirectory() as prefix, patch.object(quit.subprocess, 'run', side_effect=run), \
                patch.dict(quit.os.environ, {'DYLD_INSERT_LIBRARIES': '/helper.dylib'}):
            self.assertTrue(quit.stop_prefix(prefix, '/engine/bin/wineserver'))
        self.assertEqual([c[0] for c in calls], [['/engine/bin/wineserver', '-k'], ['/engine/bin/wineserver', '-w']])
        self.assertTrue(all(c[1].endswith(Path(prefix).name) and not c[2] for c in calls))


    def test_a_shortcut_quit_counts_as_a_normal_exit_for_the_launch(self):
        import json
        import launcher_diagnostics as diagnostics
        with tempfile.TemporaryDirectory() as root:
            events = Path(root) / 'events.jsonl'
            env = {'BOM_LAUNCH_EVENTS': str(events), 'BOM_LAUNCH_ATTEMPT': 'this'}
            lines = [{'type': 'process-exit', 'stage': 'wine', 'returncode': 1, 'attempt': 'this'}]
            events.write_text(''.join(json.dumps(line) + '\n' for line in lines))
            self.assertEqual(diagnostics.wine_returncode(env, effective=True), 1)
            # another launch's quit does not count for this one
            lines.append({'type': 'quit-shortcut', 'attempt': 'other'})
            events.write_text(''.join(json.dumps(line) + '\n' for line in lines))
            self.assertEqual(diagnostics.wine_returncode(env, effective=True), 1)
            lines.append({'type': 'quit-shortcut', 'attempt': 'this'})
            events.write_text(''.join(json.dumps(line) + '\n' for line in lines))
            self.assertEqual(diagnostics.wine_returncode(env, effective=True), 0)
            self.assertEqual(diagnostics.wine_returncode(env), 1)


class OverlayTests(unittest.TestCase):
    def test_overlay_carries_the_players_gamertag_and_picture(self):
        with tempfile.TemporaryDirectory() as root:
            picture = Path(root) / 'gamerpic.png'
            picture.write_bytes(b'png')
            env = {'BOM_OVERLAY_ICON': '/stale.icns'}
            with patch('launcher_accounts.resolve', return_value='account'), \
                    patch('launcher_accounts.metadata', return_value={'gamertag': 'Steve', 'avatarPath': str(picture)}), \
                    patch.object(overlay, 'resources', return_value=None), patch.object(overlay, 'FOLDERS', ()):
                overlay.configure_launch('default', env)
        self.assertEqual(env, {'BOM_OVERLAY': '1', 'BOM_OVERLAY_GAMERTAG': 'Steve', 'BOM_OVERLAY_GAMERPIC': str(picture)})

    def test_offline_profile_shows_the_overlay_without_a_player(self):
        env = {}
        with patch('launcher_accounts.resolve', return_value=None), patch.object(overlay, 'resources', return_value=None), patch.object(overlay, 'FOLDERS', ()):
            overlay.configure_launch('default', env)
        self.assertEqual(env, {'BOM_OVERLAY': '1'})

    def test_icon_and_controls_come_from_the_launcher_resources(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            (folder / 'blockintosh.icns').write_bytes(b'icns')
            for name in overlay.CONTROLS.values():
                (folder / name).write_bytes(b'png')
            env = {}
            with patch('launcher_accounts.resolve', return_value=None), patch.object(overlay, 'resources', return_value=folder), \
                    patch.object(overlay, 'FOLDERS', (folder,)):
                overlay.configure_launch('default', env)
        self.assertEqual(env['BOM_OVERLAY_ICON'], str(folder / 'blockintosh.icns'))
        self.assertEqual(env['BOM_OVERLAY_DPAD'], str(folder / 'overlay-dpad.png'))
        self.assertEqual(env['BOM_OVERLAY_BUTTONS'], str(folder / 'overlay-buttons.png'))


if __name__ == '__main__':
    unittest.main()
