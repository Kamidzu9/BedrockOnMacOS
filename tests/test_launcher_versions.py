"""Keep Windows identity distinct from the game version used by client mods."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_versions as versions
import launcher_service as service
import launcher_enhancements as enhancements
sys.path.insert(0, str(Path(__file__).resolve().parent))
from levilamina_fixture import offline_index


class VersionTests(unittest.TestCase):
    def setUp(self):
        # a LeviLamina release index on disk: nothing here asks GitHub
        index = offline_index(); index.__enter__(); self.addCleanup(index.__exit__, None, None, None)

    def test_package_versions_use_game_patch_and_revision(self):
        for raw, expected in [('1.26.6005.0', '1.26.60.5'), ('1.26.5203.0', '1.26.52.3'),
                              ('1.21.11401.0', '1.21.114.1'), ('1.21.9301.0', '1.21.93.1'),
                              ('1.21.12000.0', '1.21.120.0')]:
            with self.subTest(raw=raw):
                self.assertEqual(versions.game_version(raw), expected)

    def test_plain_legacy_and_unknown_formats_are_preserved(self):
        for raw in ('1.26.60.5', '1.21.50.0', '1.26.6005.9', '1.26.60', 'latest', '', None):
            self.assertEqual(versions.game_version(raw), raw)

    def fixture(self, root, raw='1.26.6005.0', preview=False):
        game = root / 'game'; game.mkdir()
        name = 'Microsoft.MinecraftWindowsBeta' if preview else 'Microsoft.MinecraftUWP'
        (game / 'appxmanifest.xml').write_text(f'<Package><Identity Name="{name}" Version="{raw}"/></Package>')
        (game / 'Minecraft.Windows.exe').write_bytes(b'encrypted')
        (game / '.xodus-streaming.msixvc').write_bytes(b'container')
        return game

    def test_existing_download_discovery_unlocks_levilamina_without_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve(); game = self.fixture(root)
            before = {p.name: p.read_bytes() for p in game.iterdir()}
            record = service.game_record(game)
            self.assertEqual(record['version'], '1.26.60.5')
            self.assertEqual(record['packageVersion'], '1.26.6005.0')
            with patch.object(enhancements, 'installed_packs', return_value=[]):
                state = enhancements.status(root / 'prefix', game, record['version'])
            self.assertTrue(state['items'][0]['canInstall'])
            self.assertIsNone(state['items'][0]['detail'])
            self.assertEqual(before, {p.name: p.read_bytes() for p in game.iterdir()})
            self.assertFalse((root / 'prefix').exists())

    def test_install_receipt_keeps_both_versions_and_matches_launch(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve(); game=self.fixture(root); prefix=root/'prefix'
            def payload(destination, release):
                enhancements.write_files(destination, {'PreLoader.dll':b'loader','PeEditor.exe':b'editor'})
            with patch.object(enhancements,'levi_payload',side_effect=payload):
                enhancements.install(prefix,game,'1.26.60.5','levilamina')
            receipt=json.loads((enhancements.root_for(prefix,game,'levilamina')/'receipt.json').read_text())
            self.assertEqual(receipt['gameVersion'],'1.26.60.5')
            self.assertEqual(receipt['packageVersion'],'1.26.6005.0')
            self.assertTrue(versions.receipt_matches(receipt,game,'1.26.60.5'))
            ram=root/'ram';ram.mkdir();(ram/'Minecraft.Windows.exe').write_bytes(b'decrypted')
            with patch.object(enhancements.subprocess,'run') as run:
                enhancements.prepare_launch(prefix,game,ram,'/wine',{})
            run.assert_called_once()

    def test_build74_raw_receipts_remain_valid_but_changed_build_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            game=self.fixture(Path(directory))
            self.assertTrue(versions.receipt_matches({'gameVersion':'1.26.6005.0'},game,'1.26.60.5'))
            self.assertTrue(versions.receipt_matches({'gameVersion':'1.26.60.5'},game,'1.26.60.5'))
            self.assertFalse(versions.receipt_matches({'gameVersion':'1.26.6004.0'},game,'1.26.60.5'))
            self.assertFalse(versions.receipt_matches({'gameVersion':'1.26.60.5','packageVersion':'1.26.6004.0'},game,'1.26.60.5'))
