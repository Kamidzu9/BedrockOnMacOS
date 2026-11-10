"""Recovery must preserve complete worlds, account boundaries and rollback."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_content as content
import launcher_content_migration as migration


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.prefix = Path(temporary.name).resolve() / 'prefix'
        self.roaming = self.prefix / 'drive_c/users/crossover/AppData/Roaming'

    def game(self, user, edition='Minecraft Bedrock', account='123'):
        return self.prefix / ('drive_c/users/' + user + '/AppData/Roaming/' + edition + '/Users/' + account + '/games/com.mojang')

    def world(self, user, name, value=b'world', edition='Minecraft Bedrock', account='123'):
        folder = self.game(user, edition, account) / 'minecraftWorlds' / name
        (folder / 'db').mkdir(parents=True)
        (folder / 'db/data.ldb').write_bytes(value)
        (folder / 'level.dat').write_bytes(value)
        (folder / 'levelname.txt').write_text(name)
        return folder

    def recover(self):
        return migration.recover(self.prefix, self.roaming, emit=lambda text: None)

    def test_old_and_new_worlds_visible_once_with_unchanged_originals_and_backup(self):
        old = self.world('steamuser', 'old')
        new = self.world('crossover', 'new')
        legacy_digest = migration.signature(old)
        current_digest = migration.signature(new.parents[5])
        backups = self.recover()
        self.assertEqual(migration.signature(old), legacy_digest)
        self.assertEqual(migration.signature(Path(backups[0])), current_digest)
        self.assertEqual({w['name'] for w in content.worlds(self.prefix)}, {'old', 'new'})
        self.assertEqual(len(content.worlds(self.prefix)), 2)
        self.assertTrue(all('/crossover/' in w['path'] for w in content.worlds(self.prefix)))
        self.assertEqual(self.recover(), [])
        self.assertEqual(len(content.worlds(self.prefix)), 2)

    def test_world_database_conflicts_preserve_two_complete_versions(self):
        old = self.world('steamuser', 'same', b'legacy')
        new = self.world('crossover', 'same', b'current')
        (old / 'db/legacy-only.ldb').write_bytes(b'legacy')
        (new / 'db/current-only.ldb').write_bytes(b'current')
        self.recover()
        worlds = list((self.game('crossover') / 'minecraftWorlds').iterdir())
        self.assertEqual(len(worlds), 2)
        self.assertEqual((new / 'level.dat').read_bytes(), b'current')
        recovered = next(p for p in worlds if '.recovered-' in p.name)
        self.assertEqual((recovered / 'level.dat').read_bytes(), b'legacy')
        self.assertFalse((recovered / 'db/current-only.ldb').exists())
        self.assertFalse((new / 'db/legacy-only.ldb').exists())

    def test_identical_world_is_not_duplicated(self):
        self.world('steamuser', 'same')
        self.world('crossover', 'same')
        self.recover()
        self.assertEqual(len(content.worlds(self.prefix)), 1)

    def test_changes_in_previously_migrated_user_are_recovered_on_later_launches(self):
        self.world('steamuser', 'first')
        self.recover()
        self.world('steamuser', 'later')
        self.recover()
        self.assertEqual({w['name'] for w in content.worlds(self.prefix)}, {'first', 'later'})
        self.assertEqual(self.recover(), [])

    def test_source_snapshot_preserves_conflicting_pack_without_overwriting_active_pack(self):
        for user, value in [('steamuser', b'old pack'), ('crossover', b'current pack')]:
            pack = self.game(user, account='Shared') / 'resource_packs/same'
            pack.mkdir(parents=True)
            (pack / 'manifest.json').write_bytes(value)
        self.recover()
        self.assertEqual((self.game('crossover', account='Shared') / 'resource_packs/same/manifest.json').read_bytes(), b'current pack')
        copies = list((self.prefix / '.blockintosh-content-backups').glob('*/sources/steamuser/Minecraft Bedrock/Users/Shared/games/com.mojang/resource_packs/same/manifest.json'))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), b'old pack')

    def test_new_changes_in_migrated_roots_are_included_in_profile_export_inventory(self):
        self.world('steamuser', 'first')
        self.recover()
        later = self.world('steamuser', 'not-launched-yet')
        import launcher_profile_lifecycle as lifecycle
        roots = [p for p, _ in lifecycle.data_roots({'prefixes': {'mcsoda-x64': str(self.prefix)}})]
        self.assertTrue(any(later.is_relative_to(root) for root in roots))

    def test_source_backup_failure_cannot_publish_a_partial_union(self):
        old = self.world('steamuser', 'old')
        new = self.world('crossover', 'new')
        before = migration.signature(new.parents[5])
        clone = migration.clone
        def copy(source, destination):
            if 'sources' in destination.parts:
                raise OSError('Backup disk full')
            return clone(source, destination)
        with patch.object(migration, 'clone', side_effect=copy), self.assertRaisesRegex(OSError, 'Backup disk full'):
            self.recover()
        self.assertEqual(migration.signature(new.parents[5]), before)
        self.assertTrue(old.is_dir())

    def test_active_target_changes_abort_without_replacing_them(self):
        self.world('steamuser', 'old')
        new = self.world('crossover', 'new')
        merge = migration.merge
        def mutate(source, destination):
            result = merge(source, destination)
            (new / 'db/live.ldb').write_bytes(b'newly written data')
            return result
        with patch.object(migration, 'merge', side_effect=mutate), self.assertRaisesRegex(RuntimeError, 'active Minecraft data changed'):
            self.recover()
        self.assertEqual((new / 'db/live.ldb').read_bytes(), b'newly written data')

    def test_returning_to_another_runtime_user_does_not_hide_both_trees(self):
        self.world('steamuser', 'old')
        self.world('crossover', 'new')
        self.recover()
        migration.recover(self.prefix, self.prefix / 'drive_c/users/steamuser/AppData/Roaming', emit=lambda text: None)
        saves = content.worlds(self.prefix)
        self.assertEqual(len(saves), 2)
        self.assertTrue(all('/steamuser/' in w['path'] for w in saves))

    def test_accounts_release_and_preview_stay_separate(self):
        self.world('steamuser', 'one', account='111')
        self.world('steamuser', 'two', account='222')
        self.world('steamuser', 'preview', edition='Minecraft Bedrock Preview', account='111')
        self.recover()
        self.assertTrue((self.game('crossover', account='111') / 'minecraftWorlds/one/level.dat').is_file())
        self.assertFalse((self.game('crossover', account='111') / 'minecraftWorlds/two').exists())
        self.assertTrue((self.game('crossover', 'Minecraft Bedrock Preview', '111') / 'minecraftWorlds/preview/level.dat').is_file())
        self.assertEqual(len(content.worlds(self.prefix)), 3)

    def test_copy_failure_does_not_publish_or_modify_originals(self):
        old = self.world('steamuser', 'old')
        new = self.world('crossover', 'new')
        before = migration.signature(new.parents[5])
        with patch.object(migration, 'merge', side_effect=OSError('Disk full')):
            with self.assertRaisesRegex(OSError, 'Disk full'): self.recover()
        self.assertEqual(migration.signature(new.parents[5]), before)
        self.assertTrue(old.is_dir())
        self.assertEqual(len(content.worlds(self.prefix)), 2)
        self.assertFalse(list(self.roaming.glob('.blockintosh-recover-*')))

    def test_publish_failure_rolls_back_destination(self):
        self.world('steamuser', 'old')
        new = self.world('crossover', 'new')
        before = migration.signature(new.parents[5])
        rename = Path.rename
        def fail_stage(path, destination):
            if path.name in migration.EDITIONS and path.parent.name.startswith('.blockintosh-recover-'):
                raise OSError('Cannot publish')
            return rename(path, destination)
        with patch.object(Path, 'rename', fail_stage):
            with self.assertRaisesRegex(OSError, 'Cannot publish'): self.recover()
        self.assertEqual(migration.signature(new.parents[5]), before)

    def test_linked_user_or_marker_cannot_write_outside_profile(self):
        self.world('steamuser', 'old')
        outside = self.prefix.parent / 'outside'
        outside.mkdir()
        self.roaming.parent.mkdir(parents=True)
        self.roaming.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(RuntimeError, 'linked'): self.recover()
        self.assertFalse(list(outside.iterdir()))
        self.roaming.unlink()
        target = self.roaming / 'Minecraft Bedrock'
        target.mkdir(parents=True)
        (target / migration.MARKER).symlink_to(outside / 'marker.json')
        with self.assertRaisesRegex(RuntimeError, 'linked'): self.recover()
        self.assertFalse(list(outside.iterdir()))

    def test_linked_pack_keeps_its_original_source(self):
        self.world('steamuser', 'old')
        pack = self.prefix / 'pack-source'
        pack.mkdir()
        (pack / 'manifest.json').write_text('{}')
        shared = self.game('steamuser', account='Shared')
        (shared / 'resource_packs').mkdir(parents=True)
        (shared / 'resource_packs/linked').symlink_to(pack, target_is_directory=True)
        self.recover()
        target = self.game('crossover', account='Shared') / 'resource_packs/linked'
        self.assertTrue(target.is_symlink())
        self.assertEqual(target.resolve(), pack)

    def test_latest_options_and_shared_imports_use_recovered_runtime_user(self):
        for user in ['steamuser', 'crossover']:
            path = self.game(user) / 'minecraftpe'
            path.mkdir(parents=True)
            (path / 'options.txt').write_text(user)
            self.game(user, account='Shared').mkdir(parents=True)
        self.recover()
        self.assertEqual(content.active_content(self.prefix), self.game('crossover'))
        self.assertEqual(content.shared_content(self.prefix), self.game('crossover', account='Shared'))
        self.assertEqual(content.latest_options(self.prefix).read_text(), 'crossover')

    def test_runtime_query_uses_actual_appdata_and_refuses_running_game(self):
        def query(command, **kwargs):
            if command[0] == '/usr/bin/pgrep': return SimpleNamespace(returncode=1)
            kwargs['stdout'].write('C:\\users\\custom\\AppData\\Roaming\r\n')
            return SimpleNamespace(returncode=0)
        with patch.object(migration.subprocess, 'run', side_effect=query), \
                patch.object(migration, 'recover') as recover:
            migration.prepare('/wine', self.prefix, {'WINEPREFIX': str(self.prefix)})
            self.assertEqual(recover.call_args.args[1], self.prefix / 'drive_c/users/custom/AppData/Roaming')
        with patch.object(migration.subprocess, 'run', return_value=SimpleNamespace(returncode=0)), \
                patch.object(migration, 'recover') as recover:
            with self.assertRaisesRegex(RuntimeError, 'Close Minecraft'): migration.prepare('/wine', self.prefix, {})
            recover.assert_not_called()

    def test_runtime_query_rejects_escape_or_unrecognized_folder(self):
        for value in ['Z:\\outside', 'C:\\users\\..\\outside', '%APPDATA%', 'C:\\windows']:
            def query(command, **kwargs):
                if command[0] == '/usr/bin/pgrep': return SimpleNamespace(returncode=1)
                kwargs['stdout'].write(value)
                return SimpleNamespace(returncode=0)
            with self.subTest(value=value), patch.object(migration.subprocess, 'run', side_effect=query):
                with self.assertRaises(RuntimeError): migration.prepare('/wine', self.prefix, {})


if __name__ == '__main__': unittest.main()
