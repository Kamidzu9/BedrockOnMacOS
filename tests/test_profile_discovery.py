import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_profiles as profiles
import launcher_service as service


class ProfileDiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        for module in (profiles, service):
            scope = patch.object(module, 'DATA', self.data)
            scope.start(); self.addCleanup(scope.stop)
        self.existing = profiles.create_profile('Existing player')

    def command(self, *arguments):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['launcher_service', *arguments]), contextlib.redirect_stdout(out):
            service.main()
        return json.loads(out.getvalue())

    def test_missing_selection_does_not_block_profile_list(self):
        missing = str(uuid.uuid4())
        with self.assertRaisesRegex(RuntimeError, 'no longer exists'):
            profiles.find_profile(missing)
        with patch.object(service.lifecycle, 'removed_profiles', return_value=[]):
            result = self.command('--profile', missing, 'profile-list')
        self.assertEqual([p['id'] for p in result['profiles']], ['default', self.existing['id']])
        self.assertEqual(result['dataDirectory'], str(self.data))

    def test_missing_selection_does_not_block_creation_but_still_blocks_play(self):
        missing = str(uuid.uuid4())
        with patch.object(service, 'game_running', return_value=False):
            created = self.command('--profile', missing, 'profile-create', '--name', 'Recovered choice')
        self.assertEqual(profiles.find_profile(created['id'])['name'], 'Recovered choice')
        with patch.object(service, 'game_command') as launch:
            with self.assertRaisesRegex(RuntimeError, 'no longer exists'):
                self.command('--profile', missing, 'play', '--game-dir', str(self.data / 'game'))
            launch.assert_not_called()

    def test_migration_failure_cannot_hide_a_valid_profile(self):
        with patch.object(profiles, 'adopt_legacy_prefix', side_effect=RuntimeError('Cannot rename prefix')) as migrate:
            self.assertIn(self.existing['id'], [p['id'] for p in profiles.profiles()])
            migrate.assert_not_called()
            with self.assertRaisesRegex(RuntimeError, 'Cannot rename prefix'):
                profiles.find_profile(self.existing['id'])

    def test_broken_and_missing_metadata_is_reported_without_changing_files(self):
        broken, absent = str(uuid.uuid4()), str(uuid.uuid4())
        folder = self.data / 'profiles' / broken
        folder.mkdir(); (folder / 'profile.json').write_bytes(b'{partial')
        orphan = self.data / 'profiles' / absent / 'prefixes'
        orphan.mkdir(parents=True); (orphan / 'world.marker').write_bytes(b'keep')
        result = profiles.profile_inventory()
        self.assertEqual({p['id'] for p in result['issues']}, {broken, absent})
        self.assertEqual((folder / 'profile.json').read_bytes(), b'{partial')
        self.assertEqual((orphan / 'world.marker').read_bytes(), b'keep')
        self.assertFalse((orphan.parent / 'profile.json').exists())

    def test_missing_selection_does_not_block_restore_or_recovery(self):
        missing = str(uuid.uuid4())
        with patch.object(service, 'game_running', return_value=False):
            for command, arguments, function in (
                ('profile-restore', ['--source', str(self.data / 'archive.bomprofile')], 'restore_profile'),
                ('profile-recover', ['--id', self.existing['id']], 'recover_profile')):
                with self.subTest(command=command), patch.object(service.lifecycle, function, return_value=self.existing) as operation:
                    result = self.command('--profile', missing, command, *arguments)
                    self.assertEqual(result['id'], self.existing['id'])
                    operation.assert_called_once()


if __name__ == '__main__':
    unittest.main()
