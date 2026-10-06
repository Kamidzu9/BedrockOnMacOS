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
import launcher_runtime_compat as runtime_compat
import launcher_presence as presence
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

    def test_dxmt_can_be_saved_and_disabled_or_unknown_choices_are_refused(self):
        graphics.save_backend(self.profile['id'], 'dxmt')
        self.assertEqual(graphics.read_backend(self.profile['id']), 'dxmt')
        with self.assertRaisesRegex(RuntimeError, 'DXVK is disabled'):
            graphics.save_backend(self.profile['id'], 'dxvk')
        with self.assertRaisesRegex(RuntimeError, 'Unknown'):
            graphics.save_backend(self.profile['id'], 'unknown')
        self.assertEqual(graphics.read_backend(self.profile['id']), 'dxmt')

    def test_availability_disables_installed_dxvk_and_keeps_dxmt_enabled(self):
        for backend in graphics.BACKENDS:
            for source in graphics.runtime_plan(backend, self.data)['missing']:
                path = Path(source)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'component')
        with patch.object(graphics, 'RUNTIME_ROOT', self.data):
            choices = {item['id']: item for item in graphics.available_backends()}
        self.assertFalse(choices['dxvk']['available'])
        self.assertTrue(choices['dxmt']['available'])
        self.assertTrue(choices['d3dmetal']['available'])

    def test_saved_disabled_backend_is_preserved_but_cannot_launch(self):
        path = graphics.settings_path(self.profile['id'])
        profiles.atomic_json(path, {'graphicsBackend': 'dxvk', 'futureSetting': True})
        original = path.read_bytes()
        self.assertEqual(graphics.read_backend(self.profile['id']), 'dxvk')
        with self.assertRaisesRegex(RuntimeError, 'DXVK is disabled'):
            graphics.require_supported(graphics.read_backend(self.profile['id']))
        self.assertEqual(path.read_bytes(), original)

    def test_preview_compatibility_is_opt_in_per_profile_and_preserves_backend(self):
        other = profiles.create_profile('Other')
        self.assertFalse(runtime_compat.enabled(self.profile['id']))
        graphics.save_backend(self.profile['id'], 'dxmt')
        runtime_compat.save(self.profile['id'], True)
        self.assertTrue(runtime_compat.enabled(self.profile['id']))
        self.assertFalse(runtime_compat.enabled(other['id']))
        self.assertEqual(graphics.read_backend(self.profile['id']), 'dxmt')
        graphics.save_backend(self.profile['id'], 'd3dmetal')
        self.assertTrue(runtime_compat.enabled(self.profile['id']))
        runtime_compat.save(self.profile['id'], False)
        self.assertFalse(runtime_compat.enabled(self.profile['id']))

    def test_experimental_environment_never_inherits_d3dmetal(self):
        for backend in graphics.BACKENDS:
            plan = graphics.runtime_plan(backend, self.data)
            for name in plan['missing']:
                path = Path(name); path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'component')
            env = {'WINE_GPTK_LIBD3DSHARED_PATH': 'old-gptk', 'WINEDLLPATH': 'old-gptk',
                   'WINE_SONAME_LIBVULKAN': 'old-vulkan', 'VK_ICD_FILENAMES': 'inherited-driver', 'KEEP': 'yes'}
            configured = graphics.apply_environment(backend, env, self.data)
            self.assertEqual(env['KEEP'], 'yes')
            self.assertNotIn('VK_ICD_FILENAMES', env)
            if backend == 'd3dmetal':
                self.assertIn('WINE_GPTK_LIBD3DSHARED_PATH', env)
                self.assertNotIn('WINE_SONAME_LIBVULKAN', env)
            else:
                self.assertNotIn('WINE_GPTK_LIBD3DSHARED_PATH', env)
                self.assertNotIn('gptk', env['WINEDLLPATH'])
                self.assertIn('WINE_SONAME_LIBVULKAN', env)
                self.assertTrue(configured['experimental'])
            if backend == 'dxvk':
                self.assertIn('vkd3d-proton', env['WINEDLLPATH'])
            if backend == 'dxmt':
                self.assertIn('d3d12,d3d12core=b', configured['overrides'])

    def test_missing_components_fail_before_changing_environment(self):
        env = {'KEEP': 'yes'}
        with self.assertRaisesRegex(RuntimeError, 'Missing DXMT'):
            graphics.apply_environment('dxmt', env, self.data)
        self.assertEqual(env, {'KEEP': 'yes'})

    def test_native_components_are_staged_per_launch_without_changing_prefix(self):
        plan = graphics.runtime_plan('dxvk', self.data)
        for source in plan['native'].values():
            path = Path(source)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'native DLL')
        stage = self.data / 'stage'
        stage.mkdir()
        graphics.stage_native(plan, stage)
        self.assertEqual(set(path.name for path in stage.iterdir()), {'dxgi.dll', 'd3d12.dll', 'd3d12core.dll'})
        for name, source in plan['native'].items():
            self.assertTrue((stage / name).is_symlink())
            self.assertEqual((stage / name).resolve(), Path(source).resolve())

    def test_native_staging_preserves_game_dlls_and_checks_all_before_writing(self):
        plan = graphics.runtime_plan('dxvk', self.data)
        for source in plan['native'].values():
            path = Path(source)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'native DLL')
        stage = self.data / 'stage'
        stage.mkdir()
        original = stage / 'D3D12CORE.DLL'
        original.write_bytes(b'game DLL')
        with self.assertRaisesRegex(RuntimeError, 'already contains'):
            graphics.stage_native(plan, stage)
        self.assertEqual(list(stage.iterdir()), [original])
        self.assertEqual(original.read_bytes(), b'game DLL')

    def test_dxmt_disables_incompatible_ags_without_disabling_d3d11_fallback(self):
        plan = graphics.runtime_plan('dxmt', self.data)
        self.assertIn('amd_ags_x64=d', plan['overrides'])
        self.assertIn('d3d11,dxgi=n,b', plan['overrides'])
        self.assertEqual(plan['native'], {})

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
        graphics.save_backend(self.profile['id'], 'dxmt')
        runtime_compat.save(self.profile['id'], True)
        presence.save(self.profile['id'], False)
        with patch.object(lifecycle, 'stop_profile'):
            lifecycle.archive_profile(self.profile['id'], archive)
        restored = lifecycle.restore_profile(archive)
        self.assertEqual(graphics.read_backend(restored['id']), 'dxmt')
        self.assertTrue(runtime_compat.enabled(restored['id']))
        self.assertFalse(presence.enabled(restored['id']))
        self.assertEqual(accounts.selection(restored['id']), 'offline')
        import zipfile
        old = self.data / 'old.bomprofile'
        with zipfile.ZipFile(old, 'w') as output:
            output.writestr('profile.json', json.dumps({'format': 'BedrockOnMacOS-profile', 'version': 1, 'name': 'Old'}))
        restored_old = lifecycle.restore_profile(old)
        self.assertEqual(graphics.read_backend(restored_old['id']), 'd3dmetal')
        self.assertFalse(runtime_compat.enabled(restored_old['id']))
        self.assertTrue(presence.enabled(restored_old['id']))

    def test_service_refuses_legacy_runtime_before_opening_a_prefix(self):
        for runtime in ('gamehub-fex', 'gamehub-10'):
            with patch.object(sys, 'argv', ['launcher_service', '--runtime', runtime, 'status']), \
                    patch.object(service, 'find_profile') as find, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as failure:
                    service.main()
                self.assertEqual(failure.exception.code, 2)
                find.assert_not_called()

    def test_store_sign_in_required_never_prepares_xbox_credentials_or_starts_wine(self):
        binary = self.data / 'xodus'; binary.write_bytes(b'BOM_XODUS_PROFILE')
        for backend in ('dxmt', 'd3dmetal'):
            with patch.object(service, 'DATA', self.data), patch.object(service, 'XODUS', binary), \
                    patch.object(service, 'game_running', return_value=False), \
                    patch.object(service, 'game_record', return_value={'edition': 'preview'}), \
                    patch.object(accounts, 'store_status', return_value={'saved': False, 'available': True}), \
                    patch.object(service.xbox, 'prepare_launch') as prepare, \
                    patch.object(service.subprocess, 'run') as launch, \
                    patch.object(sys, 'argv', ['launcher_service', '--profile', self.profile['id'],
                                              'play', '--graphics-backend', backend]):
                with self.assertRaisesRegex(RuntimeError, 'Microsoft Store sign-in'):
                    service.main()
                prepare.assert_not_called()
                launch.assert_not_called()

    def test_disabled_dxvk_launch_stops_before_credentials_or_wine(self):
        with patch.object(service, 'DATA', self.data), \
                patch.object(service, 'game_running', return_value=False), \
                patch.object(service, 'launch_check') as check, \
                patch.object(service.xbox, 'prepare_launch') as prepare, \
                patch.object(service.subprocess, 'run') as launch, \
                patch.object(sys, 'argv', ['launcher_service', '--profile', self.profile['id'],
                                          'play', '--graphics-backend', 'dxvk']):
            with self.assertRaisesRegex(RuntimeError, 'DXVK is disabled'):
                service.main()
            check.assert_not_called()
            prepare.assert_not_called()
            launch.assert_not_called()

    def test_launch_check_uses_current_account_scope_and_unknown_status_is_not_ready(self):
        account = accounts.add(); accounts.select(account)
        with patch.object(service, 'game_record', return_value={'edition': 'preview'}), \
                patch.object(accounts, 'store_status', return_value={'saved': False, 'available': False}) as status:
            result = service.launch_check(self.profile['id'], self.data)
        status.assert_called_once_with(account)
        self.assertFalse(result['ready'])
        self.assertEqual(result['effectiveAccount'], account)
        self.assertEqual(result['storeScope'], account)
        self.assertNotIn('token', json.dumps(result).lower())


if __name__ == '__main__':
    unittest.main()
