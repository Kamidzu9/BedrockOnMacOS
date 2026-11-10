"""Keep raw process evidence independent from wrapper exit codes and secrets."""
import contextlib
import io
import json
import os
import re
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_diagnostics as diagnostics
import launcher_service as service


class DiagnosticsTests(unittest.TestCase):
    def test_event_flood_is_bounded_and_keeps_complete_json_records(self):
        from launcher_log_capture import MAX_EVENT_BYTES
        with contextlib.redirect_stdout(io.StringIO()):
            for _ in range(300):
                diagnostics.record({'type': 'flood', 'detail': 'x' * 8192}, self.env)
        path = Path(self.env['BOM_LAUNCH_EVENTS'])
        self.assertLessEqual(path.stat().st_size, MAX_EVENT_BYTES)
        self.assertGreater(path.stat().st_size, MAX_EVENT_BYTES - 16384)
        for line in path.read_text().splitlines():
            self.assertEqual(json.loads(line)['type'], 'flood')

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        with contextlib.redirect_stdout(io.StringIO()):
            self.env = diagnostics.new_launch({'PRIVATE_TOKEN': 'do-not-record'}, profile='test',
                                             engine='mcsoda-x64', backend='d3dmetal-gptk3', data=self.root)
        self.env['BOM_LAUNCH_ATTEMPT'] = 'current'

    def test_retention_removes_old_pairs_but_preserves_active_logs(self):
        import fcntl
        from launcher_log_capture import prune_logs, KEEP_LOGS
        directory = Path(self.env['BOM_LAUNCH_LOG']).parent
        active = directory / 'old.log'
        active.touch()
        with active.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_SH)
            for index in range(KEEP_LOGS + 3):
                path = directory / f'test-{index}.log'
                path.touch()
                path.with_suffix('.events.jsonl').touch()
            prune_logs(directory)
            self.assertTrue(active.exists())
            self.assertLessEqual(len(list(directory.glob('*.log'))), KEEP_LOGS)
            for event in directory.glob('*.events.jsonl'):
                self.assertTrue(event.with_suffix('').with_suffix('.log').exists())

    def events(self):
        return [json.loads(line) for line in Path(self.env['BOM_LAUNCH_EVENTS']).read_text().splitlines()]

    def test_download_output_is_saved_before_runtime_setup_even_on_zero_exit_auth_failure(self):
        child = self.root / 'fake-xodus'
        child.write_text("#!/bin/sh\nprintf '%s\\n' "
                         "'not logged in: the Microsoft account session is missing; sign in again'\n")
        child.chmod(0o700)
        with patch.object(service, 'XODUS', child), \
                patch.object(service, 'DATA', self.root), \
                patch.object(service, 'ARTIFACTS', self.root), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            with self.assertRaisesRegex(RuntimeError, 'Open Microsoft Store sign-in'):
                service.install_build('release', 'latest', self.root / 'prefix', 'mcsoda-x64',
                                      'd3dmetal', dict(os.environ, PRIVATE_TOKEN='do-not-record'))
        log = next((self.root / 'logs/launches').glob('install-*.log'))
        self.assertIn('not logged in:', log.read_text())
        self.assertNotIn('do-not-record', log.read_text())
        events = [json.loads(line) for line in log.with_suffix('.events.jsonl').read_text().splitlines()]
        self.assertEqual(events[-1]['type'], 'install-failure')
        self.assertEqual(events[-2]['returncode'], 0)
        self.assertNotIn('Preparing runtime', output.getvalue())
        self.assertFalse((self.root / 'prefix').exists())

    def test_logs_are_unique_private_and_metadata_does_not_dump_parent_environment(self):
        with contextlib.redirect_stdout(io.StringIO()):
            other = diagnostics.new_launch(self.env, profile='other', engine='mcsoda-x64', backend='d3dmetal', data=self.root)
        self.assertNotEqual(self.env['BOM_LAUNCH_LOG'], other['BOM_LAUNCH_LOG'])
        path = Path(self.env['BOM_LAUNCH_LOG'])
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(path.parent.stat().st_mode), 0o700)
        self.assertIn('d3dmetal-gptk3', path.read_text())
        self.assertNotIn('do-not-record', path.read_text())

    def test_graphics_snapshot_records_final_values_and_explicit_unset_only(self):
        env = dict(self.env, D3DM_MTL4='0', DYLD_INSERT_LIBRARIES='/test/helper', WINEDEBUG='-all,+seh')
        with contextlib.redirect_stdout(io.StringIO()):
            diagnostics.record_graphics(['/test/GameHost', 'game.exe'], '/test/stage', env)
        event = self.events()[0]
        self.assertEqual(event['environment']['D3DM_MTL4'], '0')
        self.assertEqual(event['environment']['DYLD_INSERT_LIBRARIES'], '/test/helper')
        self.assertIsNone(event['environment']['MTL_HUD_ENABLED'])
        self.assertNotIn('PRIVATE_TOKEN', event['environment'])
        self.assertEqual(event['executable'], '/test/GameHost')

    def test_raw_wine_signal_overrides_xodus_success_and_old_attempt_is_ignored(self):
        with contextlib.redirect_stdout(io.StringIO()):
            diagnostics.record_exit('wine', 77, dict(self.env, BOM_LAUNCH_ATTEMPT='previous'))
            self.assertIsNone(diagnostics.wine_returncode(self.env))
            diagnostics.record_exit('wine', -11, self.env)
            with self.assertRaises(subprocess.CalledProcessError) as failure:
                diagnostics.finish_xodus(subprocess.CompletedProcess(['xodus'], 0), self.env)
        self.assertEqual(failure.exception.returncode, -11)
        wine = self.events()[1]
        self.assertEqual(wine['signal'], 'SIGSEGV')
        self.assertEqual(wine['shellStatus'], 139)
        self.assertEqual(self.events()[-1]['returncode'], 0)

    def test_xodus_failure_without_a_wine_child_and_after_wine_success_survives(self):
        for launched in (False, True):
            with self.subTest(launched=launched), contextlib.redirect_stdout(io.StringIO()):
                if launched: diagnostics.record_exit('wine', 0, self.env)
                with self.assertRaises(subprocess.CalledProcessError) as failure:
                    diagnostics.finish_xodus(subprocess.CompletedProcess(['xodus'], 42), self.env)
                self.assertEqual(failure.exception.returncode, 42)

    def test_verified_arke_teardown_keeps_raw_evidence_but_allows_successful_handoff(self):
        event = {'type': 'arke-shutdown', 'attempt': 'current', 'rawReturncode': 9,
                 'knownTeardown': True, 'cleanupComplete': True, 'suppressed': True,
                 'signature': 'dxcompiler-teardown'}
        with contextlib.redirect_stdout(io.StringIO()):
            diagnostics.record_exit('wine', 9, self.env)
            diagnostics.record(event, self.env)
            self.assertEqual(diagnostics.wine_returncode(self.env), 9)
            self.assertEqual(diagnostics.wine_returncode(self.env, effective=True), 0)
            diagnostics.finish_xodus(subprocess.CompletedProcess(['xodus'], 0), self.env)
            with self.assertRaises(subprocess.CalledProcessError):
                diagnostics.finish_xodus(subprocess.CompletedProcess(['xodus'], 42), self.env)
            # A later failure is never covered by a previous normalization.
            diagnostics.record_exit('wine', -11, self.env)
            self.assertEqual(diagnostics.wine_returncode(self.env, effective=True), -11)

    def test_unverified_or_stale_arke_teardown_does_not_mask_failure(self):
        original = {'type': 'arke-shutdown', 'attempt': 'current', 'rawReturncode': 9,
                    'knownTeardown': True, 'cleanupComplete': True, 'suppressed': True,
                    'signature': 'dxcompiler-teardown'}
        for change in ({'attempt': 'previous'}, {'rawReturncode': -9}, {'cleanupComplete': False},
                       {'signature': 'unknown'}, {'knownTeardown': False}, {'suppressed': False}):
            with contextlib.redirect_stdout(io.StringIO()):
                diagnostics.record_exit('wine', 9, self.env)
                diagnostics.record({**original, **change}, self.env)
                with self.assertRaises(subprocess.CalledProcessError) as failure:
                    diagnostics.finish_xodus(subprocess.CompletedProcess(['xodus'], 0), self.env)
                self.assertEqual(failure.exception.returncode, 9)

    def test_service_cli_preserves_child_status_and_signal_mapping(self):
        for raw, expected in ((37, 37), (-11, 139), (-15, 143)):
            with self.subTest(raw=raw), patch.object(service, 'main', side_effect=subprocess.CalledProcessError(raw, ['child'])), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(service.cli(), expected)

    def test_diagnostic_write_failure_or_partial_event_does_not_hide_process_status(self):
        Path(self.env['BOM_LAUNCH_EVENTS']).write_text('{partial')
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(subprocess.CalledProcessError) as failure:
                diagnostics.finish_xodus(subprocess.CompletedProcess(['xodus'], 37), self.env)
        self.assertEqual(failure.exception.returncode, 37)
        with patch.object(diagnostics.os, 'open', side_effect=OSError('disk full')), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            diagnostics.record_exit('wine', -11, self.env)

    def test_beta_play_keeps_exception_warnings_without_throw_trace_flood(self):
        command = service.game_command(self.root, self.root, 'mcsoda-x64', 'd3dmetal')
        self.assertIn('--debug-channels=-all,err+all,warn+seh,+bomruntime', command)

    def test_child_locale_diagnostics_use_allowlist_without_recording_credentials(self):
        env = dict(self.env, LANG='de_DE.UTF-8', LC_MESSAGES='en_US.UTF-8',
                   LC_NUMERIC='de_DE.UTF-8', TZ='Europe/Berlin', PRIVATE_TOKEN='do-not-record')
        with contextlib.redirect_stdout(io.StringIO()):
            diagnostics.record_graphics(['wine'], self.root, env)
        event = self.events()[-1]
        self.assertEqual(event['environment']['LC_MESSAGES'], 'en_US.UTF-8')
        self.assertEqual(event['environment']['LC_NUMERIC'], 'de_DE.UTF-8')
        self.assertEqual(event['environment']['TZ'], 'Europe/Berlin')
        self.assertNotIn('do-not-record', json.dumps(event))

    def test_install_setup_and_repair_logs_record_build_os_and_storage_context(self):
        for operation in ('install', 'setup', 'repair'):
            with self.subTest(operation=operation), contextlib.redirect_stdout(io.StringIO()):
                env = diagnostics.new_launch({'PRIVATE_TOKEN': 'do-not-record'}, profile='selected',
                                             engine='mcsoda-x64', backend='d3dmetal',
                                             data=self.root, operation=operation)
                path = Path(env['BOM_LAUNCH_LOG'])
                self.assertTrue(path.name.startswith(operation + '-'))
                rows = path.read_text().splitlines()
                self.assertEqual(json.loads(rows[1])['type'], operation)
                self.assertEqual(json.loads(rows[1])['profile'], 'selected')
                context = json.loads(rows[2])
                self.assertEqual(context['type'], 'runtime-context')
                self.assertTrue(context['build'])
                self.assertIn('macOS', context)
                storage = json.loads(rows[3])
                self.assertEqual(storage['type'], 'storage-context')
                self.assertEqual(storage['dataDirectory'], str(self.root))
                self.assertEqual(storage['runtimeDirectory'], str(diagnostics.RUNTIME_ROOT))
                self.assertNotIn('do-not-record', path.read_text())

    def test_force_locale_replaces_only_the_child_locale_when_opted_in(self):
        env = dict(LANG='de_DE.UTF-8', LC_CTYPE='de_DE.UTF-8', LC_NUMERIC='de_DE.UTF-8',
                   LANGUAGE='de', TZ='Europe/Berlin', WINEPREFIX='/tmp/prefix')
        self.assertEqual(diagnostics.force_locale(env), env)
        forced = diagnostics.force_locale(dict(env, BOM_FORCE_EN_US='1'))
        self.assertEqual(forced['LC_ALL'], 'en_US.UTF-8')
        self.assertEqual(forced['LANG'], 'en_US.UTF-8')
        for key in ('LC_CTYPE', 'LC_NUMERIC', 'LANGUAGE'):
            self.assertNotIn(key, forced)
        # The timezone and unrelated variables stay as the tester configured them.
        self.assertEqual(forced['TZ'], 'Europe/Berlin')
        self.assertEqual(forced['WINEPREFIX'], '/tmp/prefix')
        self.assertEqual(env['LANG'], 'de_DE.UTF-8')

    def test_settings_toggle_requests_a_channel_set_the_service_accepts(self):
        """The toggle is useless if the launcher's own value is rejected."""
        model = (Path(__file__).resolve().parents[1]
                 / 'native/BedrockOnMacOS/Sources/BedrockOnMacOS/LauncherModel.swift').read_text()
        match = re.search(r'static let verboseDebugChannels = "([^"]+)"', model)
        self.assertIsNotNone(match, 'LauncherModel no longer declares verboseDebugChannels')
        self.assertEqual(match.group(1), diagnostics.VERBOSE_DEBUG_CHANNELS)
        for channels, accepted in ((diagnostics.VERBOSE_DEBUG_CHANNELS, True),
                                   (diagnostics.DEFAULT_DEBUG_CHANNELS, True),
                                   ('-all,+relay', False)):
            with self.subTest(channels=channels):
                result = subprocess.run(
                    [sys.executable, str(Path(service.__file__)), 'play', '--debug-channels=' + channels],
                    capture_output=True, text=True,
                    env=dict(os.environ, BOM_DATA_DIR=str(self.root / 'service-data')))
                rejected = 'argument --debug-channels: invalid choice' in result.stderr
                self.assertEqual(rejected, not accepted, result.stderr)
