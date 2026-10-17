"""Release payload boundaries: no developer paths or player data in an app."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('package_backend', ROOT / 'scripts/package-native-backend.py')
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


class PackagingTests(unittest.TestCase):
    def test_bundle_links_must_remain_internal_and_resolve(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / 'payload'; folder.mkdir()
            (folder / 'file').write_text('runtime')
            link = folder / 'alias'; link.symlink_to('file')
            packaging.validate_links(folder)
            link.unlink(); link.symlink_to('../outside')
            with self.assertRaises(RuntimeError): packaging.validate_links(folder)

    def test_packaged_paths_are_local_and_player_data_is_writable_outside_app(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            backend = root / 'Moved App.app/Contents/Resources/backend'
            (backend / 'scripts').mkdir(parents=True)
            (backend / 'bundle.json').write_text('{}')
            shutil.copy2(ROOT / 'scripts/launcher_paths.py', backend / 'scripts/launcher_paths.py')
            code = 'import json,launcher_paths as p; print(json.dumps([str(p.RUNTIME_ROOT),str(p.default_prefix("gamehub-x64")),str(p.ARTIFACTS),str(p.engine_root("gamehub-x64"))]))'
            environment = dict(os.environ, BOM_DATA_DIR=str(root / 'player-data'), PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([sys.executable, '-B', '-c', code], cwd=backend / 'scripts',
                                    env=environment, check=True, capture_output=True, text=True)
            paths = json.loads(result.stdout)
            self.assertEqual(paths, [str(backend.resolve() / 'runtime'),
                                    str(root.resolve() / 'player-data/default/prefixes/gamehub-x64'),
                                    str(root.resolve() / 'player-data'), str(backend.resolve() / 'runtime/wine')])
            (backend / 'bundle.json').unlink()
            damaged = subprocess.run([sys.executable, '-B', '-c', code], cwd=backend / 'scripts',
                                     env=environment, capture_output=True, text=True)
            self.assertNotEqual(damaged.returncode, 0)
            self.assertIn('Reinstall Blockintosh', damaged.stderr)

    def test_runtime_inputs_reject_changed_or_missing_components(self):
        import hashlib
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wine = root / 'engines/mcsoda-11.0-4/bin/wine'
            graphics = root / 'downloads/gptk-4.0-3/external/libd3dshared.dylib'
            wine.parent.mkdir(parents=True); graphics.parent.mkdir(parents=True)
            wine.write_bytes(b'wine'); graphics.write_bytes(b'graphics')
            lock = {'mcsoda_11_0_4': {'input_sha256': {'bin/wine': hashlib.sha256(b'wine').hexdigest()}},
                    'gptk_4_beta_3': {'sha256': {'external/libd3dshared.dylib': hashlib.sha256(b'graphics').hexdigest()}}}
            packaging.verify_runtime_inputs(root, lock)
            graphics.write_bytes(b'wrong renderer')
            with self.assertRaisesRegex(RuntimeError, 'Pinned runtime input'):
                packaging.verify_runtime_inputs(root, lock)
            graphics.write_bytes(b'graphics'); wine.unlink()
            with self.assertRaisesRegex(RuntimeError, 'Pinned runtime input'):
                packaging.verify_runtime_inputs(root, lock)

    def test_release_channel_is_explicit_and_news_matches_beta(self):
        release = json.loads((ROOT / 'release.json').read_text())
        news = json.loads((ROOT / 'news/launcher.json').read_text())
        self.assertIn(release['channel'], ('release', 'beta', 'development'))
        self.assertIn(release['version'] + '-' + release['channel'], news['summary'])


if __name__ == '__main__':
    unittest.main()
