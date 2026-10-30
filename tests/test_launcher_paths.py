"""A relocated checkout can use internal storage without moving its runtime."""
import os
from pathlib import Path
import runpy
import shutil
import tempfile
import unittest
from unittest.mock import patch


class StoragePathTests(unittest.TestCase):
    def test_explicit_data_location_applies_to_source_and_packaged_launches(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            for packaged in (False, True):
                with self.subTest(packaged=packaged):
                    backend = root / ('Moved App.app/Contents/Resources/backend' if packaged else 'External SSD/source')
                    scripts = backend / 'scripts'
                    scripts.mkdir(parents=True)
                    module = scripts / 'launcher_paths.py'
                    shutil.copy2(Path(__file__).resolve().parents[1] / 'scripts/launcher_paths.py', module)
                    if packaged:
                        (backend / 'bundle.json').write_text('{}')
                    data = root / 'Internal SSD/player data'
                    with patch.dict(os.environ, BOM_DATA_DIR=str(data)):
                        paths = runpy.run_path(str(module))
                    self.assertEqual(paths['ARTIFACTS'], data)
                    self.assertEqual(paths['default_prefix'](paths['ENGINE']), data / 'default/prefixes/mcsoda-x64')
                    self.assertEqual(paths['RUNTIME_ROOT'], backend / ('runtime' if packaged else 'artifacts/runtime'))
                    self.assertFalse(data.exists(), 'Resolving paths must not migrate or create player data')

    def test_source_launch_without_override_retains_existing_probe_prefix(self):
        environment = dict(os.environ)
        environment.pop('BOM_DATA_DIR', None)
        module = Path(__file__).resolve().parents[1] / 'scripts/launcher_paths.py'
        with patch.dict(os.environ, environment, clear=True):
            paths = runpy.run_path(str(module))
        self.assertEqual(paths['ARTIFACTS'], module.parents[1] / 'artifacts')
        self.assertEqual(paths['default_prefix'](paths['ENGINE']), paths['ARTIFACTS'] / 'minecraft-probe-prefix')
