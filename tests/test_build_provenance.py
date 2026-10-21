import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build_provenance as provenance


class BuildProvenanceTests(unittest.TestCase):
    def test_metadata_refresh_cannot_relabel_old_or_changed_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ('native', 'scripts', 'patches'):
                (root / folder).mkdir()
            (root / 'sources.lock.json').write_text('{}')
            code = root / 'scripts/launcher_paths.py'
            code.write_text('ENGINE = "gamehub-x64"')
            app = root / 'candidate.app'
            record = app / 'Contents/Resources/build-input-sha256.json'
            with self.assertRaisesRegex(RuntimeError, 'full build'):
                provenance.require_current(app, root)
            record.parent.mkdir(parents=True)
            record.write_text(json.dumps(provenance.inputs(root)))
            provenance.require_current(app, root)
            code.write_text('ENGINE = "mcsoda-x64"')
            with self.assertRaisesRegex(RuntimeError, 'full build'):
                provenance.require_current(app, root)


if __name__ == '__main__':
    unittest.main()
