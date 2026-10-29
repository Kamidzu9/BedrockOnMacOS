"""The GPTK 2 experiment must use a complete matched payload, never mixed DLLs."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_gptk2 as gptk2
import launcher_graphics as graphics


class GPTK2Tests(unittest.TestCase):
    def payload(self, root):
        dll = root / 'wine/x86_64-windows/d3d12.dll'
        dll.parent.mkdir(parents=True)
        dll.write_bytes(b'matched renderer')
        bridge = root / 'wine/x86_64-unix/d3d12.so'
        bridge.parent.mkdir(parents=True)
        bridge.symlink_to('../x86_64-windows/d3d12.dll')
        record = {'files': {str(dll.relative_to(root)): hashlib.sha256(dll.read_bytes()).hexdigest()},
                  'links': {str(bridge.relative_to(root)): str(bridge.readlink())}}
        (root / 'sources.lock.json').write_text(json.dumps({'gptk2_experiment': record}))
        return dll, bridge

    def test_isolated_plan_clears_newer_renderer_state_and_disables_foreign_core(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(gptk2, 'ROOT', Path(folder)):
            self.payload(Path(folder))
            env = {'D3DM_MTL4': '1', 'D3DM_SUPPORT_DXR': '1', 'VK_DRIVER_FILES': '/other'}
            plan = graphics.apply_environment('d3dmetal', env, gptk2_runtime=folder)
            self.assertIn('GPTK 2.0', plan['description'])
            self.assertIn('d3d12core=d', plan['overrides'])
            self.assertEqual(env['WINEDLLPATH_PREPEND'], str(Path(folder).resolve() / 'wine'))
            for key in ('D3DM_MTL4', 'D3DM_SUPPORT_DXR', 'VK_DRIVER_FILES'):
                self.assertNotIn(key, env)
            self.assertNotIn('d3dmetal-gptk2', graphics.SELECTABLE_BACKENDS)

    def test_mixed_version_and_escaping_bridge_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(gptk2, 'ROOT', Path(folder)):
            dll, bridge = self.payload(Path(folder))
            dll.write_bytes(b'wrong generation')
            with self.assertRaisesRegex(RuntimeError, 'missing or changed'):
                gptk2.plan(folder)
            dll.write_bytes(b'matched renderer')
            bridge.unlink(); bridge.symlink_to('/tmp/foreign.so')
            with self.assertRaisesRegex(RuntimeError, 'bridge link'):
                gptk2.plan(folder)

    def test_cannot_combine_gptk2_with_fex_or_metal4(self):
        for backend, options in [('fex-vkd3d', {}), ('d3dmetal', {'metal4': True})]:
            with self.assertRaisesRegex(ValueError, 'GPTK 2 diagnostics'):
                graphics.apply_environment(backend, {}, gptk2_runtime='/unused', **options)
