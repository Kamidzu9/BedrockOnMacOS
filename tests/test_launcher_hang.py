"""Evidence capture must be bounded, private, correctly targeted, and opt-in."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_hang as hang


class HangTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.directory = self.root / 'logs/diagnostics/launch-fixture'
        self.directory.mkdir(parents=True)
        self.log = self.root / 'launch.log'
        self.log.write_text('BOM_RUNTIME_INITIALIZED\n')
        self.env = {'BOM_HANG_TRACE': '1', 'BOM_DIAGNOSTICS_DIR': str(self.directory),
                    'BOM_LAUNCH_LOG': str(self.log), 'BOM_GRAPHICS_BACKEND': 'd3dmetal', 'BOM_METAL3_FALLBACK': '1'}
        self.child = Mock(pid=4321)
        self.child.poll.return_value = None
        self.monitor = hang.Monitor(self.child, self.env)

    def snapshots(self, **overrides):
        gpu = {'monotonic': 100, 'foreground': True, 'visible': True,
               'appkit_age_ms': 10, 'last_present_age_ms': 7000, 'pending_count': 1}
        gpu.update(overrides)
        hang.atomic_json(self.directory / '4321.gpu.json', gpu)
        hang.atomic_json(self.directory / '4321.sync.json', {'waits': [{'elapsed_ms': 6000, 'thread_id': 17}]})

    def test_disabled_mode_has_no_directories_or_environment_changes(self):
        env = {'WINEDEBUG': '-all', 'BOM_GRAPHICS_BACKEND': 'd3dmetal-gptk3'}
        self.assertEqual(hang.prepare(env), env)
        with hang.supervise(self.child, env):
            pass
        self.child.wait.assert_not_called()

    def test_darwin_wine_clock_is_mapped_without_losing_raw_timestamps(self):
        hang.atomic_json(self.directory / '4321.sync.json', {
            'clock': 'macOS CLOCK_MONOTONIC', 'monotonic': 90100,
            'events': [{'monotonic': 90098}],
            'waits': [{'elapsed_ms': 6000, 'handles': [{'last_signal_monotonic': 90090},
                                                       {'last_signal_monotonic': 0}]}]})
        with patch.object(hang.time, 'monotonic', return_value=100), \
             patch.object(hang.time, 'clock_gettime', return_value=90100):
            sync, _, _ = self.monitor.snapshots()
        self.assertEqual(sync['monotonic'], 100)
        self.assertEqual(sync['monotonic_native'], 90100)
        self.assertEqual(sync['events'][0]['monotonic'], 98)
        self.assertEqual(sync['waits'][0]['start_monotonic'], 94)
        self.assertEqual(sync['waits'][0]['handles'][0]['last_signal_monotonic'], 90)
        self.assertEqual(sync['waits'][0]['handles'][1]['last_signal_monotonic'], 0)

    def test_gdk_publication_delay_does_not_shift_old_operations_to_current_time(self):
        path = self.directory / '4321.gdk.json'
        hang.atomic_json(path, {'qpc_seconds': 500, 'published_qpc_seconds': 510,
            'operations': [{'age_ms': 15000, 'callback_begin_qpc': 490, 'callback_end_qpc': 495}]})
        with patch.object(hang.time, 'monotonic', return_value=100), \
             patch.object(hang.time, 'time', return_value=path.stat().st_mtime + 0.25):
            _, _, gdk = self.monitor.snapshots()
        self.assertEqual(gdk['monotonic_estimate'], 89.75)
        self.assertEqual(gdk['operations'][0]['begin_monotonic_estimate'], 74.75)
        self.assertEqual(gdk['operations'][0]['callback_begin_monotonic_estimate'], 79.75)
        self.assertEqual(gdk['operations'][0]['callback_end_monotonic_estimate'], 84.75)

    def test_pinned_history_keeps_its_clock_independent_of_global_eviction(self):
        hang.atomic_json(self.directory / '4321.sync.json', {
            'clock': 'macOS CLOCK_MONOTONIC', 'monotonic': 90100,
            'object_histories': [{'wait_started_monotonic': 90000,
                'pre_wait_anchors_and_recent_events': [{'seq': 1, 'monotonic': 89900}],
                'events': [{'seq': 2, 'monotonic': 90001}]}]})
        with patch.object(hang.time, 'monotonic', return_value=100), patch.object(hang.time, 'clock_gettime', return_value=90100):
            sync, _, _ = self.monitor.snapshots()
        row = sync['object_histories'][0]
        self.assertEqual(row['wait_started_monotonic'], 0)
        self.assertEqual(row['pre_wait_anchors_and_recent_events'][0]['monotonic'], -100)
        self.assertEqual(row['events'][0]['monotonic'], 1)
        self.assertEqual(row['events'][0]['monotonic_native'], 90001)

    def test_unavailable_monitor_does_not_change_child_lifecycle(self):
        with patch.object(hang.threading.Thread, 'start', side_effect=RuntimeError('resource limit')):
            with hang.supervise(self.child, self.env):
                self.child.wait()
        self.child.wait.assert_called_once()
        self.child.kill.assert_not_called()
        self.child.terminate.assert_not_called()

    def test_unchanged_frames_require_armed_foreground_observation_and_activity(self):
        for state in ({}, {'foreground': False}, {'visible': False}, {'appkit_age_ms': 4000}, {'monotonic': 90}):
            self.snapshots(**state)
            self.monitor.observed = None if state == {} else {'started': 99, 'captures': 0}
            with patch.object(self.monitor, 'capture') as capture:
                self.monitor.tick(100)
                capture.assert_not_called()
        self.snapshots()
        self.monitor.observed = {'started': 99, 'captures': 0}
        with patch.object(self.monitor, 'capture') as capture:
            self.monitor.tick(100)
            capture.assert_called_once()

    def test_idle_without_outstanding_gpu_or_waits_does_not_trigger(self):
        self.snapshots(pending_count=0)
        hang.atomic_json(self.directory / '4321.sync.json', {'waits': []})
        self.monitor.observed = {'started': 99, 'captures': 0}
        with patch.object(self.monitor, 'capture') as capture:
            self.monitor.tick(100)
            capture.assert_not_called()

    def test_quiet_process_requires_independent_cpu_and_thread_evidence(self):
        self.snapshots(pending_count=0, cpu_accounting_available=True, cpu_busy_cores=0.01,
                       threads=[{'state_name': 'waiting'} for _ in range(20)])
        hang.atomic_json(self.directory / '4321.sync.json', {'waits': []})
        self.monitor.observed = {'started': 99, 'captures': 0}
        with patch.object(self.monitor, 'capture') as capture:
            self.monitor.tick(100)
            capture.assert_called_once()

    def test_returning_from_background_does_not_immediately_sample_throttled_frames(self):
        self.snapshots(foreground_age_ms=300)
        self.monitor.observed = {'started': 90, 'captures': 0}
        with patch.object(self.monitor, 'capture') as capture:
            self.monitor.tick(100)
            capture.assert_not_called()
        self.snapshots(foreground_age_ms=6000)
        with patch.object(self.monitor, 'capture') as capture:
            self.monitor.tick(101)
            capture.assert_called_once()

    def test_history_keeps_transition_after_native_ring_overwrites_it(self):
        first = {'seq': 1, 'op': 2, 'handle': '0x34', 'monotonic': 100}
        second = {'seq': 2, 'op': 4, 'handle': '0x38', 'monotonic': 130}
        self.monitor.remember_sync({'monotonic': 100, 'events': [first]})
        self.monitor.remember_sync({'monotonic': 130, 'events': [second]})
        self.monitor.remember_sync({'monotonic': 131, 'events': [second]})
        self.assertEqual([e['seq'] for e in self.monitor.sync_history], [1, 2])
        self.monitor.remember_sync({'monotonic': 221, 'events': [second]})
        self.assertFalse(self.monitor.sync_history)

    def test_new_test_preserves_unfinished_previous_observation(self):
        hang.control('observe', test_id='A', distance=8, data=self.root)
        self.monitor.tick(100)
        hang.control('observe', test_id='B', distance=12, data=self.root)
        self.monitor.tick(110)
        rows = json.loads((self.directory / 'test-runs.json').read_text())
        self.assertEqual(rows[0]['world_test_id'], 'A')
        self.assertEqual(rows[0]['outcome'], 'incomplete')
        self.assertEqual(self.monitor.observed['world_test_id'], 'B')

    def test_manual_confirmation_is_retained_even_when_game_is_backgrounded(self):
        self.snapshots(foreground=False)
        self.monitor.observed = {'started': 90, 'world_test_id': 'A', 'captures': 0}
        hang.control('frozen', test_id='A', distance=8, data=self.root)
        with patch.object(hang.subprocess, 'run', side_effect=OSError('sample unavailable')):
            self.monitor.tick(100)
        summary = hang.read_json(self.directory / 'freeze-01/summary.json')
        self.assertTrue(summary['manual'])
        self.assertTrue(summary['freeze_confirmed'])
        self.assertFalse(hang.read_json(self.directory / 'freeze-01/gpu-events.json')['foreground'])

    def test_capture_targets_host_pid_limits_sampling_and_never_signals_game(self):
        def sample(command, **kwargs):
            self.assertEqual(command[:4], ['/usr/bin/sample', '4321', '5', '10'])
            self.assertEqual(kwargs['timeout'], 20)
            Path(command[-1]).write_text('Thread states\n')
            return Mock(returncode=0)
        self.snapshots()
        sync, gpu, gdk = self.monitor.snapshots()
        with patch.object(hang.subprocess, 'run', side_effect=sample) as run:
            self.monitor.capture(sync, gpu, gdk, 100)
            self.monitor.capture(sync, gpu, gdk, 101)
            run.assert_called_once()
        self.child.terminate.assert_not_called()
        self.child.kill.assert_not_called()
        summary = hang.read_json(self.directory / 'freeze-01/summary.json')
        self.assertIsNone(summary['freeze_confirmed'])
        self.assertEqual(summary['pid'], 4321)
        self.assertEqual(summary['out_of_memory'], 'not established')

    def test_failed_sample_still_keeps_evidence_and_game_running(self):
        with patch.object(hang.subprocess, 'run', side_effect=hang.subprocess.TimeoutExpired('sample', 20)):
            self.monitor.capture({}, {}, {}, 100)
        self.assertIn('TimeoutExpired', (self.directory / 'freeze-01/process-sample.txt').read_text())
        self.assertTrue((self.directory / 'freeze-01/wine-sync.json').is_file())
        self.child.kill.assert_not_called()

    def test_classifier_does_not_conflate_gpu_submission_with_completion_or_oom(self):
        self.assertIn('waiting', hang.Monitor.classify({'cpu_gpu_waits': 1}))
        self.assertIn('without recent completion', hang.Monitor.classify({'pending_count': 2, 'last_complete_age_ms': 7000}))
        self.assertIn('completing commands', hang.Monitor.classify({'last_complete_age_ms': 1}))
        self.assertIn('No recent', hang.Monitor.classify({'last_complete_age_ms': 10000}))

    def test_export_uses_allowlist_redacts_and_refuses_overwrite(self):
        (self.directory / 'session.json').write_text(json.dumps({'account': '1234567890123456', 'path': str(Path.home()) + '/private/world', 'authorization': 'Bearer abc.secret.xyz', 'access_token': 'private-value', 'request_clock_id': 1234567890123456789}))
        (self.directory / 'tokens.json').write_text('DO NOT EXPORT')
        (self.directory / 'world.dat').write_text('DO NOT EXPORT')
        (self.directory / 'process-sample.txt').symlink_to(self.log)
        output = self.root / 'diagnostics.zip'
        hang.export(output, self.root)
        with zipfile.ZipFile(output) as archive:
            self.assertEqual(set(archive.namelist()), {'session.json', 'README.txt'})
            text = archive.read('session.json').decode()
            self.assertNotIn(str(Path.home()), text)
            self.assertNotIn('abc.secret.xyz', text)
            self.assertNotIn('private-value', text)
            self.assertEqual(json.loads(text)['request_clock_id'], 1234567890123456789)
            self.assertEqual(json.loads(text)['account'], '<redacted>')
            self.assertIsNone(archive.testzip())
        with self.assertRaises(RuntimeError):
            hang.export(output, self.root)

    def test_manual_observation_records_distance_without_editing_settings(self):
        result = hang.control('observe', test_id='Luki-B', distance=8, data=self.root)
        self.assertIn('armed', result['message'])
        self.monitor.tick(100)
        self.assertEqual(self.monitor.observed['render_distance'], 8)
        hang.control('recovered', test_id='Luki-B', distance=8, data=self.root)
        self.monitor.tick(112)
        rows = json.loads((self.directory / 'test-runs.json').read_text())
        self.assertEqual(rows[0]['world_load_duration_ms'], 12000)
        self.assertEqual(rows[0]['graphics_backend'], 'd3dmetal')
        self.assertEqual(rows[0]['metal3_fallback'], '1')
        self.assertFalse(rows[0]['freeze_detected'])
        self.assertEqual(rows[0]['outcome'], 'loaded_without_reported_freeze')
        self.assertEqual(rows[0]['recovered'], True)


if __name__ == '__main__':
    unittest.main()
