"""Reject corrupted releases and unsafe runtime trees before installation."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
spec = importlib.util.spec_from_file_location('setup_mcsoda', Path(__file__).resolve().parents[1] / 'scripts/setup-mcsoda.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class McSodaTests(unittest.TestCase):
    def test_archive_selection_supports_unpublished_source_builds_and_release_downloads(self):
        local = {'archive': 'mcsoda-source.tar.xz'}
        self.assertEqual(runtime.archive_path(local), runtime.ROOT / 'artifacts/mcsoda-source.tar.xz')
        self.assertEqual(runtime.archive_path(local, Path('/tmp/offline.tar.xz')), Path('/tmp/offline.tar.xz'))
        self.assertEqual(runtime.archive_path({'url': 'https://example.com/release.tar.xz'}),
                         runtime.ROOT / 'artifacts/release.tar.xz')

    def test_missing_local_build_explains_setup_without_attempting_a_download(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'sources.lock.json').write_text(json.dumps({
                'runtime_downloads': {runtime.ENGINE_LOCK: {'archive': 'source-build.tar.xz'}}}))
            with patch.object(runtime, 'ROOT', root), patch.object(sys, 'argv', ['setup-mcsoda.py']), \
                    patch.object(runtime.urllib.request, 'urlopen') as download:
                with self.assertRaisesRegex(SystemExit, 'no published download'):
                    runtime.main()
                download.assert_not_called()
            self.assertFalse((root / 'artifacts').exists())

    def archive(self, folder, extra=None):
        path = folder / 'runtime.tar.xz'
        with tarfile.open(path, 'w:xz') as archive:
            root = tarfile.TarInfo('wine'); root.type = tarfile.DIRTYPE
            archive.addfile(root)
            for name, data in [('wine/bin/wine', b'wine'), ('._wine', b'finder metadata')]:
                entry = tarfile.TarInfo(name); entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))
            if extra:
                archive.addfile(extra)
        record = {'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                  'input_sha256': {'bin/wine': hashlib.sha256(b'wine').hexdigest()}}
        return path, record

    def test_verified_release_installs_without_finder_metadata_or_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); archive, record = self.archive(root)
            target = root / 'engines/community'
            runtime.install(archive, target, record)
            self.assertEqual((target / 'bin/wine').read_bytes(), b'wine')
            self.assertFalse((target.parent / '._wine').exists())
            with self.assertRaisesRegex(RuntimeError, 'already exists'):
                runtime.install(archive, target, record)

    def test_corrupt_archive_or_wrong_core_never_publishes_runtime(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); archive, record = self.archive(root)
            target = root / 'engines/community'
            with self.assertRaisesRegex(RuntimeError, 'checksum'):
                runtime.install(archive, target, {**record, 'sha256': 'wrong'})
            record['input_sha256']['bin/wine'] = 'wrong'
            with self.assertRaisesRegex(RuntimeError, 'component mismatch'):
                runtime.install(archive, target, record)
            self.assertFalse(target.exists())

    def test_external_link_and_path_traversal_never_publish_runtime(self):
        for name, link in [('wine/lib/escape', '/etc/passwd'), ('wine/../../escape', None)]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                entry = tarfile.TarInfo(name)
                if link:
                    entry.type = tarfile.SYMTYPE; entry.linkname = link
                archive, record = self.archive(root, entry)
                target = root / 'engines/community'
                with self.assertRaises((RuntimeError, tarfile.FilterError)):
                    runtime.install(archive, target, record)
                self.assertFalse(target.exists())
                self.assertFalse((root / 'engines/escape').exists())


    def test_pinned_engine_carries_the_winemac_patches_the_recipe_claims(self):
        """Build 46 pinned a recipe listing patches its binary did not contain.

        The lock file records each patch file's own hash, which proves the file
        existed, not that it reached the compiled driver. These selectors and the
        Info.plist key are what the launcher's fullscreen, menu-bar and host-icon
        behaviour depends on, so check the driver that will actually be loaded.
        """
        import subprocess
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        import launcher_paths as paths
        driver = paths.engine_root(paths.ENGINE) / 'lib/wine/x86_64-unix/winemac.so'
        if not driver.is_file():
            self.skipTest('No mcSoda engine installed: run scripts/setup-mcsoda.py')
        found = set(subprocess.run(['strings', '-a', str(driver)],
                                   capture_output=True, text=True).stdout.splitlines())
        # A stock winemac selector: if this is missing, the binary carries no
        # readable selector names and the absences below would prove nothing.
        self.assertIn('adjustFullScreenBehavior:', found,
                      'control selector missing; this check cannot judge the build')
        for marker, patch in (('isInNativeFullScreen', '0010-winemac-fullscreen-controls-and-menu-bar.patch'),
                              ('restoreDeferredWindowStyle', '0010-winemac-fullscreen-controls-and-menu-bar.patch'),
                              ('BlockintoshPreserveApplicationIcon', '0011-winemac-preserve-native-game-host-icon.patch')):
            with self.subTest(patch=patch):
                self.assertTrue(marker in found,
                                f'{paths.ENGINE_VERSION} was built without {patch}')


if __name__ == '__main__':
    unittest.main()
