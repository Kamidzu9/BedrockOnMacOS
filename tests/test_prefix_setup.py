"""Regression checks for persisted setup and safe DLL replacement."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from prefix_setup import configure_registry, install_dll, registry_matches


class PrefixSetupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.prefix = Path(self.temporary.name)
        self.registry = self.prefix / 'system.reg'
        self.entries = {
            r'Software\Microsoft\Windows NT\CurrentVersion\OEM': {'ConsoleMode': 8},
            r'Software\Microsoft\WindowsRuntime\ActivatableClassId\Example': {
                'DllPath': r'C:\windows\system32\example.dll', 'ThreadingModel': 'Both'},
            r'Software\Microsoft\Wow64\amd64': {'': 'libarm64ecfex.dll'},
        }
        self.fixture = r'''WINE REGISTRY Version 2

[Software\\Microsoft\\Windows NT\\CurrentVersion\\OEM] 123
#time=abcd
"ConsoleMode"=dword:00000008

[Software\\Microsoft\\WindowsRuntime\\ActivatableClassId\\Example] 456
"DllPath"="C:\\windows\\system32\\example.dll"
"ThreadingModel"="Both"
"Unrelated"="preserve me"

[Software\\Microsoft\\Wow64\\amd64] 789
@="libarm64ecfex.dll"
'''
        self.registry.write_text(self.fixture)

    def test_complete_setup_never_starts_wine(self):
        with patch('prefix_setup.subprocess.run') as run:
            self.assertFalse(configure_registry('wine', self.prefix, {}, self.entries))
            run.assert_not_called()
        self.assertFalse((self.prefix / '.bedrock-setup.reg').exists())

    def test_missing_or_changed_values_require_setup(self):
        for old, new in [('00000008', '00000000'), ('example.dll', 'stock.dll'),
                         ('"ThreadingModel"="Both"', ''), ('libarm64ecfex.dll', 'other.dll')]:
            with self.subTest(value=old):
                self.registry.write_text(self.fixture.replace(old, new))
                self.assertFalse(registry_matches(self.registry, self.entries))
        self.assertFalse(registry_matches(self.prefix / 'absent.reg', self.entries))
        self.assertFalse(registry_matches(self.registry, {r'Software\Missing': {'Mode': 8}}))

    def test_stalled_import_stops_before_game_launch(self):
        self.registry.write_text('WINE REGISTRY Version 2\n')
        with patch('prefix_setup.subprocess.run', side_effect=subprocess.TimeoutExpired('wine', 60)) as run:
            with self.assertRaisesRegex(SystemExit, 'timed out before Minecraft'):
                configure_registry('wine', self.prefix, {}, self.entries)
            self.assertEqual(run.call_args.kwargs['timeout'], 60)
        exported = (self.prefix / '.bedrock-setup.reg').read_text(encoding='utf-16')
        self.assertIn('[HKEY_LOCAL_MACHINE\\Software\\Microsoft\\Wow64\\amd64]', exported)
        self.assertIn('@="libarm64ecfex.dll"', exported)
        self.assertIn('"DllPath"="C:\\\\windows\\\\system32\\\\example.dll"', exported)

    def test_changed_dll_replaced_but_identical_file_retained(self):
        source, target = self.prefix / 'source.dll', self.prefix / 'target.dll'
        source.write_bytes(b'new DLL')
        target.write_bytes(b'old DLL')  # Same size: content must be checked.
        self.assertTrue(install_dll(source, target))
        inode = target.stat().st_ino
        self.assertFalse(install_dll(source, target))
        self.assertEqual(target.stat().st_ino, inode)
        self.assertEqual(target.read_bytes(), b'new DLL')

    def test_symlink_replaced_without_editing_installed_engine(self):
        source, engine, target = [self.prefix / name for name in ('source.dll', 'engine.dll', 'target.dll')]
        source.write_bytes(b'new DLL')
        engine.write_bytes(b'new DLL')
        target.symlink_to(engine)
        self.assertTrue(install_dll(source, target))
        self.assertFalse(target.is_symlink())
        self.assertEqual(engine.read_bytes(), b'new DLL')
        self.assertEqual(target.read_bytes(), b'new DLL')


if __name__ == '__main__':
    unittest.main()
