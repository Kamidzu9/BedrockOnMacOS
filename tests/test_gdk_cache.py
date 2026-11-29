"""The committed GDK runtime is used only while it matches WineGDK's pin and patches/gdk."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import gdk_cache


class GDKCacheTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / 'patches/gdk').mkdir(parents=True)
        (self.root / 'patches/gdk/0001-a.patch').write_text('a\n')
        patches = {'0001-a.patch': hashlib.sha256(b'a\n').hexdigest()}
        (self.root / 'sources.lock.json').write_text(json.dumps({'WineGDK': {'commit': 'abc'}, 'local_gdk_patches': patches}))
        self.cache = self.root / 'cache'
        self.cache.mkdir()
        (self.cache / 'xgameruntime.dll').write_bytes(b'MZ dll')
        self.record = {'wineGDK': 'abc', 'localPatches': patches, 'sha256': hashlib.sha256(b'MZ dll').hexdigest()}
        self.write()

    def write(self):
        (self.cache / 'gdk-build.json').write_text(json.dumps(self.record))

    def test_a_matching_cache_passes(self):
        self.assertEqual(gdk_cache.problems(self.cache, self.root), [])

    def test_a_changed_patch_makes_it_stale(self):
        (self.root / 'patches/gdk/0001-a.patch').write_text('changed\n')
        self.assertTrue(gdk_cache.problems(self.cache, self.root))

    def test_a_new_patch_makes_it_stale(self):
        (self.root / 'patches/gdk/0002-b.patch').write_text('b\n')
        self.assertTrue(gdk_cache.problems(self.cache, self.root))

    def test_another_winegdk_or_dll_is_refused(self):
        self.record['wineGDK'] = 'def'; self.write()
        self.assertIn('WineGDK', ' '.join(gdk_cache.problems(self.cache, self.root)))
        self.record['wineGDK'] = 'abc'; self.write()
        (self.cache / 'xgameruntime.dll').write_bytes(b'MZ other')
        self.assertIn('does not match its record', ' '.join(gdk_cache.problems(self.cache, self.root)))

    def test_the_committed_cache_matches_this_checkout(self):
        self.assertEqual(gdk_cache.problems(gdk_cache.CACHE), [])


if __name__ == '__main__':
    unittest.main()
