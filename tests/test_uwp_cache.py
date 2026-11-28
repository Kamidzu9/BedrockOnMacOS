"""assets/compiled-uwp: what release CI packages for the Windows 10 Edition experiment."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import uwp_cache


class UWPCacheTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / 'patches/uwp').mkdir(parents=True)
        (self.root / 'patches/uwp/0001-a.patch').write_text('a\n')
        self.build = self.root / 'build'
        (self.build / 'x86_64-windows').mkdir(parents=True)
        (self.build / 'x86_64-windows/twinapi.appcore.dll').write_bytes(b'MZ dll')
        self.record()

    def record(self):
        files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.build / 'x86_64-windows').glob('*.dll')}
        (self.build / 'overlay.json').write_text(json.dumps({'blockintoshPatches': uwp_cache.patches(self.root),
                                                             'files': files}))

    def test_build_matches_its_patches_and_files(self):
        self.assertEqual(uwp_cache.build_problems(self.build, self.root), [])
        (self.root / 'patches/uwp/0002-b.patch').write_text('b\n')
        self.assertIn('built with other patches than patches/uwp', uwp_cache.build_problems(self.build, self.root))

    def test_changed_dll_is_refused(self):
        (self.build / 'x86_64-windows/twinapi.appcore.dll').write_bytes(b'MZ other')
        self.assertTrue(any('does not match' in p for p in uwp_cache.build_problems(self.build, self.root)))

    def test_archive_is_reproducible(self):
        first, second = self.root / 'a.tar.xz', self.root / 'b.tar.xz'
        uwp_cache.pack(self.build, first)
        uwp_cache.pack(self.build, second)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        out = self.root / 'out'
        out.mkdir()
        uwp_cache.unpack(first, out)
        self.assertEqual(uwp_cache.build_problems(out, self.root), [])

    def test_committed_cache_matches_this_checkout(self):
        self.assertEqual(uwp_cache.cache_problems(), [])

    def test_both_packaging_paths_ship_the_uwp_dlls(self):
        # Release CI builds with build-beta-app.py, which assembles through build-feature-debug.py.
        for script in ('build-feature-debug.py', 'package-native-backend.py'):
            text = (ROOT / 'scripts' / script).read_text()
            self.assertIn("'artifacts/uwp-build'", text, script)
            self.assertIn('microsoft-root-2011.pem', text, script)


if __name__ == '__main__':
    unittest.main()
