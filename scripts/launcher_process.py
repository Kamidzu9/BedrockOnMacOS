"""Forward runtime output without waiting for pipes retained by Wine services."""
import os
import selectors
import subprocess


def run_streamed(command, *, env, check=False, on_line=None):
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

    with subprocess.Popen(command, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, bufsize=0) as child:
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
