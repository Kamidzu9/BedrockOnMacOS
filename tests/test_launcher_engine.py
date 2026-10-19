"""Initialize changed runners before restoring user paths and display settings."""
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_engine as engine


class EngineTests(unittest.TestCase):
    def test_transition_flushes_old_server_updates_prefix_and_reuses_same_core(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            core = root / 'runtime/lib/wine/x86_64-unix/ntdll.so'
            core.parent.mkdir(parents=True); core.write_bytes(b'gamehub')
            wine, prefix = root / 'runtime/bin/wine', root / 'prefix'
            with patch.object(engine.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
                self.assertTrue(engine.prepare(wine, prefix, {}))
                self.assertEqual([call.args[0][1:] for call in run.call_args_list],
                                 [['-k'], ['-w'], ['wineboot', '-u'], ['-k'], ['-w']])
                run.reset_mock()
                self.assertFalse(engine.prepare(wine, prefix, {}))
                run.assert_not_called()
                core.write_bytes(b'updated runner')
                self.assertTrue(engine.prepare(wine, prefix, {}))

    def test_failed_update_does_not_mark_transition_complete(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            core = root / 'runtime/lib/wine/x86_64-unix/ntdll.so'
            core.parent.mkdir(parents=True); core.write_bytes(b'gamehub')
            def run(command, **kwargs):
                if 'wineboot' in command:
                    raise RuntimeError('update failed')
                return SimpleNamespace(returncode=0)
            with patch.object(engine.subprocess, 'run', side_effect=run):
                with self.assertRaisesRegex(RuntimeError, 'update failed'):
                    engine.prepare(root / 'runtime/bin/wine', root / 'prefix', {})
            self.assertFalse((root / 'prefix/.blockintosh-engine.json').exists())

    def test_sync_change_stops_the_selected_server_without_rerunning_wineboot(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            core = root / 'runtime/lib/wine/x86_64-unix/ntdll.so'
            core.parent.mkdir(parents=True); core.write_bytes(b'core')
            wine, prefix = root / 'runtime/bin/wine', root / 'prefix'
            with patch.object(engine.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
                engine.prepare(wine, prefix, {'WINEMSYNC': '1'})
                run.reset_mock()
                self.assertTrue(engine.prepare(wine, prefix, {'WINEMSYNC': '0'}))
                self.assertEqual([call.args[0][1:] for call in run.call_args_list], [['-k'], ['-w']])
                run.reset_mock()
                self.assertFalse(engine.prepare(wine, prefix, {'WINEMSYNC': '0'}))
                run.assert_not_called()
                self.assertTrue(engine.prepare(wine, prefix, {'WINEMSYNC': '1'}))
                self.assertEqual([call.args[0][1:] for call in run.call_args_list], [['-k'], ['-w']])
                run.reset_mock()
                self.assertFalse(engine.prepare(wine, prefix, {'WINEMSYNC': '1'}))
                run.assert_not_called()
