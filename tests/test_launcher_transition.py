"""Transition snapshots: a different Blockintosh build opening the data folder can always be undone."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import launcher_transition as transition


class TransitionTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.data, True)
        for name, value in {'DATA': self.data, 'BACKUPS': self.data / 'transition-backups',
                            'IDENTITY': self.data / 'launcher-identity.json', 'USER_STORAGE': True}.items():
            patcher = patch.object(transition, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.identity = {'bundleIdentifier': 'dev.bedrockonmacos.launcher', 'version': '0.6.9', 'build': '83',
                         'channel': 'beta', 'signing': 'ad hoc', 'app': '/Applications/Blockintosh.app'}
        patcher = patch.object(transition, 'identity', side_effect=lambda: (dict(self.identity), json.dumps(self.identity)))
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.data / 'account-selection.json').write_text('{"selected": "a"}')
        (self.data / 'profiles/p').mkdir(parents=True)
        (self.data / 'profiles/p/profile.json').write_text('{"name": "Survival"}')
        prefix = self.data / 'default/prefixes/mcsoda-x64'
        (prefix / 'drive_c/users').mkdir(parents=True)
        (prefix / 'system.reg').write_text('WINE REGISTRY Version 2\n;; 5.0\n')
        (prefix / 'drive_c/users/world.db').write_text('worlds are not copied')
        (self.data / 'accounts/a/winegdk-preauth').mkdir(parents=True)
        (self.data / 'accounts/a/account.json').write_text('{"gamertag": "G"}')
        (self.data / 'accounts/a/winegdk-preauth/device.json').write_text('{"secret": true}')

    def test_first_run_and_changed_build_snapshot_once(self):
        first = transition.check()
        self.assertIsNotNone(first)
        self.assertIsNone(transition.check())  # same build again: nothing
        self.identity.update(version='0.7.0', build='84', signing='Developer ID Application: Example (TEAM)')
        second = transition.check()
        self.assertIsNotNone(second)
        manifest = json.loads((second / 'manifest.json').read_text())
        self.assertEqual(manifest['from']['build'], '83')
        self.assertEqual(manifest['to']['build'], '84')
        self.assertIn('default/prefixes/mcsoda-x64/system.reg', manifest['files'])
        self.assertIn('accounts/a/account.json', manifest['files'])
        for relative in manifest['files']:
            self.assertNotIn('winegdk-preauth', relative)  # credentials are never copied
            self.assertNotIn('drive_c', relative)          # nor worlds

    def test_restore_puts_files_back_and_keeps_the_current_state(self):
        transition.check()
        snapshot = transition.snapshots()[0]['name']
        self.identity.update(build='84')
        (self.data / 'default/prefixes/mcsoda-x64/system.reg').write_text('WINE REGISTRY Version 2\n;; 6.0\n')
        (self.data / 'account-selection.json').write_text('{"selected": "b"}')
        safety = transition.restore(snapshot)
        self.assertIn(';; 5.0', (self.data / 'default/prefixes/mcsoda-x64/system.reg').read_text())
        self.assertEqual(json.loads((self.data / 'account-selection.json').read_text())['selected'], 'a')
        kept = json.loads((safety / 'files/account-selection.json').read_text())
        self.assertEqual(kept['selected'], 'b')

    def test_damaged_or_foreign_snapshots_are_refused(self):
        folder = transition.snapshot('test')
        (folder / 'files/account-selection.json').write_text('tampered')
        with self.assertRaises(RuntimeError):
            transition.restore(folder.name)
        with self.assertRaises(RuntimeError):
            transition.restore('../elsewhere')

    def test_only_the_newest_snapshots_are_kept(self):
        for index in range(transition.KEEP + 3):
            transition.snapshot('n' + str(index))
        self.assertEqual(len(transition.snapshots()), transition.KEEP)


class PackagedIdentityTests(unittest.TestCase):
    def test_identity_reads_the_app_bundle_the_backend_is_in(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, True)
        backend = folder / 'Blockintosh.app/Contents/Resources/backend'
        backend.mkdir(parents=True)
        (backend / 'bundle.json').write_text(json.dumps({'version': '0.7.0', 'build': '84', 'channel': 'beta'}))
        import plistlib
        (folder / 'Blockintosh.app/Contents/Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': 'dev.example'}))
        with patch.object(transition, 'ROOT', backend), patch.object(transition, 'PACKAGED', True), \
                patch.object(transition, '_signing_authority', return_value='Developer ID Application: Example (TEAM)'), \
                patch.object(transition, 'IDENTITY', folder / 'identity.json'):
            self.assertEqual(transition._app(), folder / 'Blockintosh.app')
            value, _ = transition.identity()
        self.assertEqual((value['bundleIdentifier'], value['build'], value['signing']),
                         ('dev.example', '84', 'Developer ID Application: Example (TEAM)'))


if __name__ == '__main__':
    unittest.main()
