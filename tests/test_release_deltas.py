"""Delta updates are made in a format the installed app's Sparkle reads, and listed the way Sparkle expects."""
from pathlib import Path
import base64
import sys
import tempfile
import unittest
import xml.dom.minidom

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import release_deltas as deltas


class ReleaseDeltaTests(unittest.TestCase):
    def test_delta_signature_checks_the_exact_payload_and_old_public_key(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        key = Ed25519PrivateKey.generate()
        public = base64.b64encode(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'update.delta'
            path.write_bytes(b'exact delta payload')
            signature = base64.b64encode(key.sign(path.read_bytes())).decode()
            deltas.verify_signature(path, signature, public)
            path.write_bytes(b'changed delta payload')
            with self.assertRaises(SystemExit):
                deltas.verify_signature(path, signature, public)
            path.write_bytes(b'exact delta payload')
            other = Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
            with self.assertRaises(SystemExit):
                deltas.verify_signature(path, signature, base64.b64encode(other).decode())

    def test_format_follows_the_old_apps_sparkle(self):
        self.assertEqual(deltas.delta_format((2, 9, 6)), 4)
        self.assertEqual(deltas.delta_format((2, 10)), 4)
        self.assertEqual(deltas.delta_format((2, 9, 5)), 3)
        self.assertEqual(deltas.delta_format((2, 1)), 3)
        self.assertEqual(deltas.delta_format((1, 27, 1)), 2)
        with self.assertRaises(SystemExit):
            deltas.delta_format((0,))

    def test_deltas_block_names_each_old_build_and_fits_in_an_item(self):
        block = deltas.deltas_block([
            deltas.enclosure('https://example.test/App-81-from80.delta', '80', 1234, 'c2ln'),
            deltas.enclosure('https://example.test/App-81-from79.5.delta', '79.5', 5678, 'c2ln'),
        ])
        item = ('<rss xmlns:sparkle="http://www.andymatuschak.org/xml-namespaces/sparkle"><item>'
                + block + '</item></rss>')
        enclosures = xml.dom.minidom.parseString(item).getElementsByTagName('enclosure')
        self.assertEqual([e.getAttribute('sparkle:deltaFrom') for e in enclosures], ['80', '79.5'])
        self.assertEqual([e.getAttribute('length') for e in enclosures], ['1234', '5678'])
        self.assertTrue(all(e.getAttribute('sparkle:edSignature') == 'c2ln' for e in enclosures))


if __name__ == '__main__':
    unittest.main()
