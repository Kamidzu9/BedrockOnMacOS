import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_wine_paths as paths


class WinePathTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        override = patch.object(paths, 'ALIAS_ROOT', self.root / 'aliases')
        override.start()
        self.addCleanup(override.stop)

    def test_ordinary_and_embedded_dot_paths_are_unchanged(self):
        for name in ('jaire', 'jai.re'):
            prefix = self.root / name / 'prefix'
            self.assertEqual(paths.wine_prefix(prefix), prefix)
            self.assertFalse(prefix.exists())

    def test_alias_is_stable_and_preserves_existing_player_data(self):
        for name in ('jaire.', 'jaire '):
            prefix = self.root / name / 'prefix'
            prefix.mkdir(parents=True)
            (prefix / 'world').write_text('keep')
            alias = paths.wine_prefix(prefix)
            self.assertEqual(alias, paths.wine_prefix(prefix))
            self.assertFalse(any(p.endswith(('.', ' ')) for p in alias.parts))
            self.assertEqual(alias.resolve(), prefix)
            self.assertEqual((alias / 'world').read_text(), 'keep')
            self.assertEqual(paths.ALIAS_ROOT.stat().st_mode & 0o777, 0o700)

    def test_rejects_replaced_alias_and_unsafe_directory(self):
        prefix = self.root / 'jaire.' / 'prefix'
        alias = paths.wine_prefix(prefix)
        alias.unlink()
        alias.symlink_to(self.root)
        with self.assertRaisesRegex(RuntimeError, 'unexpected data'):
            paths.wine_prefix(prefix)
        paths.ALIAS_ROOT.chmod(0o755)
        with self.assertRaisesRegex(RuntimeError, 'unsafe'):
            paths.wine_prefix(prefix)

    def test_rejects_symlink_alias_directory(self):
        other = self.root / 'other'
        other.mkdir(mode=0o700)
        paths.ALIAS_ROOT.symlink_to(other)
        with self.assertRaisesRegex(RuntimeError, 'unsafe'):
            paths.wine_prefix(self.root / 'jaire.' / 'prefix')
