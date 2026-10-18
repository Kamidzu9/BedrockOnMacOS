"""Runner changes must retain the AppData paths actually used by Minecraft."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_user_paths as paths
import launcher_content_migration as migration


class UserPathTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.prefix = Path(temporary.name).resolve() / 'prefix'
        self.users = self.prefix / 'drive_c/users'

    def test_fresh_profiles_use_crossover_and_legacy_profiles_keep_steamuser(self):
        self.assertEqual(paths.user_directory(self.prefix), self.users / 'crossover')
        (self.users / 'steamuser').mkdir(parents=True)
        self.assertEqual(paths.user_directory(self.prefix), self.users / 'steamuser')
        (self.users / 'crossover').mkdir()
        self.assertEqual(paths.user_directory(self.prefix), self.users / 'crossover')

    def test_last_recovery_selects_the_existing_active_tree(self):
        for user in ('crossover', 'steamuser'):
            target = self.users / user / 'AppData/Roaming/Minecraft Bedrock'
            target.mkdir(parents=True)
        target = self.users / 'steamuser/AppData/Roaming/Minecraft Bedrock'
        (target / migration.MARKER).write_text(json.dumps({
            'version': 1, 'target': target.relative_to(self.prefix).as_posix(), 'sources': []}))
        self.assertEqual(paths.user_directory(self.prefix), self.users / 'steamuser')

    def test_gamehub_shell_folders_point_to_crossover_without_moving_data(self):
        saved = self.users / 'crossover/AppData/Roaming/precious'
        saved.parent.mkdir(parents=True); saved.write_bytes(b'save')
        (self.users / 'steamuser').mkdir()
        with patch.object(paths, 'configure_registry', return_value=True) as configure, \
                patch.object(paths.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
            roaming = paths.apply('/runtime/bin/wine', self.prefix, {'WINEPREFIX': str(self.prefix)})
        entries = configure.call_args.args[3]
        self.assertEqual(configure.call_args.kwargs, {'hive': 'HKEY_CURRENT_USER'})
        self.assertTrue(all(value == {'AppData': r'C:\users\crossover\AppData\Roaming',
                                     'Local AppData': r'C:\users\crossover\AppData\Local'}
                            for value in entries.values()))
        self.assertEqual(roaming, saved.parent)
        self.assertEqual(saved.read_bytes(), b'save')
        self.assertEqual([call.args[0][-1] for call in run.call_args_list], ['-k', '-w'])

    def test_unchanged_paths_do_not_restart_wine(self):
        with patch.object(paths, 'configure_registry', return_value=False), \
                patch.object(paths.subprocess, 'run') as run:
            paths.apply('/runtime/bin/wine', self.prefix, {})
        run.assert_not_called()

    def test_new_profile_choice_survives_wineboot_creating_steamuser(self):
        selected = paths.user_directory(self.prefix)
        (self.users / 'steamuser').mkdir(parents=True)
        with patch.object(paths, 'configure_registry', return_value=False):
            roaming = paths.apply('/runtime/bin/wine', self.prefix, {}, user=selected)
        self.assertEqual(roaming, self.users / 'crossover/AppData/Roaming')

    def test_linked_user_folder_is_rejected_before_registry_or_files_change(self):
        self.users.mkdir(parents=True)
        (self.users / 'crossover').symlink_to(self.prefix.parent, target_is_directory=True)
        with patch.object(paths, 'configure_registry') as configure:
            with self.assertRaisesRegex(RuntimeError, 'linked'):
                paths.apply('/runtime/bin/wine', self.prefix, {})
        configure.assert_not_called()


if __name__ == '__main__':
    unittest.main()
