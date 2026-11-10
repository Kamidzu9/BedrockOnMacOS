import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from launcher_process import run_streamed


class RuntimeProcessTests(unittest.TestCase):
    def test_handoff_observes_output_without_creating_a_nested_capture(self):
        from contextlib import contextmanager
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'outer.log'; log.write_text('outer collector owns this file\n')
            observed, lifecycle = [], []

            @contextmanager
            def supervise(child):
                lifecycle.append('started')
                yield
                lifecycle.append('finished')

            with contextlib.redirect_stdout(io.StringIO()):
                code = run_streamed([sys.executable, '-c', "import os; print(os.getcwd()); print('Arke teardown')"],
                                    cwd=folder, env=dict(os.environ, BOM_LAUNCH_LOG=str(log)),
                                    persist_log=False, on_line=observed.append, supervise=supervise)
            self.assertEqual(code, 0)
            self.assertEqual(observed, [str(Path(folder).resolve()) + '\n', 'Arke teardown\n'])
            self.assertEqual(lifecycle, ['started', 'finished'])
            self.assertEqual(log.read_text(), 'outer collector owns this file\n')

    def test_background_crash_flood_stays_capped_after_parent_exits(self):
        from launcher_log_capture import MAX_LOG_BYTES, LIMIT_NOTICE
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'launch.log'
            path.touch()
            marker = Path(temporary) / 'finished'
            script = ("import os,time,pathlib; pid=os.fork(); "
                      "os._exit(0) if pid else None; time.sleep(0.3); "
                      "[os.write(2,b'crash loop\\n'*8192) for _ in range(220)]; "
                      f"pathlib.Path({str(marker)!r}).touch()")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run_streamed([sys.executable, '-c', script],
                    env=dict(os.environ, BOM_LAUNCH_LOG=str(path))), 0)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if marker.exists() and path.stat().st_size == MAX_LOG_BYTES:
                    break
                time.sleep(0.05)
            self.assertTrue(marker.exists(), 'Collector must keep draining after reaching the cap')
            self.assertEqual(path.stat().st_size, MAX_LOG_BYTES)
            self.assertTrue(path.read_bytes().endswith(LIMIT_NOTICE))

    def test_log_cap_drains_large_output_and_marks_truncation(self):
        from launcher_log_capture import MAX_LOG_BYTES, LIMIT_NOTICE
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'launch.log'
            path.touch()
            script = "import os; data=b'x'*65536; [os.write(1,data) for _ in range(300)]"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(run_streamed([sys.executable, '-c', script],
                    env=dict(os.environ, BOM_LAUNCH_LOG=str(path))), 0)
            self.assertEqual(path.stat().st_size, MAX_LOG_BYTES)
            self.assertTrue(path.read_bytes().endswith(LIMIT_NOTICE))

    def test_persistent_output_is_byte_complete_beyond_old_drain_limit(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'launch.log'
            path.write_bytes(b'launch header\n')
            payload = b'x' * (3 * 1024 * 1024) + b'\xff\nlast stderr byte'
            script = "import os,sys; os.write(1,b'x'*(3*1024*1024)); os.write(2,b'\\xff\\nlast stderr byte'); sys.exit(42)"
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code = run_streamed([sys.executable, '-c', script],
                                    env=dict(os.environ, BOM_LAUNCH_LOG=str(path)))
            self.assertEqual(code, 42)
            self.assertEqual(path.read_bytes(), b'launch header\n' + payload)
            self.assertTrue(output.getvalue().endswith('last stderr byte'))

    def test_persistent_log_retains_late_descendant_output_without_blocking(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'launch.log'; path.touch()
            marker = Path(temporary) / 'finished'
            script = ("import os,time,pathlib; pid=os.fork(); "
                      "time.sleep(1.0) if pid==0 else None; "
                      "os.write(2,b'late Wine service output\\n') if pid==0 else None; "
                      f"pathlib.Path({str(marker)!r}).touch() if pid==0 else None; os._exit(0)")
            with contextlib.redirect_stdout(io.StringIO()):
                started = time.monotonic()
                self.assertEqual(run_streamed([sys.executable, '-c', script],
                    env=dict(os.environ, BOM_LAUNCH_LOG=str(path))), 0)
                self.assertLess(time.monotonic() - started, 0.9)
            deadline = time.monotonic() + 5
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(marker.exists())
            self.assertEqual(path.read_bytes(), b'late Wine service output\n')

    def test_persistent_process_preserves_signal_returncode(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'launch.log'; path.touch()
            with contextlib.redirect_stdout(io.StringIO()):
                code = run_streamed([sys.executable, '-c', 'import os,signal; os.kill(os.getpid(),signal.SIGTERM)'],
                                    env=dict(os.environ, BOM_LAUNCH_LOG=str(path)))
            self.assertEqual(code, -15)

    def test_split_utf8_final_line_and_nonzero_exit_are_preserved(self):
        script = "import os,sys; os.write(1, b'caf\\xc3'); os.write(1, b'\\xa9\\nfinal output'); sys.exit(7)"
        lines = []
        with contextlib.redirect_stdout(io.StringIO()) as output:
            with self.assertRaises(subprocess.CalledProcessError) as failure:
                run_streamed([sys.executable, '-c', script], env=dict(os.environ), check=True, on_line=lines.append)
        self.assertEqual(failure.exception.returncode, 7)
        self.assertEqual(output.getvalue(), 'café\nfinal output')
        self.assertEqual(lines, ['café\n', 'final output'])

    def test_background_pipe_holder_does_not_prevent_relaunch(self):
        # Model a Wine service retaining stdout after its parent has exited.
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'service.pid'
            script = ("import os,time,pathlib; pid=os.fork(); "
                      f"pathlib.Path({str(marker)!r}).write_text(str(pid)) if pid else None; "
                      "os.write(1,b'last main-process output\\n') if pid else None; "
                      "time.sleep(5) if pid==0 else None; os._exit(0)")
            try:
                started = time.monotonic()
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(run_streamed([sys.executable, '-c', script], env=dict(os.environ)), 0)
                    self.assertEqual(run_streamed([sys.executable, '-c', "print('second launch')"], env=dict(os.environ)), 0)
                self.assertLess(time.monotonic() - started, 3)
                self.assertIn('last main-process output', output.getvalue())
                self.assertIn('second launch', output.getvalue())
            finally:
                if marker.exists():
                    try: os.kill(int(marker.read_text()), 15)
                    except ProcessLookupError: pass
