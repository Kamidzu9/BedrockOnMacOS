from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import launcher_dungeons as dungeons
import launcher_dungeons_store as store

# Every way an app's backend is assembled: a full package, a release (build-beta-app.py through
# build-feature-debug.py) and a test candidate on a previous app (build-native-app.py --test-base-app)
PACKAGERS = ('scripts/package-native-backend.py', 'scripts/build-feature-debug.py', 'scripts/build-native-app.py')


class DungeonsPackagingTests(unittest.TestCase):
    def test_every_packager_ships_what_dungeons_and_legends_launches_need(self):
        needed = [store.HANDOFF.name, dungeons.DUNGEONS_COMPAT.name, dungeons.LEGENDS_COMPAT.name]
        for packager in PACKAGERS:
            text = (ROOT / packager).read_text()
            for name in needed:
                self.assertTrue(name in text, packager + ' leaves out ' + name)

    def test_the_compatibility_dlls_are_built(self):
        text = (ROOT / 'scripts/build-dll-injector.py').read_text()
        for name in (dungeons.DUNGEONS_COMPAT.name, dungeons.LEGENDS_COMPAT.name):
            self.assertIn(name, text)


if __name__ == '__main__':
    unittest.main()
