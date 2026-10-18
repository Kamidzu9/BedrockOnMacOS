"""A cached icon must match its source and every compiled asset before reuse."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_icons import compile_icon, source_hash


class CompiledIconTests(unittest.TestCase):
    def test_reuse_validates_source_and_all_assets_before_publishing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'test.icon'; source.mkdir()
            (source / 'icon.json').write_text('{}')
            cache = root / 'cache/test'; cache.mkdir(parents=True)
            for name in ('test.icns', 'Assets.car', 'app-icon-info.plist'):
                (cache / name).write_bytes(name.encode())
            (cache / 'manifest.json').write_text(json.dumps({
                'sourceSHA256': source_hash(source),
                'sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in cache.iterdir()}}))
            output = root / 'output'
            env = {'BOM_COMPILED_ICON_CACHE': str(cache.parent)}
            compile_icon(source, output, 'test', output / 'info.plist', env=env)
            self.assertEqual((output / 'test.icns').read_bytes(), b'test.icns')
            (cache / 'Assets.car').write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError, 'missing or changed'):
                compile_icon(source, root / 'unpublished', 'test', root / 'unpublished/info.plist', env=env)
            self.assertFalse((root / 'unpublished').exists())
            (source / 'icon.json').write_text('{"changed":true}')
            with self.assertRaisesRegex(RuntimeError, 'current icon source'):
                compile_icon(source, output, 'test', output / 'info.plist', env=env)
