"""DLL injection: validation, per-build settings and the launch plan, without Wine."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_dll_injection as injection


def pe(machine=0x8664, dll=True):
    data = bytearray(0x200)
    data[:2] = b'MZ'
    struct.pack_into('<I', data, 0x3c, 0x80)
    data[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<H', data, 0x84, machine)
    struct.pack_into('<H', data, 0x96, 0x2022 if dll else 0x0022)
    return bytes(data)


class DLLInjectionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.prefix, self.game, self.downloads = root / 'prefix', root / 'game', root / 'downloads'
        for folder in (self.prefix, self.game, self.downloads):
            folder.mkdir()

    def tearDown(self):
        self.temporary.cleanup()

    def dll(self, name, data=None):
        path = self.downloads / name
        path.write_bytes(data or pe())
        return path

    def test_only_x64_dlls_are_accepted(self):
        injection.check_dll(pe())
        for data, reason in ((pe(0x014c), '32-bit'), (pe(0xaa64), 'ARM'), (pe(dll=False), 'not a DLL'),
                             (b'not a pe' * 10, 'not a Windows DLL')):
            with self.assertRaisesRegex(RuntimeError, reason):
                injection.check_dll(data)

    def test_first_dll_turns_injection_on_and_plan_keeps_order(self):
        self.assertIsNone(injection.plan(self.prefix, self.game))
        injection.add(self.prefix, self.game, self.dll('b.dll'))
        injection.add(self.prefix, self.game, self.dll('a.dll'))
        dlls, delay = injection.plan(self.prefix, self.game)
        self.assertEqual([d.name for d in dlls], ['b.dll', 'a.dll'])
        self.assertEqual(delay, injection.DEFAULT_DELAY)

    def test_copy_survives_the_original_being_deleted(self):
        source = self.dll('mod.dll')
        injection.add(self.prefix, self.game, source)
        source.unlink()
        dlls, _ = injection.plan(self.prefix, self.game)
        self.assertTrue(dlls[0].is_file())

    def test_disabled_dll_and_disabled_feature_are_skipped(self):
        injection.add(self.prefix, self.game, self.dll('a.dll'))
        injection.add(self.prefix, self.game, self.dll('b.dll'))
        injection.configure(self.prefix, self.game, dll='a.dll', dll_enabled=False, delay=0)
        dlls, delay = injection.plan(self.prefix, self.game)
        self.assertEqual(([d.name for d in dlls], delay), (['b.dll'], 0))
        injection.configure(self.prefix, self.game, enabled=False)
        self.assertIsNone(injection.plan(self.prefix, self.game))

    def test_builds_are_separate(self):
        other = self.game.parent / 'other'
        other.mkdir()
        injection.add(self.prefix, self.game, self.dll('a.dll'))
        self.assertEqual(injection.status(self.prefix, other)['dlls'], [])

    def test_remove_and_unknown_names(self):
        injection.add(self.prefix, self.game, self.dll('a.dll'))
        injection.remove(self.prefix, self.game, 'a.dll')
        self.assertEqual(injection.status(self.prefix, self.game)['dlls'], [])
        with self.assertRaises(RuntimeError):
            injection.remove(self.prefix, self.game, '../a.dll')

    def test_name_cannot_escape_the_store(self):
        injection.add(self.prefix, self.game, self.dll('we ird$name.dll'))
        self.assertEqual(injection.status(self.prefix, self.game)['dlls'][0]['file'], 'we ird_name.dll')

    def test_start_runs_helper_without_game_host_routing(self):
        injection.add(self.prefix, self.game, self.dll('a.dll'))
        env = {'WINEPREFIX': str(self.prefix), 'BOM_GAME_HOST_EXEC': '/host', 'DYLD_INSERT_LIBRARIES': '/x.dylib'}
        with patch.object(injection, 'HELPER', self.downloads / 'a.dll'), \
                patch.object(injection.subprocess, 'Popen') as popen:
            popen.return_value.stdout = []
            injection.start(self.prefix, self.game, Path('/wine'), env, emit=lambda _: None)
        command, kwargs = popen.call_args.args[0], popen.call_args.kwargs
        self.assertEqual(command[:5], ['/wine', str(self.downloads / 'a.dll'), 'inject',
                                       str(injection.GAME_TIMEOUT), str(injection.DEFAULT_DELAY * 1000)])
        self.assertTrue(command[5].startswith('Z:\\') and command[5].endswith('\\a.dll'))
        self.assertNotIn('BOM_GAME_HOST_EXEC', kwargs['env'])
        self.assertNotIn('DYLD_INSERT_LIBRARIES', kwargs['env'])

    def test_nothing_starts_when_off(self):
        with patch.object(injection.subprocess, 'Popen') as popen:
            self.assertIsNone(injection.start(self.prefix, self.game, Path('/wine'), {}, emit=lambda _: None))
        popen.assert_not_called()


if __name__ == '__main__':
    unittest.main()
