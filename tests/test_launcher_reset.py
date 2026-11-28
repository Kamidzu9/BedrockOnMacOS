"""Launcher reset clears settings and credentials without touching player data."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_accounts as accounts
import launcher_graphics as graphics
import launcher_profile_lifecycle as lifecycle
import launcher_profiles as profiles
import launcher_service as service
import launcher_xbox as xbox

FORGET_LEGACY = lifecycle.forget_legacy_sign_ins


class ResetTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name) / 'data'
        for module in (profiles, accounts, service, xbox):
            scope = patch.object(module, 'DATA', self.data)
            scope.start(); self.addCleanup(scope.stop)
        scope = patch.object(lifecycle, 'stop_profile')
        self.stop = scope.start(); self.addCleanup(scope.stop)
        scope = patch.object(xbox, 'sign_out')
        self.sign_out = scope.start(); self.addCleanup(scope.stop)
        scope = patch.object(accounts, 'store_forget', return_value=True)
        self.store_forget = scope.start(); self.addCleanup(scope.stop)
        # Never touch this Mac's real ~/Library or Keychain from a test.
        self.library = Path(temporary.name) / 'Library'
        real = lifecycle.clear_sign_in_web_data
        scope = patch.object(lifecycle, 'clear_sign_in_web_data', side_effect=lambda: real(self.library))
        self.web = scope.start(); self.addCleanup(scope.stop)
        scope = patch.object(lifecycle, 'forget_legacy_sign_ins', return_value=0)
        self.legacy = scope.start(); self.addCleanup(scope.stop)

        self.profile = profiles.create_profile('Adventure')
        self.world = (Path(self.profile['prefixes']['mcsoda-x64'])
                      / 'drive_c/users/steamuser/AppData/Roaming/Minecraft Bedrock/Users'
                      / '12345/games/com.mojang/minecraftWorlds/Save')
        self.world.mkdir(parents=True)
        (self.world / 'level.dat').write_bytes(b'world metadata')
        self.backup = self.data / 'backups' / self.profile['id'] / 'Save.mcworld'
        self.backup.parent.mkdir(parents=True)
        self.backup.write_bytes(b'world backup')

        graphics.save_backend(self.profile['id'], graphics.DEFAULT)
        profiles.atomic_json(self.data / 'launcher-settings.json', {'runtimeCompatibilityRetry': True})
        self.account = '11111111-2222-3333-4444-555555555555'
        accounts.save({'version': 1, 'accounts': [{'id': self.account, 'storeScope': self.account}],
                       'selected': self.account, 'profiles': {}, 'removed': []})
        account_file = self.data / 'accounts' / self.account / 'account.json'
        account_file.parent.mkdir(parents=True)
        profiles.atomic_json(account_file, {'linked': True, 'prepared': True, 'gamertag': 'Player'})
        for name in ('game-sessions', 'world-activity', 'logs/launches'):
            (self.data / name).mkdir(parents=True)
            (self.data / name / 'entry.json').write_text('{}')
        # Wine runtime state the reset is expected to delete.
        self.registry = Path(self.profile['prefixes']['mcsoda-x64']) / 'system.reg'
        self.registry.write_text('WINE REGISTRY Version 2\n')
        self.pack = self.world.parents[1] / 'behavior_packs/Addon/manifest.json'
        self.pack.parent.mkdir(parents=True)
        self.pack.write_text('{}')

    def test_reset_keeps_player_data_and_clears_credentials(self):
        summary = lifecycle.reset_launcher()

        # Player data survives.
        assert (self.world / 'level.dat').read_bytes() == b'world metadata'
        assert self.backup.read_bytes() == b'world backup'
        assert [p['name'] for p in profiles.profiles()] == ['Default', 'Adventure']
        assert summary['profiles'] == ['Default', 'Adventure']

        # Credentials are cleared, in both the Keychain and the prefixes.
        self.sign_out.assert_called_once_with(self.account)
        assert summary['accounts'] == [self.account]
        assert set(self.store_forget.call_args_list[i][0][0] for i in range(self.store_forget.call_count)) \
            == {'default', self.profile['id'], self.account}
        assert self.stop.call_count == 2

        # Settings and runtime state are gone; player content is not.
        for name in ('launcher-settings.json', 'account-selection.json', 'accounts',
                     'game-sessions', 'world-activity', 'logs'):
            assert not (self.data / name).exists(), name
        assert not self.registry.exists()
        assert self.pack.read_text() == '{}'
        assert summary['prefixes'] == 1
        assert not list(Path(self.profile['prefixes']['mcsoda-x64']).parent.glob('.reset-*'))
        assert graphics.read_settings(self.profile['id']) == {}
        assert not graphics.settings_path('default').exists()
        assert accounts.state() == {'version': 1, 'accounts': [], 'selected': None,
                                    'profiles': {}, 'removed': []}

    def test_interrupted_prefix_reset_retains_worlds_in_reported_staging_folder(self):
        prefix = Path(self.profile['prefixes']['mcsoda-x64'])
        with patch.object(lifecycle.shutil, 'rmtree', side_effect=OSError('injected disk failure')):
            with self.assertRaisesRegex(RuntimeError, 'kept in') as failure:
                lifecycle.scrub_prefix(prefix)
        held = list(prefix.parent.glob('.reset-*'))
        self.assertEqual(len(held), 1)
        self.assertIn(str(held[0]), str(failure.exception))
        preserved = list(held[0].rglob('level.dat'))
        self.assertEqual(len(preserved), 1)
        self.assertEqual(preserved[0].read_bytes(), b'world metadata')
        self.assertEqual(self.backup.read_bytes(), b'world backup')

    def test_reset_signs_the_sign_in_window_out_of_microsoft(self):
        for relative in ('WebKit/blockintosh-engine/WebsiteData/Default/cookie', 'HTTPStorages/blockintosh-engine.binarycookies',
                         'Caches/blockintosh-engine/cache', 'HTTPStorages/xodus-cli.binarycookies', 'WebKit/xodus-cli/x'):
            (self.library / relative).parent.mkdir(parents=True, exist_ok=True)
            (self.library / relative).write_text('session')
        # Other apps' and browsers' web data is left alone.
        safari = self.library / 'WebKit/com.apple.Safari/x'
        safari.parent.mkdir(parents=True); safari.write_text('keep')
        elsewhere = Path(tempfile.mkdtemp()); self.addCleanup(lambda: __import__('shutil').rmtree(elsewhere))
        (elsewhere / 'keep').write_text('keep')
        (self.library / 'Caches/xodus-cli').symlink_to(elsewhere)

        summary = lifecycle.reset_launcher()

        self.assertEqual(summary['signInWebData'], 6)
        self.assertEqual(summary['signInWebDataKept'], 0)
        for name in ('blockintosh-engine', 'xodus-cli'):
            self.assertEqual(list(self.library.rglob(name + '*')), [], name)
        self.assertEqual(safari.read_text(), 'keep')
        self.assertEqual((elsewhere / 'keep').read_text(), 'keep')  # A link is removed, not followed.

    def test_reset_deletes_pre_070_keychain_sign_ins(self):
        self.legacy.return_value = 1
        summary = lifecycle.reset_launcher()
        self.legacy.assert_called_once_with([self.account], sorted({'default', self.profile['id'], self.account}))
        self.assertEqual(summary['legacySignInsKept'], 1)

    def test_legacy_sign_ins_go_through_the_old_keychain_helper(self):
        with tempfile.TemporaryDirectory() as folder:
            helper = Path(folder) / 'BedrockCredentials'
            log = Path(folder) / 'requests'
            helper.write_text('#!/bin/sh\ncat >> "%s"; echo >> "%s"; echo "{}"\n' % (log, log))
            helper.chmod(0o755)
            with patch.dict('os.environ', {'BOM_CREDENTIAL_HELPER': str(helper)}), \
                 patch('launcher_auth.enabled', return_value=True), \
                 patch.object(xbox, 'credential_account', side_effect=lambda i: i + '@0123456789abcdef'):
                failed = FORGET_LEGACY([self.account], ['default'])
            self.assertEqual(failed, 0)
            sent = [json.loads(line) for line in log.read_text().splitlines() if line]
            self.assertEqual(sent, [{'action': 'delete', 'account': self.account + '@0123456789abcdef'},
                                    {'action': 'store-delete', 'account': 'default'}])
            with patch('launcher_auth.enabled', return_value=False):
                self.assertEqual(FORGET_LEGACY([self.account], ['default']), 0)

    def test_reset_refuses_symlinked_launcher_state(self):
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / 'launcher-settings.json').unlink()
        (self.data / 'launcher-settings.json').symlink_to(Path(tempfile.mkdtemp()) / 'elsewhere.json')
        with self.assertRaises(RuntimeError):
            lifecycle.reset_launcher()


if __name__ == '__main__':
    unittest.main()
