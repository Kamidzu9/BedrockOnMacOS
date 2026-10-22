import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from launcher_wait_symbols import resolve


class WaitSymbolTests(unittest.TestCase):
    def test_identity_and_function_range_required(self):
        record = {'size': 1000, 'image_timestamp': 1, 'image_checksum': 2,
                  'sha256': 'fixture', 'source': 'fixture range',
                  'ranges': [{'start': 100, 'end': 120, 'functions': ['send']}]}
        module = {'name': 'ws2_32.dll', 'size': 1000, 'image_timestamp': 1, 'image_checksum': 2}
        maps = {'ws2_32.dll': record}
        exact = {'rva': '0x6e'}
        resolve(exact, module, maps)
        self.assertEqual(exact['functions'], ['send'])
        self.assertEqual(exact['function_offset'], 10)
        for rva, identity in [('0x80', module), ('0x6e', {**module, 'image_timestamp': 3}),
                              ('0x6e', {'name': 'ws2_32.dll', 'size': 1000})]:
            candidate = {'rva': rva}
            resolve(candidate, identity, maps)
            self.assertNotIn('functions', candidate)


if __name__ == '__main__':
    unittest.main()
