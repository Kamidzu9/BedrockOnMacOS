"""The engine's static OpenSSL comes only from the pinned, checksum-verified release."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('build_static_openssl', ROOT / 'scripts/build-static-openssl.py')
openssl = importlib.util.module_from_spec(spec); spec.loader.exec_module(openssl)


class StaticOpenSSLTests(unittest.TestCase):
    def test_the_pin_is_a_release_tarball_with_a_checksum(self):
        lock = openssl.pin()
        self.assertTrue(lock['url'].endswith('/openssl-' + lock['version'] + '.tar.gz'))
        self.assertRegex(lock['sha256'], '^[0-9a-f]{64}$')

    def test_an_archive_with_another_checksum_is_refused_before_building(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(openssl, 'OUTPUT', Path(folder) / 'out'), \
             patch.object(openssl.subprocess, 'run') as run:
            archive = Path(folder) / 'openssl.tar.gz'
            archive.write_bytes(b'not openssl')
            with self.assertRaisesRegex(SystemExit, 'does not match'):
                openssl.build(archive)
            run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
