"""Exercise patching inside a nested Git checkout, including skipped-patch failure."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_patches import apply_build_patch


class BuildPatchTests(unittest.TestCase):
    def test_nested_worktree_changes_only_copied_source_and_rejects_reapply(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            original = root / 'dlls/example.c'
            copied = root / 'artifacts/build/dlls/example.c'
            for path in (original, copied):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('before\n')
            patch = root / 'example.patch'
            patch.write_text('--- a/dlls/example.c\n+++ b/dlls/example.c\n'
                             '@@ -1 +1 @@\n-before\n+after\n')
            apply_build_patch(copied.parent.parent, patch)
            self.assertEqual(copied.read_text(), 'after\n')
            self.assertEqual(original.read_text(), 'before\n')
            with self.assertRaises(subprocess.CalledProcessError):
                apply_build_patch(copied.parent.parent, patch)

    def test_empty_patch_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            patch = root / 'empty.patch'
            patch.write_text('')
            with self.assertRaises(subprocess.CalledProcessError):
                apply_build_patch(root, patch)
