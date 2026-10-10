"""Check video-edit boundaries and the ported catalogue trust checks."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_service as service


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'options.txt'
        self.original = b'gfx_vsync:1\r\ngfx_max_framerate:0\r\ngfx_max_framerate_advanced:0\r\nkeep:untouched\r\n'
        self.path.write_bytes(self.original)

    def test_active_game_blocks_video_edit(self):
        with patch.object(service, 'game_running', return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'Close Minecraft'):
                service.apply_graphics(self.path.parent, False, 120)
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_video_edit_preserves_format_and_backup(self):
        with patch.object(service, 'game_running', return_value=False), patch.object(service, 'options_path', return_value=self.path):
            service.apply_graphics(self.path.parent, False, 120)
        changed = self.path.read_bytes()
        self.assertIn(b'gfx_vsync:0\r\n', changed)
        self.assertIn(b'gfx_max_framerate:120\r\n', changed)
        self.assertIn(b'gfx_max_framerate_advanced:120\r\n', changed)
        self.assertIn(b'keep:untouched\r\n', changed)
        self.assertEqual(next(self.path.parent.glob('options.before-launcher-*')).read_bytes(), self.original)

    def test_missing_key_does_not_partially_edit(self):
        self.path.write_bytes(b'gfx_vsync:1\n')
        with patch.object(service, 'game_running', return_value=False), patch.object(service, 'options_path', return_value=self.path):
            with self.assertRaisesRegex(RuntimeError, 'Missing expected'):
                service.apply_graphics(self.path.parent, False, 30)
        self.assertEqual(self.path.read_bytes(), b'gfx_vsync:1\n')
        self.assertEqual(list(self.path.parent.glob('options.before-launcher-*')), [])

    def test_video_settings_follow_edition_even_when_other_edition_is_newer(self):
        prefix = self.path.parent / 'prefix'
        paths = {}
        for edition, name in [('release', 'Minecraft Bedrock'), ('preview', 'Minecraft Bedrock Preview')]:
            path = prefix / 'drive_c/users/player/AppData/Roaming' / name / 'Users/123/games/com.mojang/minecraftpe/options.txt'
            path.parent.mkdir(parents=True)
            path.write_bytes(self.original)
            paths[edition] = path
        os.utime(paths['release'], (200, 200))
        os.utime(paths['preview'], (100, 100))
        with patch.object(service, 'game_running', return_value=False):
            service.apply_graphics(prefix, False, 144, 'preview')
        self.assertEqual(paths['release'].read_bytes(), self.original)
        self.assertFalse(service.read_graphics(prefix, 'preview')['vsync'])
        self.assertEqual(service.read_graphics(prefix, 'preview')['fps'], 144)
        self.assertTrue(service.read_graphics(prefix, 'release')['vsync'])
        # Preview is now newest, but Release must still target its own options.
        with patch.object(service, 'game_running', return_value=False):
            service.apply_graphics(prefix, False, 60, 'release')
        self.assertEqual(service.read_graphics(prefix, 'preview')['fps'], 144)
        self.assertEqual(service.read_graphics(prefix, 'release')['fps'], 60)

    def test_missing_preview_options_never_falls_back_to_release(self):
        prefix = self.path.parent / 'prefix'
        path = prefix / 'drive_c/users/player/AppData/Roaming/Minecraft Bedrock/Users/123/games/com.mojang/minecraftpe/options.txt'
        path.parent.mkdir(parents=True)
        path.write_bytes(self.original)
        self.assertEqual(service.read_graphics(prefix, 'preview'), {'available': False})
        with patch.object(service, 'game_running', return_value=False):
            with self.assertRaisesRegex(RuntimeError, 'not found'):
                service.apply_graphics(prefix, False, 144, 'preview')
        self.assertEqual(path.read_bytes(), self.original)

    def test_catalogue_filters_wrong_host_product_scheme_and_extension(self):
        content = service.PRODUCTS['release'][1]
        valid = f'http://assets1.xboxlive.com/path/{content}/build.msixvc'
        candidates = [valid, valid.replace('assets1.xboxlive.com', 'xboxlive.com.evil.test'),
                      valid.replace(content, 'wrong-product'), valid.replace('.msixvc', '.exe'),
                      valid.replace('http:', 'file:')]
        builds = service.indexed_versions({'release': {'1.26.1.0': candidates, '../escape': [valid]}}, 'release')
        self.assertEqual(builds, [{'version': '1.26.1.0', 'urls': [valid]}])

    def test_incomplete_or_cacheless_game_is_not_playable(self):
        folder = self.path.parent
        (folder / 'Minecraft.Windows.exe').write_bytes(b'ciphertext')
        (folder / 'appxmanifest.xml').write_text('<Package><Identity Version="1.26.5203.0" Name="Microsoft.MinecraftUWP" /></Package>')
        self.assertIsNone(service.game_record(folder))
        (folder / '.xodus-streaming.msixvc').write_bytes(b'cache')
        self.assertEqual(service.game_record(folder)['version'], '1.26.5203.0')

    def test_running_game_blocks_pack_removal(self):
        import sys
        with patch.object(service, 'DATA', self.path.parent), \
                patch.object(service, 'game_running', return_value=True), \
                patch.object(service, 'remove_pack') as remove, \
                patch.object(sys, 'argv', ['launcher_service.py', '--prefix', str(self.path.parent),
                                          'remove-pack', '--pack', '/not-a-pack', '--edition', 'release']):
            with self.assertRaisesRegex(RuntimeError, 'Close the current Minecraft'):
                service.main()
        remove.assert_not_called()


if __name__ == '__main__':
    unittest.main()
