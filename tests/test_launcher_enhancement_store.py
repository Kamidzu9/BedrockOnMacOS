"""One enhancements folder per profile, shared by its FEX and Rosetta runtimes."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_enhancements as enhancements
import launcher_profiles as profiles


class EnhancementStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        scope = patch.object(profiles, 'DATA', self.root); scope.start(); self.addCleanup(scope.stop)
        self.profile = profiles.create_profile('Both runtimes')
        self.fex = Path(self.profile['prefixes']['metalsharp-fex'])
        self.rosetta = Path(self.profile['prefixes']['mcsoda-x64'])
        self.game = self.root / 'games/1.26.60.5'

    def legacy_install(self, prefix, marker):
        folder = enhancements.local(prefix, enhancements.LEGACY) / enhancements.base(self.root / 'unshared', self.game).name / 'levilamina'
        folder.mkdir(parents=True)
        (folder / 'receipt.json').write_text(marker)
        return folder

    def test_an_install_from_one_runtime_serves_the_other(self):
        installed = enhancements.root_for(self.fex, self.game, 'levilamina')
        installed.mkdir(parents=True)
        (installed / 'receipt.json').write_text('{}')
        self.assertEqual(enhancements.root_for(self.rosetta, self.game, 'levilamina'), installed)
        self.assertEqual(installed.parent.parent, self.fex.parent.parent / 'enhancements')
        self.assertFalse((self.fex / enhancements.LEGACY).exists())

    def test_a_runtimes_earlier_installs_move_into_the_shared_folder(self):
        self.legacy_install(self.rosetta, 'rosetta')
        shared = enhancements.root_for(self.fex, self.game, 'levilamina')
        self.assertEqual((shared / 'receipt.json').read_text(), 'rosetta')
        self.assertFalse((self.rosetta / enhancements.LEGACY).exists())

    def test_a_second_copy_of_the_same_install_is_set_aside_not_deleted(self):
        self.legacy_install(self.rosetta, 'rosetta')
        enhancements.store(self.rosetta)
        self.legacy_install(self.fex, 'fex')
        shared = enhancements.root_for(self.fex, self.game, 'levilamina')
        self.assertEqual((shared / 'receipt.json').read_text(), 'rosetta')
        aside = list(self.fex.glob(enhancements.LEGACY + '.set-aside-*'))
        self.assertEqual(len(aside), 1)
        self.assertEqual([p.read_text() for p in aside[0].rglob('receipt.json')], ['fex'])

    def test_prefixes_outside_a_profile_keep_their_own_folder(self):
        other = self.root / 'elsewhere/prefix'
        self.assertEqual(enhancements.store(other), other.absolute() / enhancements.LEGACY)


if __name__ == '__main__':
    unittest.main()
