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
