"""Graphics preferences must not move saves or change runtime/account scope."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_graphics as graphics
import launcher_profiles as profiles
import launcher_profile_lifecycle as lifecycle
import launcher_accounts as accounts
import launcher_service as service
import io
from contextlib import redirect_stderr


class GraphicsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        for module in (profiles, accounts):
            scope = patch.object(module, 'DATA', self.data)
            scope.start(); self.addCleanup(scope.stop)
        self.profile = profiles.create_profile('Graphics test')

    def test_selection_is_per_profile_and_retains_runtime_data_and_future_preferences(self):
        other = profiles.create_profile('Other')
        prefix = Path(self.profile['prefixes']['gamehub-fex'])
        prefix.mkdir(parents=True)
        save = prefix / 'retained-world'
        save.write_bytes(b'precious legacy data')
        metadata = self.data / 'profiles' / self.profile['id'] / 'profile.json'
        original = metadata.read_bytes()
        path = graphics.settings_path(self.profile['id'])
        profiles.atomic_json(path, {'futureSetting': True})
        graphics.save_backend(self.profile['id'], 'd3dmetal')
        self.assertEqual(json.loads(path.read_text()), {'futureSetting': True, 'graphicsBackend': 'd3dmetal'})
        self.assertEqual(metadata.read_bytes(), original)
        self.assertEqual(save.read_bytes(), b'precious legacy data')
        self.assertEqual(graphics.read_backend(other['id']), 'd3dmetal')
        self.assertFalse(graphics.settings_path(other['id']).exists())
        self.assertEqual(profiles.SUPPORTED_ENGINES, ('gamehub-x64',))
        self.assertIn('gamehub-fex', profiles.find_profile(self.profile['id'])['prefixes'])

    def test_unvalidated_backends_refused_without_writing_preferences(self):
        for backend in ('dxvk', 'dxmt', 'unknown'):
            with self.assertRaises(RuntimeError):
                graphics.save_backend(self.profile['id'], backend)
        self.assertFalse(graphics.settings_path(self.profile['id']).exists())

    def test_saved_unknown_backend_is_not_silently_replaced(self):
        profiles.atomic_json(graphics.settings_path(self.profile['id']), {'graphicsBackend': 'unknown'})
        with self.assertRaisesRegex(RuntimeError, 'unknown graphics'):
            graphics.read_backend(self.profile['id'])

    def test_symlink_is_not_written_through(self):
        target = self.data / 'untouched.json'
        target.write_text('{}')
        graphics.settings_path(self.profile['id']).symlink_to(target)
        with self.assertRaises(RuntimeError):
            graphics.save_backend(self.profile['id'], 'd3dmetal')
        self.assertEqual(target.read_text(), '{}')

    def test_archive_roundtrip_preserves_graphics_and_old_archives_get_baseline(self):
        archive = self.data / 'test.bomprofile'
        graphics.save_backend(self.profile['id'], 'd3dmetal')
        with patch.object(lifecycle, 'stop_profile'):
            lifecycle.archive_profile(self.profile['id'], archive)
        restored = lifecycle.restore_profile(archive)
        self.assertEqual(graphics.read_backend(restored['id']), 'd3dmetal')
        self.assertEqual(accounts.selection(restored['id']), 'offline')
        import zipfile
        old = self.data / 'old.bomprofile'
        with zipfile.ZipFile(old, 'w') as output:
            output.writestr('profile.json', json.dumps({'format': 'BedrockOnMacOS-profile', 'version': 1, 'name': 'Old'}))
        restored_old = lifecycle.restore_profile(old)
        self.assertEqual(graphics.read_backend(restored_old['id']), 'd3dmetal')

    def test_service_refuses_legacy_runtime_before_opening_a_prefix(self):
        for runtime in ('gamehub-fex', 'gamehub-10'):
            with patch.object(sys, 'argv', ['launcher_service', '--runtime', runtime, 'status']), \
                    patch.object(service, 'find_profile') as find, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as failure:
                    service.main()
                self.assertEqual(failure.exception.code, 2)
                find.assert_not_called()

    def test_unvalidated_launch_never_prepares_credentials_or_starts_wine(self):
        binary = self.data / 'xodus'; binary.write_bytes(b'BOM_XODUS_PROFILE')
        for backend in ('dxvk', 'dxmt'):
            with patch.object(service, 'DATA', self.data), patch.object(service, 'XODUS', binary), \
                    patch.object(service, 'game_running', return_value=False), \
                    patch.object(service.xbox, 'prepare_launch') as prepare, \
                    patch.object(service.subprocess, 'run') as launch, \
                    patch.object(sys, 'argv', ['launcher_service', '--profile', self.profile['id'],
                                              'play', '--graphics-backend', backend]):
                with self.assertRaisesRegex(RuntimeError, 'not validated'):
                    service.main()
                prepare.assert_not_called()
                launch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
