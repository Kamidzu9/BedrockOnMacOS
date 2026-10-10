"""MSI payload extraction without Wine, installer actions, or Microsoft fixtures."""
import io
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from launcher_gameinput import MsiPayload, decode_stream_name, extract_payload


def fixture(*, filename='GameInputRedist.dll', width=2, size=None, cycle=False):
    strings, ids = [''], {'': 0}
    def reference(value):
        if value not in ids:
            ids[value] = len(strings)
            strings.append(value)
        return ids[value]
    def table(rows, schema):
        result = bytearray()
        for column, kind in enumerate(schema):
            length = width if kind == 's' else kind
            for row in rows:
                value = reference(row[column]) if kind == 's' else row[column] ^ (1 << (length * 8 - 1))
                result.extend(value.to_bytes(length, 'little'))
        return bytes(result)
    contents = b'synthetic input DLL'
    streams = {
        'Directory': table([['ROOT', '', 'SourceDir'], ['INPUT', 'ROOT', 'abc|Microsoft GameInput'],
                            ['ARCH', 'ARCH' if cycle else 'INPUT', 'x64']], ['s'] * 3),
        'Component': table([['COMPONENT', '', 'ARCH', 256, '', 'FILE']], ['s', 's', 's', 2, 's', 's']),
        'File': table([['FILE', 'COMPONENT', filename, size if size is not None else len(contents), '', '', 512, 1]],
                      ['s', 's', 's', 4, 's', 's', 2, 4]),
    }
    strings = [value.encode('cp1252') for value in strings[1:]]
    streams['_StringPool'] = struct.pack('<HH', 1252, 0x8000 if width == 3 else 0) + b''.join(
        struct.pack('<HH', len(value), 1) for value in strings)
    streams['_StringData'] = b''.join(strings)
    # A real uncompressed CAB containing one entirely synthetic file.
    file_record = struct.pack('<LLHHHH', len(contents), 0, 0, 0, 0, 0) + b'FILE\0'
    offset = 36 + 8 + len(file_record)
    data = struct.pack('<LHH', 0, len(contents), len(contents)) + contents
    header = struct.pack('<4sLLLLLBBHHHHH', b'MSCF', 0, offset + len(data), 0, 44, 0, 3, 1, 1, 1, 0, 0, 0)
    streams['payload.cab'] = header + struct.pack('<LHH', offset, 1, 0) + file_record + data
    return streams, contents


class ArchiveTests(unittest.TestCase):
    def test_both_msi_string_reference_widths_map_to_same_canonical_path(self):
        for width in (2, 3):
            with self.subTest(width=width):
                streams, data = fixture(width=width)
                self.assertEqual(MsiPayload(streams).files(), {'FILE': (Path('x64/GameInputRedist.dll'), len(data))})

    def test_packed_stream_names_decode(self):
        alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz._'
        encoded = chr(0x4840) + ''.join(chr(0x3800 + alphabet.index(a) + (alphabet.index(b) << 6))
                                           for a, b in [('F', 'i'), ('l', 'e')])
        self.assertEqual(decode_stream_name(encoded), 'File')

    def test_directory_traversal_and_cycles_are_rejected(self):
        for arguments in ({'filename': '../GameInputRedist.dll'}, {'filename': r'..\GameInputRedist.dll'},
                          {'filename': 'C:GameInputRedist.dll'}, {'cycle': True}):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                MsiPayload(fixture(**arguments)[0]).files()

    def test_truncated_table_and_string_pool_are_rejected(self):
        streams, _ = fixture()
        streams['File'] = streams['File'][:-1]
        with self.assertRaisesRegex(ValueError, 'File table'):
            MsiPayload(streams).files()
        streams, _ = fixture()
        streams['_StringData'] = b''
        with self.assertRaisesRegex(ValueError, 'Truncated MSI'):
            MsiPayload(streams)

    @unittest.skipUnless(sys.platform == 'darwin', 'Requires macOS libarchive cabinet support')
    def test_real_cabinet_extraction_and_size_validation(self):
        for size in (None, 100):
            streams, expected = fixture(size=size)
            class Package:
                def __enter__(self): return self
                def __exit__(self, *args): pass
                def listdir(self): return [[name] for name in streams]
                def openstream(self, name): return io.BytesIO(streams[name[0]])
            with tempfile.TemporaryDirectory(prefix='licensed game é ') as temporary:
                with patch.dict(sys.modules, {'olefile': SimpleNamespace(OleFileIO=lambda _: Package())}):
                    if size is not None:
                        with self.assertRaisesRegex(RuntimeError, 'size does not match'):
                            extract_payload('fixture.msi', temporary)
                    else:
                        self.assertEqual(extract_payload('fixture.msi', temporary), [Path('x64/GameInputRedist.dll')])
                        self.assertEqual((Path(temporary) / 'x64/GameInputRedist.dll').read_bytes(), expected)


if __name__ == '__main__':
    unittest.main()
