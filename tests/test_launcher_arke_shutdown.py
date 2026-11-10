"""Teardown classification must never hide gameplay crashes or failed cleanup."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_arke_shutdown as shutdown

ENABLED = '[arke] enabled\n'
STOPPING = '[LeviLamina] Disabling mods...\n'
DISABLED = '[LeviLamina] Disabling arke v0.1.0\n'
FLIGHT = 'mullion: flight record of exception in dxcompiler.dll+0x3ca320 in /logs/Minecraft.Windows.exe.flight\n'
QUEUE = '00f0:warn:seh:OutputDebugStringA "XERROR: Handle: handle leak detected (0000000005552c20:TaskQueue)"\n'
ACCESS = '00f0:warn:seh:dispatch_exception EXCEPTION_ACCESS_VIOLATION exception (code=c0000005) raised\n'
FAILFAST = '00f0:err:seh:NtRaiseException Unhandled exception code c0000409 flags 1 addr 0x6ffff6b703ad\n'


def evidence(*lines):
    result = shutdown.ShutdownEvidence()
    for line in lines:
        result.observe(line)
    return result


class ArkeShutdownTests(unittest.TestCase):
    def test_observed_fex_and_rosetta_teardown_signatures(self):
        for lines in ((FLIGHT,), (QUEUE, ACCESS, FAILFAST)):
            state = evidence(ENABLED, STOPPING, DISABLED, *lines)
            self.assertTrue(state.matches(9))
            self.assertTrue(state.matches(-9))
            self.assertFalse(state.matches(-11))
            self.assertFalse(state.matches(1))
        state = evidence('\x1b[38;2;32;178;170m' + ENABLED + '\x1b[0m', STOPPING, DISABLED, FLIGHT)
        self.assertTrue(state.matches(9))

    def test_no_suppression_for_gameplay_faults_or_partial_shutdown(self):
        cases = [(ENABLED, FLIGHT),
                 (ENABLED, DISABLED, FLIGHT),
                 (ENABLED, STOPPING, DISABLED),
                 (STOPPING, DISABLED, FLIGHT),
                 (ENABLED, ACCESS, STOPPING, DISABLED, FLIGHT),
                 (ENABLED, STOPPING, DISABLED, QUEUE, FAILFAST),
                 (ENABLED, STOPPING, DISABLED, FLIGHT.replace('0x3ca320', '0x123456')),
                 (ENABLED, STOPPING, DISABLED, 'failed assertion: unrelated renderer failure', FLIGHT)]
        for lines in cases:
            with self.subTest(lines=lines):
                self.assertFalse(evidence(*lines).matches(9))

    def test_expired_shutdown_and_reenabled_mod_do_not_match(self):
        state = evidence(ENABLED, STOPPING, DISABLED, FLIGHT)
        with patch.object(shutdown.time, 'monotonic', return_value=state.stopped_at + 16):
            self.assertFalse(state.matches(9))
        state.observe(ENABLED)
        self.assertFalse(state.matches(9))

    def test_cleanup_is_scoped_and_waited_and_does_not_inject_the_game_helper(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); server = root / 'wineserver'; server.touch()
            env = {'WINEPREFIX': str(root / 'selected-prefix'), 'DYLD_INSERT_LIBRARIES': '/game-hook', 'KEEP': 'yes'}
            with patch.object(shutdown.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
                self.assertTrue(shutdown.stop_prefix(root / 'wine', env))
            self.assertEqual([call.args[0] for call in run.call_args_list],
                             [[str(server), '-k'], [str(server), '-w']])
            for call in run.call_args_list:
                self.assertEqual(call.kwargs['env']['WINEPREFIX'], env['WINEPREFIX'])
                self.assertNotIn('DYLD_INSERT_LIBRARIES', call.kwargs['env'])
                self.assertLessEqual(call.kwargs['timeout'], 5)
            self.assertIn('DYLD_INSERT_LIBRARIES', env)

    def test_missing_scope_and_wait_failure_cannot_claim_cleanup(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); (root / 'wineserver').touch()
            with patch.object(shutdown.subprocess, 'run') as run:
                for prefix in (None, '', '/', 'relative'):
                    self.assertFalse(shutdown.stop_prefix(root / 'wine', {'WINEPREFIX': prefix}))
                run.assert_not_called()
            with patch.object(shutdown.subprocess, 'run', side_effect=[
                    subprocess.CompletedProcess([], 1), subprocess.TimeoutExpired('server', 5)]):
                self.assertFalse(shutdown.stop_prefix(root / 'wine', {'WINEPREFIX': str(root / 'prefix')}))

    def test_raw_failure_survives_unless_both_pattern_and_cleanup_match(self):
        env = {'BOM_LAUNCH_ATTEMPT': 'this-game'}
        for known, cleaned, raw, expected in ((True, True, 9, 0), (True, False, 9, 9),
                                             (False, True, 9, 9), (False, False, 0, 1),
                                             (True, True, -11, -11), (False, True, 0, 0)):
            state = evidence(ENABLED, STOPPING, DISABLED, FLIGHT) if known else evidence(ENABLED)
            with patch.object(shutdown, 'stop_prefix', return_value=cleaned), \
                    patch.object(shutdown.diagnostics, 'record') as record, redirect_stdout(io.StringIO()):
                self.assertEqual(shutdown.finish('/wine', env, state, raw), expected)
            event = record.call_args.args[0]
            self.assertEqual(event['rawReturncode'], raw)
            self.assertEqual(event['suppressed'], known and cleaned and raw == 9)
            self.assertEqual(event['attempt'], 'this-game')
