"""Forward runtime output without waiting for pipes retained by Wine services."""
import os
import selectors
import subprocess
import time
import sys
import threading
from pathlib import Path
from contextlib import contextmanager, nullcontext


def run_streamed(command, *, env, check=False, on_line=None, cwd=None, persist_log=True, supervise=None):
    pending = bytearray()

    def consume(data, final=False):
        pending.extend(data)
        while b'\n' in pending:
            newline = pending.index(10) + 1
            forward(bytes(pending[:newline]))
            del pending[:newline]
        if pending and (final or len(pending) > 65536):
            forward(bytes(pending))
            pending.clear()

    def forward(data):
        line = data.decode('utf-8', errors='replace')
        print(line, end='', flush=True)
        if on_line:
            on_line(line)

    @contextmanager
    def process(**options):
        with subprocess.Popen(command, env=env, cwd=cwd, **options) as child:
            with supervise(child) if supervise else nullcontext():
                yield child

    if persist_log and env.get('BOM_LAUNCH_LOG'):
        # A detached collector bounds disk writes and keeps draining descendants.
        path = env['BOM_LAUNCH_LOG']
        collector = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name('launcher_log_capture.py')), path],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        with collector.stdin as output, open(path, 'rb') as reader:
            reader.seek(0, os.SEEK_END)
            with process(stdout=output, stderr=subprocess.STDOUT) as child:
                while child.poll() is None:
                    data = reader.read(65536)
                    if data:
                        consume(data)
                    else:
                        time.sleep(0.05)
                output.close()
                try:
                    collector.wait(timeout=0.1)
                except subprocess.TimeoutExpired:
                    # Reap the collector when the last background writer exits.
                    threading.Thread(target=collector.wait, daemon=True).start()
                # Drain saved output without waiting for background services.
                end = os.fstat(reader.fileno()).st_size
                while reader.tell() < end:
                    consume(reader.read(min(65536, end - reader.tell())))
                code = child.wait()
        consume(b'', final=True)
        if check and code:
            raise subprocess.CalledProcessError(code, command)
        return code

    with process(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=0) as child:
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            while True:
                if selector.select(timeout=0.1):
                    data = os.read(child.stdout.fileno(), 65536)
                    if not data:
                        break
                    consume(data)
                if child.poll() is not None:
                    # Drain already-written output, bounded against a background
                    # service that keeps producing output after the parent exits.
                    remaining = 1024 * 1024
                    while remaining > 0 and selector.select(timeout=0):
                        data = os.read(child.stdout.fileno(), min(65536, remaining))
                        if not data:
                            break
                        consume(data)
                        remaining -= len(data)
                    break
        consume(b'', final=True)
        code = child.wait()
    if check and code:
        raise subprocess.CalledProcessError(code, command)
    return code
