import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_runtime_compat as compat
import launcher_graphics as graphics
import launcher_profiles as profiles
import launcher_service as service


class AppSettingsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name)
        scope = patch.object(profiles, 'DATA', self.data)
        scope.start(); self.addCleanup(scope.stop)
        self.profile = profiles.create_profile('Adventure')['id']
        self.path = self.data / 'launcher-settings.json'

    def test_fresh_install_defaults_off_and_choice_survives_profile_changes(self):
        self.assertFalse(compat.enabled())
        compat.save(True)
        profiles.create_profile('Other')
        self.assertTrue(compat.enabled())
        compat.save(False)
        self.assertFalse(compat.enabled())

    def test_migration_preserves_any_legacy_opt_in_once_without_changing_profiles(self):
        profiles.atomic_json(graphics.settings_path('default'), {'previewRuntimeCompatibility': False})
        path = graphics.settings_path(self.profile)
        profiles.atomic_json(path, {'previewRuntimeCompatibility': True, 'graphicsBackend': 'd3dmetal'})
        original = path.read_bytes()
        profiles.atomic_json(self.path, {'futurePreference': 'keep'})
        self.assertTrue(compat.enabled())
        compat.save(False)
        self.assertFalse(compat.enabled())
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(json.loads(self.path.read_text()), {'futurePreference': 'keep', compat.SETTING: False})

    def test_new_legacy_profile_cannot_change_an_initialized_global_choice(self):
        self.assertFalse(compat.enabled())
        profiles.atomic_json(graphics.settings_path(self.profile), {'previewRuntimeCompatibility': True})
        self.assertFalse(compat.enabled())

    def test_damaged_legacy_settings_do_not_prevent_migrating_other_opt_in(self):
        broken = graphics.settings_path('default')
        broken.parent.mkdir(parents=True)
        broken.write_text('{broken')
        profiles.atomic_json(graphics.settings_path(self.profile), {'previewRuntimeCompatibility': True})
        self.assertTrue(compat.enabled())

    def test_invalid_or_linked_app_settings_are_never_overwritten(self):
        for content in ('[]', '{broken', json.dumps({compat.SETTING: 'true'}), ' ' * 16385):
            self.path.write_text(content)
            with self.assertRaises((RuntimeError, ValueError)):
                compat.save(True)
            self.assertEqual(self.path.read_text(), content)
        self.path.unlink()
        target = self.data / 'target.json'
        target.write_text('{}')
        self.path.symlink_to(target)
        with self.assertRaises(RuntimeError):
            compat.save(True)
        self.assertEqual(target.read_text(), '{}')

    def test_service_uses_global_choice_for_both_editions_and_profiles(self):
        for choice in (True, False):
            compat.save(choice)
            for profile in ('default', self.profile):
                for edition in ('release', 'preview'):
                    with self.subTest(choice=choice, profile=profile, edition=edition), \
                            patch.object(service, 'DATA', self.data), \
                            patch.object(service, 'game_running', return_value=False), \
                            patch.object(service, 'game_record', return_value={'path': 'fixture', 'edition': edition}), \
                            patch.object(service.accounts, 'store_status', return_value={'saved': True, 'available': True}), \
                            patch.object(service.accounts, 'environment', return_value={}), \
                            patch.object(service.xbox, 'prepare_launch', side_effect=lambda p, prefix, engine, env: (env, False)), \
                            patch.object(compat, 'launch') as launch, \
                            patch.object(sys, 'argv', ['launcher_service', '--profile', profile, 'play', '--game-dir', str(self.data)]):
                        service.main()
                        self.assertIs(launch.call_args.kwargs['allow_retry'], choice)


class CompatibilityTests(unittest.TestCase):
    def test_default_mismatch_is_error_even_if_game_exits_zero(self):
        with patch.object(compat, 'attempt', return_value=(0, (10002, 7850, 7849))) as attempt:
            with self.assertRaisesRegex(RuntimeError, 'Gaming Services 7850'):
                compat.launch(['game'], {'BOM_GDK_PREVIEW_SERVICES':'9999'}, allow_retry=False)
        self.assertNotIn('BOM_GDK_PREVIEW_SERVICES', attempt.call_args.args[1])

    def test_opted_in_build_retries_exact_observed_revision_once(self):
        calls=[]
        def attempt(command,env):
            calls.append(dict(env))
            return (0,(10002,7850,7849)) if len(calls)==1 else (0,None)
        with patch.object(compat,'attempt',side_effect=attempt),redirect_stdout(io.StringIO()):
            compat.launch(['game'],{'KEEP':'yes'},allow_retry=True)
        self.assertEqual(len(calls),2);self.assertNotIn('BOM_GDK_PREVIEW_SERVICES',calls[0])
        self.assertEqual(calls[1]['BOM_GDK_PREVIEW_SERVICES'],'7850');self.assertEqual(calls[1]['KEEP'],'yes')

    def test_unsupported_gdk_interfaces_never_retry(self):
        for revision in ((10001,7850,7849),(10003,7850,7849)):
            with patch.object(compat,'attempt',return_value=(0,revision)) as attempt:
                with self.assertRaises(RuntimeError):compat.launch(['game'],{},allow_retry=True)
                self.assertEqual(attempt.call_count,1)

    def test_retry_failure_does_not_loop(self):
        with patch.object(compat,'attempt',return_value=(0,(10002,7850,7849))) as attempt,redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):compat.launch(['game'],{},allow_retry=True)
            self.assertEqual(attempt.call_count,2)

    def test_second_mismatch_reports_current_interface_without_retrying_again(self):
        with patch.object(compat, 'attempt', side_effect=[(0, (10002, 7850, 7849)),
                                                        (0, (10003, 7851, 7849))]) as attempt, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, 'unsupported GDK interface \\(10003\\)'):
                compat.launch(['game'], {}, allow_retry=True)
            self.assertEqual(attempt.call_count, 2)

    def test_out_of_range_services_never_grants_override(self):
        for services in (7849, 0x100000000):
            with patch.object(compat, 'attempt', return_value=(0, (10002, services, 7849))) as attempt:
                with self.assertRaises(RuntimeError):
                    compat.launch(['game'], {}, allow_retry=True)
                self.assertEqual(attempt.call_count, 1)
                self.assertNotIn('BOM_GDK_PREVIEW_SERVICES', attempt.call_args.args[1])

    def test_unrelated_process_failure_does_not_retry_or_mutate_parent_environment(self):
        env = {'BOM_GDK_PREVIEW_SERVICES': '9999', 'KEEP': 'yes'}
        with patch.object(compat, 'attempt', return_value=(7, None)) as attempt:
            with self.assertRaises(compat.subprocess.CalledProcessError):
                compat.launch(['game'], env, allow_retry=True)
            self.assertEqual(attempt.call_count, 1)
            self.assertEqual(attempt.call_args.args[1], {'KEEP': 'yes'})
        self.assertEqual(env['BOM_GDK_PREVIEW_SERVICES'], '9999')

    def test_watched_runtime_line_is_forwarded_and_detected(self):
        class Child:
            stdout=iter(['0024:err:bomruntime:GDKC_InitAPI BOM_RUNTIME_VERSION_MISMATCH gdk=10002 services=7850 maximum=7849\n'])
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def wait(self):return 0
        with patch.object(compat.subprocess,'Popen',return_value=Child()),redirect_stdout(io.StringIO()) as output:
            self.assertEqual(compat.attempt(['game'],{}),(0,(10002,7850,7849)))
        self.assertIn('BOM_RUNTIME_VERSION_MISMATCH',output.getvalue())

    def test_optional_mismatch_after_initialization_does_not_restart_session(self):
        class Child:
            stdout=iter(['BOM_RUNTIME_INITIALIZED gdk=10002 services=7849\n',
                         'BOM_RUNTIME_VERSION_MISMATCH gdk=10002 services=7850 maximum=7849\n'])
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def wait(self):return 0
        with patch.object(compat.subprocess,'Popen',return_value=Child()),redirect_stdout(io.StringIO()):
            self.assertEqual(compat.attempt(['game'],{}),(0,None))

    def test_presence_starts_only_when_main_image_is_staged(self):
        from unittest.mock import Mock
        class Child:
            stdout=iter(['Preparing Xbox credentials\n','Licensed main image staged on verified RAM disk.\n'])
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def wait(self):return 0
        started=Mock()
        with patch.object(compat.subprocess,'Popen',return_value=Child()),redirect_stdout(io.StringIO()):
            compat.attempt(['game'],{},started)
        started.assert_called_once_with()
