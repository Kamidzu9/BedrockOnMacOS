"""Sony mapping upgrades existing prefixes without changing unrelated HID policy."""
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_controllers as controllers
from prefix_setup import configure_registry, registration_text


class ControllerTests(unittest.TestCase):
    def test_environment_enables_sony_drivers_without_replacing_custom_mappings(self):
        env = {'SDL_JOYSTICK_HIDAPI_PS4': '0', 'SDL_GAMECONTROLLERCONFIG': 'custom',
               'SDL_JOYSTICK_HIDAPI_XBOX': '0'}
        controllers.environment(env)
        self.assertEqual(env['SDL_JOYSTICK_HIDAPI_PS4'], '1')
        self.assertEqual(env['SDL_JOYSTICK_HIDAPI_PS5'], '1')
        self.assertEqual(env['SDL_GAMECONTROLLERCONFIG'], 'custom')
        self.assertEqual(env['SDL_JOYSTICK_HIDAPI_XBOX'], '0')

    def test_upgrade_imports_policy_then_restarts_only_selected_prefix(self):
        env = {'WINEPREFIX': '/profiles/sony'}
        with patch.object(controllers, 'configure_registry', return_value=True) as configure, \
             patch.object(controllers.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
            self.assertTrue(controllers.apply('/engine/bin/wine', '/profiles/sony', env))
        entries = configure.call_args.args[-1]
        self.assertEqual(entries[controllers.WINEBUS], {'Enable SDL': 1, 'Map Controllers': 1})
        self.assertEqual({key.rsplit('\\', 1)[-1] for key in entries if key != controllers.WINEBUS},
                         {'054c/05c4', '054c/09cc', '054c/0ba0', '054c/0ce6', '054c/0df2'})
        self.assertTrue(all(values == {'Hidraw': 0} for key, values in entries.items()
                            if key != controllers.WINEBUS))
        self.assertEqual([call.args[0] for call in run.call_args_list],
                         [['/engine/bin/wineserver', '-k'], ['/engine/bin/wineserver', '-w']])
        self.assertTrue(all(call.kwargs['env'] is env for call in run.call_args_list))

    def test_existing_policy_is_reused_from_active_control_set(self):
        with tempfile.TemporaryDirectory() as name:
            prefix = Path(name)
            with patch.object(controllers, 'configure_registry', return_value=False) as configure:
                controllers.apply('wine', prefix, {})
            entries = configure.call_args.args[-1]
            text = registration_text(entries).splitlines()[2:]
            # Recreate Wine's persisted escaping and CurrentControlSet alias.
            persisted = '[System\\\\Select]\n"Current"=dword:00000002\n'
            for line in text:
                if line.startswith('['):
                    line = line.replace('HKEY_LOCAL_MACHINE\\', '').replace('CurrentControlSet', 'ControlSet002')
                    line = line.replace('\\', '\\\\')
                persisted += line + '\n'
            (prefix / 'system.reg').write_text(persisted)
            with patch.object(controllers, 'configure_registry', wraps=configure_registry), \
                 patch.object(controllers.subprocess, 'run') as run:
                self.assertFalse(controllers.apply('wine', prefix, {}))
                run.assert_not_called()

    def test_failed_import_never_kills_session_and_failed_restart_stops_launch(self):
        with patch.object(controllers, 'configure_registry', side_effect=RuntimeError('import failed')), \
             patch.object(controllers.subprocess, 'run') as run:
            with self.assertRaisesRegex(RuntimeError, 'import failed'):
                controllers.apply('wine', '/prefix', {})
            run.assert_not_called()
        for result in (SimpleNamespace(returncode=2), subprocess.TimeoutExpired('wineserver', 25)):
            with patch.object(controllers, 'configure_registry', return_value=True), \
                 patch.object(controllers.subprocess, 'run', side_effect=[result]):
                with self.assertRaises((RuntimeError, subprocess.TimeoutExpired)):
                    controllers.apply('wine', '/prefix', {})


if __name__ == '__main__':
    unittest.main()
