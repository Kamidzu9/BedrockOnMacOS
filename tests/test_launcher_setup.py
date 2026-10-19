"""Setup errors must retain Wine output and identify the failed operation."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_diagnostics as diagnostics
from launcher_process import run_streamed
import launcher_setup as setup


class SetupTests(unittest.TestCase):
    def test_setup_output_and_failure_survive_in_persistent_log(self):
        with tempfile.TemporaryDirectory() as temporary, contextlib.redirect_stdout(io.StringIO()) as output:
            env = diagnostics.new_launch(dict(os.environ), profile='test', engine='gamehub-x64',
                                         backend='d3dmetal', data=temporary, operation='setup')
            scripts = str(Path(setup.__file__).parent)
            code = ('import sys; sys.path.insert(0, sys.argv[1]); import launcher_setup; '
                    'launcher_setup.run([sys.executable, "-c", '
                    '"import sys; print(\'loader failure\', file=sys.stderr); sys.exit(7)"], '
                    'env=__import__("os").environ, stage="Wine initialization", timeout=10)')
            self.assertNotEqual(run_streamed([sys.executable, '-c', code, scripts], env=env), 0)
            contents = Path(env['BOM_LAUNCH_LOG']).read_text()
            self.assertIn('loader failure', contents)
            self.assertIn('Runtime setup failed during Wine initialization', contents)
            events = [json.loads(line) for line in Path(env['BOM_LAUNCH_EVENTS']).read_text().splitlines()]
            self.assertEqual(events[-1]['returncode'], 7)
            self.assertEqual(events[-1]['stage'], 'Wine initialization')
            self.assertIn('loader failure', output.getvalue())

    def test_setup_uses_error_channels_without_changing_game_environment(self):
        env = {'WINEDEBUG': '-all,+seh', 'PRIVATE_TOKEN': 'do-not-record'}
        with patch.object(setup.subprocess, 'run', return_value=subprocess.CompletedProcess(['wine'], 0)) as run, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            setup.run(['wine', 'wineboot', '-u'], env=env, stage='wineboot', timeout=90)
        self.assertEqual(env['WINEDEBUG'], '-all,+seh')
        self.assertEqual(run.call_args.kwargs['env']['WINEDEBUG'], '-all,err+all,warn+seh')
        self.assertIsNone(run.call_args.kwargs['stdout'])
        self.assertNotIn('stderr', run.call_args.kwargs)
        self.assertNotIn('do-not-record', output.getvalue())

    def test_captured_command_output_is_shown_on_timeout_and_signal_failure(self):
        for error in (subprocess.TimeoutExpired(['wine'], 30), subprocess.CalledProcessError(-11, ['wine'])):
            with self.subTest(error=error), tempfile.TemporaryFile(mode='w+t') as captured, \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                captured.write('whoami diagnostic\n')
                with patch.object(setup.subprocess, 'run', side_effect=error):
                    with self.assertRaises(type(error)):
                        setup.run(['wine', 'whoami.exe'], env={}, stage='user identification',
                                  timeout=30, stdout=captured)
                self.assertIn('whoami diagnostic', output.getvalue())
                self.assertIn('user identification', output.getvalue())
                if isinstance(error, subprocess.CalledProcessError):
                    self.assertIn('SIGSEGV', output.getvalue())
