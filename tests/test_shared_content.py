"""Shared data must survive runtime switches, interruption and profile actions."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_content as content
import launcher_accounts as accounts
import launcher_content_migration as migration
import launcher_profile_lifecycle as lifecycle
import launcher_profiles as profiles
import launcher_shared_content as shared


class SharedContentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name).resolve() / 'data'
        for module in (profiles, accounts):
            scope = patch.object(module, 'DATA', self.data)
            scope.start(); self.addCleanup(scope.stop)
        closed = patch.object(shared, 'game_closed')
        self.closed = closed.start(); self.addCleanup(closed.stop)
        self.record = profiles.create_profile('Survival')
        self.root = self.data / 'profiles' / self.record['id']
        self.fex = Path(self.record['prefixes']['metalsharp-fex'])
        self.rosetta = Path(self.record['prefixes']['mcsoda-x64'])

    def edition(self, prefix, user='crossover', edition='Minecraft Bedrock'):
        return prefix / 'drive_c/users' / user / 'AppData/Roaming' / edition

    def game(self, prefix, user='crossover', edition='Minecraft Bedrock', account='123'):
        return self.edition(prefix, user, edition) / 'Users' / account / 'games/com.mojang'

    def world(self, prefix, name, value=b'world', **scope):
        folder = self.game(prefix, **scope) / 'minecraftWorlds' / name
        (folder / 'db').mkdir(parents=True)
        (folder / 'level.dat').write_bytes(value)
        (folder / 'levelname.txt').write_text(name)
        (folder / 'db/data.ldb').write_bytes(value)
        return folder

    def prepare(self, prefix=None):
        return shared.prepare(prefix or self.fex, emit=lambda text: None)

    def test_runtime_user_aliases_share_live_worlds_and_addons_with_verified_originals(self):
        self.world(self.fex, 'fex')
        self.world(self.rosetta, 'rosetta', user='steamuser')
        pack = self.game(self.rosetta, user='steamuser', account='Shared') / 'resource_packs/pack'
        pack.mkdir(parents=True)
        (pack / 'manifest.json').write_text('{"header":{"uuid":"one","name":"Pack"}}')
        originals = {p: migration.signature(p) for p in [self.edition(self.fex), self.edition(self.rosetta, 'steamuser')]}
        self.prepare()
        for original, digest in originals.items():
            self.assertTrue(original.is_symlink())
            snapshots = list((self.root / shared.BACKUPS).glob('*/snapshots/' + original.relative_to(self.root).as_posix()))
            self.assertEqual([migration.signature(p) for p in snapshots], [digest])
        self.assertEqual(self.edition(self.fex).resolve(), self.edition(self.rosetta, 'steamuser').resolve())
        self.assertEqual({w['name'] for w in content.worlds(self.fex)}, {'fex', 'rosetta'})
        self.assertEqual(len(content.installed_packs(self.fex)), 1)
        (self.game(self.fex) / 'minecraftWorlds/fex/db/new.ldb').write_bytes(b'new save')
        self.assertEqual((self.game(self.rosetta, user='steamuser') / 'minecraftWorlds/fex/db/new.ldb').read_bytes(), b'new save')
        self.assertEqual(len(content.worlds(self.rosetta)), 2)
        self.prepare(self.rosetta)
        self.assertEqual(len(list((self.root / shared.BACKUPS).iterdir())), 1)
        self.assertEqual(len(content.worlds(self.fex)), 2)

    def test_world_conflicts_are_complete_copies_and_identical_worlds_deduplicate(self):
        first = self.world(self.fex, 'same', b'fex')
        (first / 'db/fex-only.ldb').write_bytes(b'fex')
        second = self.world(self.rosetta, 'same', b'rosetta')
        (second / 'db/rosetta-only.ldb').write_bytes(b'rosetta')
        self.world(self.fex, 'identical')
        self.world(self.rosetta, 'identical')
        self.prepare()
        worlds = [Path(w['path']) for w in content.worlds(self.fex)]
        self.assertEqual(len(worlds), 3)
        recovered = next(p for p in worlds if '.recovered-' in p.name)
        self.assertEqual((recovered / 'level.dat').read_bytes(), b'rosetta')
        self.assertFalse((recovered / 'db/fex-only.ldb').exists())
        self.assertFalse((first / 'db/rosetta-only.ldb').exists())

    def test_accounts_editions_and_profiles_are_isolated(self):
        self.world(self.fex, 'release', account='111')
        self.world(self.rosetta, 'another-account', account='222')
        self.world(self.rosetta, 'preview', account='111', edition='Minecraft Bedrock Preview')
        other = profiles.create_profile('Creative')
        other_prefix = Path(other['prefixes']['metalsharp-fex'])
        self.world(other_prefix, 'other')
        self.prepare()
        self.assertFalse((self.game(self.fex, account='111') / 'minecraftWorlds/another-account').exists())
        self.assertFalse((self.game(self.fex, account='111') / 'minecraftWorlds/preview').exists())
        self.assertEqual({w['name'] for w in content.worlds(self.fex)}, {'release', 'another-account', 'preview'})
        self.assertEqual({w['name'] for w in content.worlds(other_prefix)}, {'other'})

    def test_new_runtime_user_and_late_recreated_legacy_folder_are_reconciled(self):
        self.world(self.fex, 'first')
        self.prepare()
        (self.rosetta / 'drive_c/users/newrunner').mkdir(parents=True)
        with patch.object(shared, 'clone', side_effect=AssertionError('Do not recopy an existing library')):
            self.prepare(self.rosetta)
        self.assertTrue(self.edition(self.rosetta, 'newrunner').is_symlink())
        self.assertEqual(len(content.worlds(self.rosetta)), 1)
        self.edition(self.rosetta, 'newrunner').unlink()
        self.world(self.rosetta, 'late', user='newrunner')
        self.prepare()
        self.assertEqual({w['name'] for w in content.worlds(self.rosetta)}, {'first', 'late'})

    def test_legacy_uwp_data_shares_release_not_preview(self):
        self.world(self.fex, 'normal')
        old = self.rosetta / 'drive_c/users/steamuser/AppData/Local/Packages/Microsoft.MinecraftUWP_test/LocalState/games/com.mojang'
        (old / 'minecraftWorlds/legacy/db').mkdir(parents=True)
        (old / 'minecraftWorlds/legacy/level.dat').write_bytes(b'uwp')
        self.prepare()
        self.assertTrue(old.is_symlink())
        self.assertEqual({w['name'] for w in content.worlds(self.fex)}, {'normal', 'legacy'})
        self.assertFalse(list((self.root / shared.LIBRARY / 'Minecraft Bedrock Preview').rglob('level.dat')))

    def test_copy_failure_and_source_changes_leave_all_originals_unredirected(self):
        folder = self.world(self.fex, 'save')
        digest = migration.signature(self.edition(self.fex))
        with patch.object(shared, 'clone', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                self.prepare()
        self.assertEqual(migration.signature(self.edition(self.fex)), digest)
        self.assertFalse(self.edition(self.fex).is_symlink())
        clone = shared.clone
        def mutate(source, destination):
            clone(source, destination)
            (folder / 'db/new.ldb').write_bytes(b'newly saved')
        with patch.object(shared, 'clone', side_effect=mutate):
            with self.assertRaisesRegex(RuntimeError, 'changed during backup'):
                self.prepare()
        self.assertTrue((folder / 'db/new.ldb').is_file())
        self.assertFalse((self.root / shared.JOURNAL).exists())

    def test_interruption_after_original_move_resumes_without_losing_any_world(self):
        self.world(self.fex, 'fex')
        self.world(self.rosetta, 'rosetta')
        symlink = Path.symlink_to
        def interrupt(path, *args, **kwargs):
            if path == self.edition(self.rosetta):
                raise OSError('interrupted')
            return symlink(path, *args, **kwargs)
        with patch.object(Path, 'symlink_to', interrupt):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                self.prepare()
        self.assertTrue((self.root / shared.JOURNAL).is_file())
        self.prepare()
        self.assertFalse((self.root / shared.JOURNAL).exists())
        self.assertEqual({w['name'] for w in content.worlds(self.rosetta)}, {'fex', 'rosetta'})

    def test_failed_library_swap_restores_previous_and_can_resume(self):
        self.world(self.fex, 'first')
        self.prepare()
        self.world(self.rosetta, 'later')
        before = migration.signature(self.root / shared.LIBRARY)
        rename = Path.rename
        def interrupt(path, target):
            if path.name == 'staged':
                raise OSError('cannot publish')
            return rename(path, target)
        with patch.object(Path, 'rename', interrupt):
            with self.assertRaisesRegex(OSError, 'cannot publish'):
                self.prepare()
        self.assertEqual(migration.signature(self.root / shared.LIBRARY), before)
        self.assertFalse(self.edition(self.rosetta).is_symlink())
        self.prepare()
        self.assertEqual({w['name'] for w in content.worlds(self.fex)}, {'first', 'later'})

    def test_unregistered_prefix_and_malicious_links_cannot_join_or_escape_library(self):
        isolated = self.data.parent / 'isolated'
        self.world(isolated, 'test')
        self.assertFalse(self.prepare(isolated))
        self.assertFalse(self.edition(isolated).is_symlink())
        self.world(self.fex, 'real')
        self.prepare()
        self.edition(self.fex).unlink()
        self.edition(self.fex).symlink_to(isolated)
        with self.assertRaises(RuntimeError):
            self.prepare()
        self.assertEqual({w['name'] for w in content.worlds(isolated)}, {'test'})

    def test_journal_path_traversal_is_rejected_before_any_moves(self):
        self.world(self.fex, 'save')
        with patch.object(shared, 'resume'):
            self.prepare()
        journal = self.root / shared.JOURNAL
        plan = json.loads(journal.read_text())
        plan['sources'][0]['path'] = '../outside'
        journal.write_text(json.dumps(plan))
        with self.assertRaisesRegex(RuntimeError, 'Invalid Minecraft recovery source'):
            self.prepare()
        self.assertFalse(self.edition(self.fex).is_symlink())

    def test_different_packs_with_same_folder_survive_but_duplicate_uuid_stays_backed_up(self):
        first_id = '11111111-1111-4111-8111-111111111111'
        second_id = '22222222-2222-4222-8222-222222222222'
        for prefix, name, identity, version in [(self.fex, 'same', first_id, 2),
                                                (self.rosetta, 'same', second_id, 1),
                                                (self.rosetta, 'old-version', first_id, 1)]:
            pack = self.game(prefix, account='Shared') / 'resource_packs' / name
            pack.mkdir(parents=True)
            (pack / 'manifest.json').write_text(json.dumps({'header': {
                'uuid': identity, 'version': [version, 0, 0], 'name': name}}))
        self.prepare()
        packs = content.installed_packs(self.fex)
        self.assertEqual({p['uuid'] for p in packs}, {first_id, second_id})
        self.assertEqual(len(packs), 2)
        self.assertEqual(next(p['version'] for p in packs if p['uuid'] == first_id), '2.0.0')
        reports = list((self.root / shared.BACKUPS).glob('*/pack-conflicts.json'))
        self.assertEqual(len(json.loads(reports[0].read_text())), 1)
        self.assertTrue(list((self.root / shared.BACKUPS).glob('*/snapshots/**/old-version/manifest.json')))

    def test_copy_corruption_is_detected_before_redirecting_originals(self):
        self.world(self.fex, 'save')
        clone = shared.clone
        def corrupt(source, destination):
            clone(source, destination)
            (destination / 'unexpected.txt').write_text('corrupt copy')
        with patch.object(shared, 'clone', side_effect=corrupt):
            with self.assertRaises(RuntimeError):
                self.prepare()
        self.assertFalse(self.edition(self.fex).is_symlink())
        self.assertFalse((self.root / shared.JOURNAL).exists())

    def test_power_interruption_between_library_renames_resumes(self):
        self.world(self.fex, 'first')
        self.prepare()
        self.world(self.rosetta, 'later')
        with patch.object(shared, 'resume'):
            self.prepare()
        journal = json.loads((self.root / shared.JOURNAL).read_text())
        (self.root / shared.LIBRARY).rename(self.root / shared.BACKUPS / journal['session'] / 'previous-library')
        self.prepare()
        self.assertEqual({w['name'] for w in content.worlds(self.fex)}, {'first', 'later'})

    def test_running_game_gate_prevents_any_data_moves(self):
        self.world(self.fex, 'save')
        with patch.object(shared, 'game_closed', side_effect=RuntimeError('Close Minecraft')):
            with self.assertRaisesRegex(RuntimeError, 'Close Minecraft'):
                self.prepare()
        self.assertFalse(self.edition(self.fex).is_symlink())
        self.assertFalse((self.root / shared.BACKUPS).exists())

    def test_shared_import_options_and_archive_restore_work(self):
        self.world(self.fex, 'save')
        (self.rosetta / 'drive_c/users/crossover').mkdir(parents=True)
        self.prepare()
        options = content.shared_content(self.fex) / 'minecraftpe/options.txt'
        options.parent.mkdir()
        options.write_text('gfx_vsync:1')
        self.assertEqual(content.latest_options(self.rosetta).read_text(), 'gfx_vsync:1')
        source = self.data.parent / 'new.mcworld'
        with zipfile.ZipFile(source, 'w') as stream:
            stream.writestr('level.dat', b'imported')
            stream.writestr('db/data.ldb', b'imported database')
        content.import_content(self.rosetta, source)
        self.assertEqual(len(content.worlds(self.fex)), 2)
        archive = self.data.parent / 'restore.bomprofile'
        with patch.object(lifecycle, 'stop_profile'):
            lifecycle.archive_profile(self.record['id'], archive)
            restored = lifecycle.restore_profile(archive)
        restored_prefix = Path(restored['prefixes']['metalsharp-fex'])
        self.prepare(restored_prefix)
        self.assertEqual(len(content.worlds(restored_prefix)), 2)

    def test_shared_pack_remove_archiving_scrub_and_profile_move_preserve_data(self):
        self.world(self.fex, 'save')
        self.world(self.rosetta, 'another')
        pack = self.game(self.fex, account='Shared') / 'resource_packs/pack'
        pack.mkdir(parents=True)
        (pack / 'manifest.json').write_text('{"header":{"uuid":"one","name":"Pack"}}')
        self.prepare()
        roots = list(lifecycle.data_roots(self.record))
        self.assertEqual(len(roots), 3)  # account + Shared + empty Preview Shared
        archive = self.data.parent / 'test.bomprofile'
        with patch.object(lifecycle, 'stop_profile'):
            lifecycle.archive_profile(self.record['id'], archive)
        with zipfile.ZipFile(archive) as stream:
            self.assertEqual(len([p for p in stream.namelist() if p.endswith('/level.dat')]), 2)
        listed = content.installed_packs(self.rosetta)[0]
        removed = content.remove_pack(self.rosetta, listed['id'], 'release')
        self.assertTrue((Path(removed) / 'pack/manifest.json').is_file())
        self.assertFalse(content.installed_packs(self.fex))
        lifecycle.scrub_prefix(self.fex)
        self.assertTrue((self.root / shared.LIBRARY / 'Minecraft Bedrock/Users/123/games/com.mojang/minecraftWorlds/save/level.dat').is_file())
        removed_root = self.data / 'removed-profiles' / self.record['id']
        removed_root.parent.mkdir()
        self.root.rename(removed_root)
        moved_prefix = removed_root / 'prefixes/mcsoda-x64'
        self.assertEqual({w['name'] for w in content.worlds(moved_prefix)}, {'save', 'another'})
        removed_root.rename(self.root)
        self.assertEqual(len(content.worlds(self.rosetta)), 2)


if __name__ == '__main__':
    unittest.main()
