"""Profile lifecycle data preservation, identity boundaries and rollback checks."""
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_accounts as accounts
import launcher_content as content
import launcher_profile_lifecycle as lifecycle
import launcher_profiles as profiles
import launcher_runtime_compat as compat
import launcher_service as service
import launcher_xbox as xbox


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        integrity = patch.object(service.launcher_installation, 'verify')
        integrity.start(); self.addCleanup(integrity.stop)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name) / 'data'
        self.exports = Path(temporary.name) / 'exports'
        for module in (profiles, accounts, service, xbox):
            scope = patch.object(module, 'DATA', self.data)
            scope.start(); self.addCleanup(scope.stop)
        scope = patch.object(lifecycle, 'stop_profile')
        self.stop = scope.start(); self.addCleanup(scope.stop)
        self.profile = profiles.create_profile('Adventure')
        self.prefix = Path(self.profile['prefixes']['mcsoda-x64'])
        self.root = self.prefix / 'drive_c/users/steamuser/AppData/Roaming/Minecraft Bedrock/Users'
        self.shared = self.root / 'Shared/games/com.mojang'
        self.world = self.root / '12345/games/com.mojang/minecraftWorlds/Save'
        (self.world / 'db').mkdir(parents=True)
        (self.world / 'db/data.ldb').write_bytes(b'world database')
        (self.world / 'level.dat').write_bytes(b'world metadata')
        (self.shared / 'minecraftpe').mkdir(parents=True)
        (self.shared / 'minecraftpe/options.txt').write_bytes(b'gfx_vsync:1\r\n')
        (self.prefix / 'system.reg').write_text('registry-secret-must-not-travel')
        (self.root / '12345/token-cache.json').write_text('cache-secret-must-not-travel')
        self.archive = self.exports / 'Adventure.bomprofile'

    def zip(self, entries):
        self.exports.mkdir(exist_ok=True)
        with zipfile.ZipFile(self.archive, 'w') as archive:
            for path, value in entries: archive.writestr(path, value)
        return self.archive

    def manifest(self):
        return ('profile.json', json.dumps({'format': 'BedrockOnMacOS-profile', 'version': 1, 'name': 'Imported'}))

    def test_permanent_delete_erases_profile_backups_and_references_preserves_shared_data(self):
        identifier = self.profile['id']
        other = profiles.create_profile('Keep me')
        account = accounts.add()
        accounts.select(account)
        accounts.assign(identifier, account)
        backups = self.data / 'backups' / identifier
        backups.mkdir(parents=True)
        (backups / 'world.mcworld').write_bytes(b'backup')
        build = self.data / 'games/release/build'
        build.mkdir(parents=True)
        (build / 'Minecraft.Windows.exe').write_bytes(b'shared game')
        result = lifecycle.delete_profile(identifier)
        self.assertEqual(result['id'], identifier)
        self.stop.assert_called_once()
        self.assertFalse((self.data / 'profiles' / identifier).exists())
        self.assertFalse((self.data / 'removed-profiles' / identifier).exists())
        self.assertFalse(backups.exists())
        self.assertNotIn(identifier, accounts.state()['profiles'])
        self.assertNotIn(identifier, accounts.state()['storeProfiles'])
        self.assertEqual(accounts.state()['selected'], account)
        self.assertEqual(accounts.find_account(account)['id'], account)
        self.assertEqual(profiles.find_profile(other['id'])['name'], 'Keep me')
        self.assertTrue((build / 'Minecraft.Windows.exe').exists())

    def test_permanent_delete_of_archived_profile_cannot_be_recovered(self):
        identifier = self.profile['id']
        lifecycle.remove_profile(identifier)
        lifecycle.delete_profile(identifier, removed=True)
        self.assertEqual(lifecycle.removed_profiles(), [])
        with self.assertRaises(RuntimeError): lifecycle.recover_profile(identifier)

    def test_delete_refuses_default_missing_profile_and_linked_backup_before_stopping(self):
        for identifier in ('default', '../outside'):
            with self.assertRaises(RuntimeError): lifecycle.delete_profile(identifier)
        outside = self.exports
        outside.mkdir()
        (outside / 'keep').write_bytes(b'untouched')
        backups = self.data / 'backups'
        backups.mkdir()
        (backups / self.profile['id']).symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(RuntimeError, 'symbolic links'):
            lifecycle.delete_profile(self.profile['id'])
        self.stop.assert_not_called()
        self.assertTrue(self.world.exists())
        self.assertEqual((outside / 'keep').read_bytes(), b'untouched')

    def test_delete_stop_failure_keeps_profile_and_backups(self):
        self.stop.side_effect = RuntimeError('still running')
        with self.assertRaisesRegex(RuntimeError, 'still running'):
            lifecycle.delete_profile(self.profile['id'])
        self.assertTrue(self.world.exists())

    def test_service_blocks_permanent_delete_while_game_is_running(self):
        with patch.object(service, 'game_running', return_value=True), \
                patch.object(sys, 'argv', ['launcher_service', '--profile', self.profile['id'], 'profile-delete']):
            with self.assertRaisesRegex(RuntimeError, 'Close the current Minecraft'):
                service.main()
        self.stop.assert_not_called()
        self.assertTrue(self.world.exists())

    def test_all_runtime_data_roundtrip_excludes_credentials_and_does_not_select_identity(self):
        second = Path(self.profile['prefixes']['gamehub-fex']) / 'drive_c/users/steamuser/AppData/Roaming/Minecraft Bedrock/Users/Shared/games/com.mojang/resource_packs/pack'
        second.mkdir(parents=True); (second / 'manifest.json').write_bytes(b'pack fixture')
        account = accounts.add(); accounts.select(account)
        lifecycle.archive_profile(self.profile['id'], self.archive)
        with zipfile.ZipFile(self.archive) as archive:
            self.assertIsNone(archive.testzip())
            self.assertFalse(any('reg' in p or 'token-cache' in p for p in archive.namelist()))
            self.assertIn('data/mcsoda-x64/steamuser/12345/minecraftWorlds/Save/db/data.ldb', archive.namelist())
        restored = lifecycle.restore_profile(self.archive)
        self.assertNotEqual(restored['id'], self.profile['id'])
        self.assertEqual(accounts.selection(restored['id']), 'offline')
        self.assertIsNone(accounts.resolve(restored['id']))
        self.assertEqual(accounts.store_scope(restored['id']), restored['id'])
        self.assertEqual(accounts.state()['selected'], account)
        self.assertEqual(len(profiles.profiles()), 3)
        original = {relative.as_posix(): path.read_bytes() for folder, relative in lifecycle.data_roots(self.profile)
                    for path in content.regular_tree(folder)
                    for relative in [relative / path.relative_to(folder)]}
        result = {relative.as_posix(): path.read_bytes() for folder, relative in lifecycle.data_roots(restored)
                  for path in content.regular_tree(folder)
                  for relative in [relative / path.relative_to(folder)]}
        self.assertEqual(original, result)
        self.assertEqual(stat.S_IMODE(self.archive.stat().st_mode), 0o600)
        self.assertFalse((Path(restored['prefixes']['mcsoda-x64']) / 'system.reg').exists())

    def test_empty_directories_are_preserved_and_exports_respect_restore_budget(self):
        empty = self.world / 'empty-folder'
        empty.mkdir()
        lifecycle.archive_profile(self.profile['id'], self.archive)
        restored = lifecycle.restore_profile(self.archive)
        restored_empty = Path(restored['prefixes']['mcsoda-x64']) / empty.relative_to(self.prefix)
        self.assertTrue(restored_empty.is_dir())
        with patch.object(content, 'MAX_ARCHIVE_BYTES', 1):
            with self.assertRaises(RuntimeError):
                lifecycle.archive_profile(self.profile['id'], self.exports / 'oversized.bomprofile')
        self.assertFalse((self.exports / 'oversized.bomprofile').exists())

    def test_archive_preserves_preview_legacy_and_local_account_saves_separately(self):
        base = self.prefix / 'drive_c/users/steamuser/AppData'
        roots = [
            base / 'Roaming/Minecraft Bedrock Preview/Users/12345/games/com.mojang',
            base / 'Roaming/Minecraft Bedrock/Users/local-user-id/games/com.mojang',
            base / 'Local/Packages/Microsoft.MinecraftUWP_fixture/LocalState/games/com.mojang',
            base / 'Local/Packages/Microsoft.MinecraftWindowsBeta_fixture/LocalState/games/com.mojang',
        ]
        expected = {}
        for index, root in enumerate(roots):
            world = root / 'minecraftWorlds/SameName/db'
            world.mkdir(parents=True)
            path = world / 'data.ldb'
            path.write_bytes(b'isolated save ' + bytes([index]))
            expected[path.relative_to(self.prefix)] = path.read_bytes()
        lifecycle.archive_profile(self.profile['id'], self.archive)
        restored = lifecycle.restore_profile(self.archive)
        prefix = Path(restored['prefixes']['mcsoda-x64'])
        for relative, data in expected.items():
            self.assertEqual((prefix / relative).read_bytes(), data)
        self.assertEqual((self.world / 'level.dat').read_bytes(), b'world metadata')
        self.assertEqual(accounts.selection(restored['id']), 'offline')

    def test_version_two_rejects_legacy_packages_outside_minecraft(self):
        manifest = json.loads(self.manifest()[1])
        manifest['version'] = 2
        self.zip([('profile.json', json.dumps(manifest)),
                  ('data-uwp/mcsoda-x64/steamuser/OtherApp_fixture/level.dat', 'bad')])
        with self.assertRaises(RuntimeError):
            lifecycle.restore_profile(self.archive)
        self.assertEqual(len(profiles.profiles()), 2)

    def test_archives_do_not_export_or_restore_app_wide_compatibility(self):
        compat.save(True)
        lifecycle.archive_profile(self.profile['id'], self.archive)
        with zipfile.ZipFile(self.archive) as archive:
            manifest = json.loads(archive.read('profile.json'))
            self.assertNotIn('previewRuntimeCompatibility', manifest)
            self.assertNotIn(compat.SETTING, manifest)
        compat.save(False)
        # Legacy archives remain importable, but their old per-profile opt-in
        # must not change the app-wide choice or become a migration candidate.
        manifest['previewRuntimeCompatibility'] = True
        self.zip([('profile.json', json.dumps(manifest))])
        restored = lifecycle.restore_profile(self.archive)
        self.assertFalse(compat.enabled())
        restored_settings = json.loads((self.data / 'profiles' / restored['id'] / 'launch-settings.json').read_text())
        self.assertNotIn('previewRuntimeCompatibility', restored_settings)

    def test_export_validates_import_paths_and_manifest_only_archive_budget(self):
        (self.world / 'bad:name').write_text('invalid archive path')
        with self.assertRaises(RuntimeError): lifecycle.archive_profile(self.profile['id'], self.archive)
        self.assertFalse(self.archive.exists())
        empty = profiles.create_profile('Empty')
        with patch.object(content, 'MAX_ARCHIVE_BYTES', 1):
            with self.assertRaises(RuntimeError): lifecycle.archive_profile(empty['id'], self.archive)
        self.assertFalse(self.archive.exists())

    def test_existing_export_and_export_inside_prefix_never_overwrite(self):
        lifecycle.archive_profile(self.profile['id'], self.archive)
        original = self.archive.read_bytes()
        with self.assertRaises(RuntimeError): lifecycle.archive_profile(self.profile['id'], self.archive)
        self.assertEqual(self.archive.read_bytes(), original)
        with self.assertRaises(RuntimeError): lifecycle.archive_profile(self.profile['id'], self.world / 'bad.bomprofile')

    def test_unsafe_or_non_data_archives_publish_no_profile_or_account_binding(self):
        before = accounts.state()
        for path in ('../outside', 'data/mcsoda-x64/steamuser/Shared/../../system.reg',
                     'system.reg', 'data/unknown/steamuser/Shared/level.dat',
                     'data/mcsoda-x64/steamuser/unknown/level.dat'):
            with self.subTest(path=path):
                self.zip([self.manifest(), (path, 'secret')])
                with self.assertRaises(RuntimeError): lifecycle.restore_profile(self.archive)
                self.assertEqual(len(profiles.profiles()), 2)
                self.assertEqual(accounts.state(), before)
                self.assertFalse(any((self.data / 'profiles').glob('.profile-restore-*')))

    def test_archive_written_under_the_former_engine_name_still_restores(self):
        world = 'data/' + profiles.LEGACY_ENGINE + '/steamuser/12345/minecraftWorlds/Save/level.dat'
        self.zip([self.manifest(), (world, 'old save')])
        restored = lifecycle.restore_profile(self.archive)
        prefix = Path(restored['prefixes'][profiles.ENGINE])
        level = (prefix / 'drive_c/users/steamuser/AppData/Roaming/Minecraft Bedrock/Users/12345'
                 / 'games/com.mojang/minecraftWorlds/Save/level.dat')
        self.assertEqual(level.read_text(), 'old save')
        self.assertFalse(Path(restored['prefixes'][profiles.LEGACY_ENGINE]).exists())

    def test_corrupt_manifest_and_expansion_budget_leave_no_profile(self):
        for manifest in ('[]', '{}', '{broken', json.dumps({'format': 'BedrockOnMacOS-profile', 'version': 999})):
            self.zip([('profile.json', manifest)])
            with self.assertRaises((RuntimeError, ValueError)): lifecycle.restore_profile(self.archive)
        self.zip([self.manifest()])
        with patch.object(content, 'MAX_ARCHIVE_BYTES', 1):
            with self.assertRaises(RuntimeError): lifecycle.restore_profile(self.archive)
        self.assertEqual(len(profiles.profiles()), 2)

    def test_archive_rejects_symlink_and_does_not_publish_partial_export(self):
        (self.world / 'escape').symlink_to(self.data / 'outside')
        with self.assertRaises(RuntimeError): lifecycle.archive_profile(self.profile['id'], self.archive)
        self.assertFalse(self.archive.exists())
        self.assertFalse(any(self.exports.glob('.profile-export-*')))
        link = zipfile.ZipInfo('data/mcsoda-x64/steamuser/Shared/link')
        link.create_system = 3; link.external_attr = (stat.S_IFLNK | 0o777) << 16
        self.zip([self.manifest(), (link, '/outside')])
        with self.assertRaises(RuntimeError): lifecycle.restore_profile(self.archive)

    def test_remove_and_recover_keep_worlds_accounts_store_binding_and_prefix_links(self):
        account = accounts.add(); accounts.select(account)
        accounts.assign(self.profile['id'], account)
        scope = accounts.store_scope(self.profile['id'])
        link = self.prefix / 'dosdevices/z:'
        link.parent.mkdir(); link.symlink_to('/')
        lifecycle.remove_profile(self.profile['id'])
        self.assertEqual(len(profiles.profiles()), 1)
        self.assertEqual(lifecycle.removed_profiles(), [{'id': self.profile['id'], 'name': 'Adventure'}])
        self.assertFalse(self.prefix.exists())
        self.assertEqual(accounts.state()['selected'], account)
        self.assertEqual(accounts.state()['profiles'][self.profile['id']], account)
        result = lifecycle.recover_profile(self.profile['id'])
        self.assertEqual(result, self.profile)
        self.assertEqual((self.world / 'db/data.ldb').read_bytes(), b'world database')
        self.assertTrue(link.is_symlink())
        self.assertEqual(accounts.store_scope(self.profile['id']), scope)
        self.assertEqual(lifecycle.removed_profiles(), [])

    def test_removed_legacy_account_is_adopted_before_profile_disappears(self):
        profiles.atomic_json(self.data / 'accounts' / self.profile['id'] / 'account.json', {'linked': True})
        lifecycle.remove_profile(self.profile['id'])
        self.assertEqual(accounts.find_account(self.profile['id'])['storeScope'], self.profile['id'])

    def test_stop_failure_keeps_profile_and_repair_backup_is_required(self):
        self.stop.side_effect = RuntimeError('Wine could not stop')
        with self.assertRaises(RuntimeError): lifecycle.remove_profile(self.profile['id'])
        with self.assertRaises(RuntimeError): lifecycle.repair_backup(self.profile['id'])
        self.assertEqual(profiles.find_profile(self.profile['id']), self.profile)
        self.assertEqual(lifecycle.removed_profiles(), [])
        self.assertFalse(any(self.data.glob('backups/**/*.bomprofile')))

    def test_default_remove_and_recovery_overwrite_are_rejected(self):
        with self.assertRaises(RuntimeError): lifecycle.remove_profile('default')
        lifecycle.remove_profile(self.profile['id'])
        destination = self.data / 'profiles' / self.profile['id']
        destination.mkdir()
        (destination / 'keep').write_text('existing data')
        with self.assertRaises(RuntimeError): lifecycle.recover_profile(self.profile['id'])
        self.assertEqual((destination / 'keep').read_text(), 'existing data')

    def test_failed_restore_publication_rolls_back_account_references(self):
        lifecycle.archive_profile(self.profile['id'], self.archive)
        original = accounts.state()
        rename = Path.rename
        def fail_publication(path, target):
            if path.name == 'profile': raise OSError('simulated publication failure')
            return rename(path, target)
        with patch.object(Path, 'rename', fail_publication):
            with self.assertRaises(OSError): lifecycle.restore_profile(self.archive)
        self.assertEqual(accounts.state(), original)
        self.assertEqual(len(profiles.profiles()), 2)

    def test_game_running_and_operation_lock_block_removal(self):
        args = ['launcher_service.py', '--profile', self.profile['id'], 'profile-remove']
        with patch.object(sys, 'argv', args), patch.object(service, 'game_running', return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'Close'): service.main()
        import fcntl
        with (self.data / 'operation.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with patch.object(sys, 'argv', args):
                with self.assertRaisesRegex(RuntimeError, 'Another launcher'): service.main()
        self.assertEqual(profiles.find_profile(self.profile['id']), self.profile)

    def test_default_override_archive_and_repair_use_only_the_explicit_prefix(self):
        lifecycle.archive_profile('default', self.archive, prefix_override=self.prefix, engine='mcsoda-x64')
        self.assertEqual(self.stop.call_args.args[0]['prefixes'], {'mcsoda-x64': str(self.prefix.resolve())})
        with zipfile.ZipFile(self.archive) as archive:
            self.assertIn('data/mcsoda-x64/steamuser/12345/minecraftWorlds/Save/level.dat', archive.namelist())
        backup = lifecycle.repair_backup('default', prefix_override=self.prefix, engine='mcsoda-x64')
        self.assertTrue(Path(backup).is_file())
        with self.assertRaises(RuntimeError):
            lifecycle.archive_profile(self.profile['id'], self.exports / 'bad.bomprofile', prefix_override=self.prefix, engine='mcsoda-x64')

    def test_repair_never_starts_runtime_without_successful_data_backup(self):
        argv = ['launcher_service.py', '--profile', self.profile['id'], 'repair', '--game-dir', str(self.data)]
        binary = self.data / 'xodus'; binary.write_bytes(b'BOM_XODUS_PROFILE')
        with patch.object(sys, 'argv', argv), patch.object(service, 'game_running', return_value=False), \
                patch.object(service, 'game_record', return_value={'path': 'fixture'}), patch.object(service, 'XODUS', binary), \
                patch.object(service, 'require_rosetta'), \
                patch.object(lifecycle, 'repair_backup', side_effect=RuntimeError('backup failed')), \
                patch.object(service, 'run_streamed') as run:
            with self.assertRaisesRegex(RuntimeError, 'backup failed'): service.main()
            run.assert_not_called()

    def test_archive_path_components_cannot_collide_or_change_file_kind(self):
        for entries in ([('Data/File', 'a'), ('data/Other', 'b')], [('parent', 'a'), ('parent/child', 'b')], [('caf\u00e9/file', 'a'), ('cafe\u0301/other', 'b')]):
            archive = self.zip([self.manifest()] + entries)
            with self.assertRaises(RuntimeError): lifecycle.restore_profile(archive)
        self.assertEqual(len(profiles.profiles()), 2)


if __name__ == '__main__': unittest.main()
