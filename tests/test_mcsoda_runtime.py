"""Reject corrupted releases and unsafe runtime trees before installation."""
import hashlib
import importlib.util
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
spec = importlib.util.spec_from_file_location('setup_mcsoda', Path(__file__).resolve().parents[1] / 'scripts/setup-mcsoda.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class McSodaTests(unittest.TestCase):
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


if __name__ == '__main__':
    unittest.main()
