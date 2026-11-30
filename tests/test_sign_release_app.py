"""Release signing gives runtime exceptions only where they are needed and keeps the payload inventory honest."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from sign_release_app import KEYCHAIN_CLIENTS, PYTHON, WINE, entitlements_for, rewrite_inventory

BACKEND = '/Blockintosh.app/Contents/Resources/backend'


class EntitlementTests(unittest.TestCase):
    def test_sign_in_programs_keep_fixed_identities(self):
        # The account vault's Keychain items trust identifier + team; verify-native-beta checks this one.
        self.assertEqual(KEYCHAIN_CLIENTS['BlockintoshAuth'], 'dev.blockintosh.auth')
        self.assertEqual(KEYCHAIN_CLIENTS['blockintosh-engine'], 'blockintosh-engine')
        self.assertEqual(entitlements_for(BACKEND + '/artifacts/unified-auth/blockintosh-engine'), [])
        self.assertEqual(entitlements_for(BACKEND + '/artifacts/unified-auth/BlockintoshAuth'), [])

    def test_rosetta_game_hosts_get_wine_exceptions(self):
        for name in ('MinecraftGameHost.app', 'MinecraftPreviewGameHost.app', 'MinecraftUWPGameHost.app',
                     'MinecraftDungeonsGameHost.app', 'MinecraftDungeons2GameHost.app'):
            self.assertEqual(entitlements_for(BACKEND + '/artifacts/' + name), WINE)

    def test_fex_windows_10_host_gets_wine_exceptions_and_cross_architecture(self):
        # built with the app, unlike the Wine archive's FEX hosts, which keep their own signature
        for name in ('MinecraftUWPFEXGameHost.app', 'MinecraftDungeonsFEXGameHost.app', 'MinecraftDungeons2FEXGameHost.app'):
            self.assertEqual(entitlements_for(BACKEND + '/artifacts/' + name),
                             [*WINE, 'com.apple.developer.cross-architecture-support'])

    def test_every_dungeons_and_legends_host_gets_its_lanes_exceptions(self):
        import launcher_dungeons
        for (game, lane), name in launcher_dungeons.HOST_NAMES.items():
            expected = [*WINE, 'com.apple.developer.cross-architecture-support'] if lane == 'fex' else WINE
            self.assertEqual(entitlements_for(BACKEND + '/artifacts/' + name), expected, name)

    def test_python_interpreters_get_python_exceptions(self):
        framework = BACKEND + '/python/Python.framework/Versions/3.13'
        self.assertEqual(entitlements_for(framework + '/bin/python3.13'), PYTHON)
        self.assertEqual(entitlements_for(framework + '/Resources/Python.app'), PYTHON)

    def test_everything_else_gets_none(self):
        for relative in ('/Blockintosh.app', '/Blockintosh.app/Contents/MacOS/BedrockCredentials',
                         BACKEND + '/artifacts/BlockintoshFilePicker.app',
                         BACKEND + '/artifacts/MinecraftFEXGameHost.app',
                         BACKEND + '/upstream/xodus/target/release/xodus-cli',
                         BACKEND + '/python/Python.framework',
                         BACKEND + '/python/lib/libssl.3.dylib',
                         '/Blockintosh.app/Contents/Frameworks/Sparkle.framework/Versions/B/Autoupdate'):
            self.assertEqual(entitlements_for(relative), [], relative)


class InventoryTests(unittest.TestCase):
    def make_app(self, folder):
        app = Path(folder) / 'Blockintosh.app'
        backend = app / 'Contents/Resources/backend'
        backend.mkdir(parents=True)
        for name in ('signed.dylib', 'other.txt'):
            (backend / name).write_bytes(name.encode())
        inventory = {name: hashlib.sha256(name.encode()).hexdigest() for name in ('signed.dylib', 'other.txt')}
        (backend / 'payload-sha256.json').write_text(json.dumps(inventory))
        return app, backend

    def test_refreshes_re_signed_files(self):
        with tempfile.TemporaryDirectory() as folder:
            app, backend = self.make_app(folder)
            (backend / 'signed.dylib').write_bytes(b'signed now')
            self.assertEqual(rewrite_inventory(app, {(backend / 'signed.dylib').resolve()}), 1)
            inventory = json.loads((backend / 'payload-sha256.json').read_text())
            self.assertEqual(inventory['signed.dylib'], hashlib.sha256(b'signed now').hexdigest())

    def test_refuses_a_change_signing_did_not_make(self):
        with tempfile.TemporaryDirectory() as folder:
            app, backend = self.make_app(folder)
            (backend / 'other.txt').write_bytes(b'tampered')
            with self.assertRaisesRegex(RuntimeError, 'other.txt'):
                rewrite_inventory(app, set())


if __name__ == '__main__':
    unittest.main()
