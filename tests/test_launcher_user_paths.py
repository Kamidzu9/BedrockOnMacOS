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
        scope = patch.object(paths, 'profile_sid', return_value='S-1-5-21-0-0-0-1000')
        scope.start(); self.addCleanup(scope.stop)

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
        machine = configure.call_args_list[0].args[3]
        self.assertEqual(machine[r'Software\Microsoft\Windows NT\CurrentVersion\ProfileList\S-1-5-21-0-0-0-1000'],
                         {'ProfileImagePath': r'C:\users\crossover'})
        self.assertEqual(configure.call_args.kwargs, {'hive': 'HKEY_CURRENT_USER'})
        self.assertTrue(all(value == {'AppData': r'C:\users\crossover\AppData\Roaming',
                                     'Local AppData': r'C:\users\crossover\AppData\Local',
                                     '{5E6C858F-0E22-4760-9AFE-EA3317B67173}': r'C:\users\crossover',
                                     '{A520A1A4-1780-4FF6-BD18-167343C5AF16}': r'C:\users\crossover\AppData\LocalLow'}
                            for key, value in entries.items() if key != 'Volatile Environment'))
        self.assertEqual(entries['Volatile Environment']['USERPROFILE'], r'C:\users\crossover')
        self.assertEqual(entries['Volatile Environment']['TEMP'], r'C:\users\crossover\AppData\Local\Temp')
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

    def test_mac_named_existing_data_wins_over_empty_legacy_user(self):
        (self.users / 'crossover').mkdir(parents=True)
        data = self.users / 'player/AppData/Roaming/Minecraft Bedrock'
        data.mkdir(parents=True)
        self.assertEqual(paths.user_directory(self.prefix), self.users / 'player')

    def test_registry_binding_and_launch_environment_use_the_same_profile(self):
        user = self.users / 'player'
        user.mkdir(parents=True)
        registry = self.prefix / 'user.reg'
        registry.write_text('"AppData"="C:\\\\users\\\\player\\\\AppData\\\\Roaming"\n')
        (self.users / 'crossover').mkdir()
        self.assertEqual(paths.user_directory(self.prefix), user)
        env = {'USERPROFILE': r'C:\users\steamuser', 'TEMP': r'C:\users\steamuser\Temp'}
        with patch.object(paths, 'configure_registry', return_value=False):
            paths.apply('/runtime/bin/wine', self.prefix, env)
        self.assertEqual(env['USERPROFILE'], r'C:\users\player')
        self.assertEqual(env['APPDATA'], r'C:\users\player\AppData\Roaming')
        self.assertEqual(env['LOCALAPPDATA'], r'C:\users\player\AppData\Local')
        self.assertEqual(env['TMP'], env['TEMP'])
        self.assertEqual(env['HOMEPATH'], r'\users\player')

    def test_owner_data_access_is_restored_without_following_addon_links(self):
        data = self.users / 'crossover/AppData/Roaming/Minecraft Bedrock'
        data.mkdir(parents=True)
        saved = data / 'world.dat'; saved.write_bytes(b'world'); saved.chmod(0o400)
        outside = self.prefix.parent / 'external-pack'; outside.mkdir()
        file = outside / 'unchanged'; file.write_bytes(b'pack'); file.chmod(0o400)
        (data / 'linked-pack').symlink_to(outside, target_is_directory=True)
        with patch.object(paths, 'configure_registry', return_value=False):
            paths.apply('/runtime/bin/wine', self.prefix, {})
        self.assertTrue(saved.stat().st_mode & 0o200)
        self.assertEqual(saved.read_bytes(), b'world')
        self.assertFalse(file.stat().st_mode & 0o200)


if __name__ == '__main__':
    unittest.main()
