import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_ramdisk as ramdisk


class RamdiskTransferTests(unittest.TestCase):
    def test_releases_anonymous_storage_only_after_successful_transfer(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile(dir=folder) as original:
            root = Path(folder)
            original.write(b'licensed image'); original.flush()
            ramdisk.transfer_image(original.fileno(), root / 'Minecraft.Windows.exe', root)
            self.assertEqual((root / 'Minecraft.Windows.exe').read_bytes(), b'licensed image')
            self.assertEqual(os.fstat(original.fileno()).st_size, 0)

    def test_keeps_named_original_even_on_same_volume(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); source = root / 'encrypted.exe'
            source.write_bytes(b'original')
            with source.open('r+b') as original:
                ramdisk.transfer_image(original.fileno(), root / 'staged.exe', root)
            self.assertEqual(source.read_bytes(), b'original')

    def test_failed_copy_never_releases_inherited_storage(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile(dir=folder) as original:
            root = Path(folder); original.write(b'licensed image'); original.flush()
            with patch.object(ramdisk.shutil, 'copyfileobj', side_effect=OSError('full')):
                with self.assertRaises(OSError):
                    ramdisk.transfer_image(original.fileno(), root / 'staged.exe', root)
            self.assertEqual(os.fstat(original.fileno()).st_size, len(b'licensed image'))

    def test_does_not_reclaim_anonymous_descriptor_from_another_volume(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile(dir=folder) as original:
            root = Path(folder); original.write(b'licensed image'); original.flush()
            info = os.fstat(original.fileno())
            foreign = SimpleNamespace(st_mode=info.st_mode, st_nlink=0, st_dev=-1, st_size=info.st_size)
            with patch.object(ramdisk.os, 'fstat', return_value=foreign):
                ramdisk.transfer_image(original.fileno(), root / 'staged.exe', root)
            self.assertEqual(os.fstat(original.fileno()).st_size, info.st_size)
            self.assertEqual((root / 'staged.exe').read_bytes(), b'licensed image')

