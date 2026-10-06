"""Reject modified runtime bytes and archive links before any installation."""
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import threading_runtime as runtime

class RuntimeIntegrityTests(unittest.TestCase):
    def test_exact_member_only_and_corrupt_archive_does_not_replace_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); archive = root / 'runtime.tar.gz'; output = root / 'delegate'
            data = b'MZsynthetic-runtime'
            with tarfile.open(archive, 'w:gz') as tar:
                entry = tarfile.TarInfo('engine/delegate'); entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
                entry = tarfile.TarInfo('../../outside'); entry.size = 3
                tar.addfile(entry, io.BytesIO(b'bad'))
            pinned = {'bytes': archive.stat().st_size, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                      'threading_member': 'engine/delegate', 'threading_sha256': hashlib.sha256(data).hexdigest()}
            with patch.object(runtime, 'spec', return_value=pinned):
                self.assertEqual(runtime.prepare_delegate(archive, output).read_bytes(), data)
                self.assertEqual(runtime.verify_delegate(output), output)
                content = bytearray(archive.read_bytes()); content[10] ^= 1; archive.write_bytes(content)
                with self.assertRaisesRegex(RuntimeError, 'checksum'):
                    runtime.prepare_delegate(archive, output)
                self.assertEqual(output.read_bytes(), data)
                output.write_bytes(b'changed')
                with self.assertRaisesRegex(RuntimeError, 'missing or changed'):
                    runtime.verify_delegate(output)

    def test_named_symlink_member_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); archive = root / 'runtime.tar.gz'; output = root / 'delegate'
            with tarfile.open(archive, 'w:gz') as tar:
                entry = tarfile.TarInfo('engine/delegate'); entry.type = tarfile.SYMTYPE; entry.linkname = '/etc/passwd'
                tar.addfile(entry)
            pinned = {'bytes': archive.stat().st_size, 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                      'threading_member': 'engine/delegate', 'threading_sha256': 'unused'}
            with patch.object(runtime, 'spec', return_value=pinned):
                with self.assertRaisesRegex(RuntimeError, 'Invalid'):
                    runtime.prepare_delegate(archive, output)
                self.assertFalse(output.exists())
