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
        self.assertEqual(env['SDL_JOYSTICK_MFI'], '0')

    def test_environment_keeps_an_explicit_mfi_choice(self):
        env = {'SDL_JOYSTICK_MFI': '1'}
        controllers.environment(env)
        self.assertEqual(env['SDL_JOYSTICK_MFI'], '1')

    def engine(self, root, sdl=True):
        contents = Path(root) / 'Blockintosh Wine x86_64.app/Contents'
        (contents / 'bin').mkdir(parents=True)
        (contents / 'lib').mkdir()
        (contents / 'bin/wine').write_text('')
        if sdl:
            (contents / 'lib' / controllers.SDL_LIBRARY).write_text('sdl')
        # the engine folder links bin/ into the app, as installed engines do
        engine = Path(root) / 'engine'
        engine.mkdir()
        (engine / 'bin').symlink_to(contents / 'bin')
        return engine / 'bin/wine', (contents / 'lib' / controllers.SDL_LIBRARY).resolve()

    def test_environment_puts_only_the_engines_sdl_first_on_the_fallback_path(self):
        with tempfile.TemporaryDirectory() as root, patch.object(controllers, 'DATA', Path(root) / 'data'):
            wine, library = self.engine(root)
            env = {}
            controllers.environment(env, wine)
            parts = env['DYLD_FALLBACK_LIBRARY_PATH'].split(':')
            folder = Path(parts[0])
            self.assertEqual(parts[1:], controllers.DYLD_DEFAULT_FALLBACK)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), [controllers.SDL_LIBRARY])
            self.assertEqual((folder / controllers.SDL_LIBRARY).resolve(), library)
            # a second launch reuses the folder without adding it twice
            controllers.environment(env, wine)
            self.assertEqual(env['DYLD_FALLBACK_LIBRARY_PATH'].split(':'), parts)

    def test_environment_keeps_an_existing_fallback_path(self):
        with tempfile.TemporaryDirectory() as root, patch.object(controllers, 'DATA', Path(root) / 'data'):
            wine, _ = self.engine(root)
            env = {'DYLD_FALLBACK_LIBRARY_PATH': '/custom/lib'}
            controllers.environment(env, wine)
            self.assertEqual(env['DYLD_FALLBACK_LIBRARY_PATH'].split(':')[1:], ['/custom/lib'])

    def test_environment_without_engine_sdl_leaves_the_loader_alone(self):
        with tempfile.TemporaryDirectory() as root, patch.object(controllers, 'DATA', Path(root) / 'data'):
            wine, _ = self.engine(root, sdl=False)
            env = {}
            controllers.environment(env, wine)
            self.assertNotIn('DYLD_FALLBACK_LIBRARY_PATH', env)

    def test_environment_repairs_a_link_left_by_a_moved_app(self):
        with tempfile.TemporaryDirectory() as root, patch.object(controllers, 'DATA', Path(root) / 'data'):
            wine, library = self.engine(root)
            env = {}
            folder = controllers.sdl_search_path(env, wine)
            link = folder / controllers.SDL_LIBRARY
            link.unlink()
            link.symlink_to('/moved/away/' + controllers.SDL_LIBRARY)
            controllers.sdl_search_path({}, wine)
            self.assertEqual(link.resolve(), library)

    def test_upgrade_imports_policy_then_restarts_only_selected_prefix(self):
        with tempfile.TemporaryDirectory() as root:
            wine, _ = self.engine(root)
            prefix = Path(root) / 'prefix'
            prefix.mkdir()
            env = {'WINEPREFIX': str(prefix)}
            with patch.object(controllers, 'configure_registry', return_value=True) as configure, \
                 patch.object(controllers.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
                self.assertTrue(controllers.apply(wine, prefix, env))
            entries = configure.call_args.args[-1]
            self.assertEqual(entries[controllers.WINEBUS], {'Enable SDL': 1, 'Map Controllers': 1})
            self.assertEqual({key.rsplit('\\', 1)[-1] for key in entries if key != controllers.WINEBUS},
                             {'054c/05c4', '054c/09cc', '054c/0ba0', '054c/0ce6', '054c/0df2'})
            self.assertTrue(all(values == {'Hidraw': 0} for key, values in entries.items()
                                if key != controllers.WINEBUS))
            server = str(Path(wine).parent / 'wineserver')
            self.assertEqual([call.args[0] for call in run.call_args_list],
                             [[server, '-k'], [server, '-w']])
            self.assertTrue(all(call.kwargs['env'] is env for call in run.call_args_list))
            self.assertFalse((prefix / controllers.PENDING_RESTART).exists())

    def test_sony_raw_hid_stays_enabled_without_a_usable_sdl_mapping(self):
        with tempfile.TemporaryDirectory() as root:
            wine, _ = self.engine(root, sdl=False)
            prefix = Path(root) / 'prefix'
            prefix.mkdir()
            with patch.object(controllers, 'configure_registry', return_value=False) as configure:
                controllers.apply(wine, prefix, {})
            entries = configure.call_args.args[-1]
            self.assertEqual(entries[controllers.WINEBUS], {'Enable SDL': 1, 'Map Controllers': 1})
            self.assertEqual(len(entries), 1 + len(controllers.SONY_PRODUCTS))
            self.assertTrue(all(values == {'Hidraw': 1} for key, values in entries.items()
                                if key != controllers.WINEBUS))
        with tempfile.TemporaryDirectory() as root:
            wine, _ = self.engine(root)
            prefix = Path(root) / 'prefix'
            prefix.mkdir()
            with patch.object(controllers, 'configure_registry', return_value=False) as configure:
                controllers.apply(wine, prefix, {'SDL_JOYSTICK_HIDAPI': '0'})
            entries = configure.call_args.args[-1]
            self.assertEqual(entries[controllers.WINEBUS], {'Enable SDL': 1, 'Map Controllers': 1})
            self.assertEqual(len(entries), 1 + len(controllers.SONY_PRODUCTS))
            self.assertTrue(all(values == {'Hidraw': 1} for key, values in entries.items()
                                if key != controllers.WINEBUS))

    def test_existing_policy_is_reused_from_active_control_set(self):
        with tempfile.TemporaryDirectory() as root:
            wine, _ = self.engine(root)
            prefix = Path(root) / 'prefix'
            prefix.mkdir()
            with patch.object(controllers, 'configure_registry', return_value=False) as configure:
                controllers.apply(wine, prefix, {})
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
                self.assertFalse(controllers.apply(wine, prefix, {}))
                run.assert_not_called()

    def test_failed_import_never_kills_session_and_failed_restart_stops_launch(self):
        with tempfile.TemporaryDirectory() as root:
            prefix = Path(root) / 'prefix'
            prefix.mkdir()
            with patch.object(controllers, 'configure_registry', side_effect=RuntimeError('import failed')), \
                 patch.object(controllers.subprocess, 'run') as run:
                with self.assertRaisesRegex(RuntimeError, 'import failed'):
                    controllers.apply('wine', prefix, {})
                run.assert_not_called()
        for result in (SimpleNamespace(returncode=2), subprocess.TimeoutExpired('wineserver', 25)):
            with tempfile.TemporaryDirectory() as root:
                prefix = Path(root) / 'prefix'
                prefix.mkdir()
                with patch.object(controllers, 'configure_registry', return_value=True), \
                     patch.object(controllers.subprocess, 'run', side_effect=[result]):
                    with self.assertRaisesRegex(RuntimeError, 'could not restart'):
                        controllers.apply('wine', prefix, {})
                self.assertTrue((prefix / controllers.PENDING_RESTART).is_file())

    def test_failed_restart_is_retried_on_the_next_launch(self):
        with tempfile.TemporaryDirectory() as root:
            wine, _ = self.engine(root)
            prefix = Path(root) / 'prefix'
            prefix.mkdir()
            with patch.object(controllers, 'configure_registry', return_value=True), \
                 patch.object(controllers.subprocess, 'run',
                              side_effect=subprocess.TimeoutExpired('wineserver', 25)):
                with self.assertRaisesRegex(RuntimeError, 'could not restart'):
                    controllers.apply(wine, prefix, {})
            self.assertTrue((prefix / controllers.PENDING_RESTART).is_file())
            with patch.object(controllers, 'configure_registry', return_value=False), \
                 patch.object(controllers.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
                self.assertFalse(controllers.apply(wine, prefix, {}))
            server = str(Path(wine).parent / 'wineserver')
            self.assertEqual([call.args[0] for call in run.call_args_list],
                             [[server, '-k'], [server, '-w']])
            self.assertFalse((prefix / controllers.PENDING_RESTART).is_file())


if __name__ == '__main__':
    unittest.main()
