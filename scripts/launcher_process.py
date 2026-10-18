"""Forward runtime output without waiting for pipes retained by Wine services."""
import os
import selectors
import subprocess
import time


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

    if env.get('BOM_LAUNCH_LOG'):
        # A regular file captures every byte, including output from descendants
        # retaining stdout. Read it independently for Activity; no pipe drain cap.
        path = env['BOM_LAUNCH_LOG']
        descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
        with os.fdopen(descriptor, 'ab', buffering=0) as output, open(path, 'rb') as reader:
            reader.seek(0, os.SEEK_END)
            with subprocess.Popen(command, env=env, stdout=output, stderr=subprocess.STDOUT) as child:
                while child.poll() is None:
                    data = reader.read(65536)
                    if data:
                        consume(data)
                    else:
                        time.sleep(0.05)
                # Drain all output present at exit without following a service
                # forever. Its later writes still land in the persistent file.
                end = os.fstat(reader.fileno()).st_size
                while reader.tell() < end:
                    consume(reader.read(min(65536, end - reader.tell())))
                code = child.wait()
        consume(b'', final=True)
        if check and code:
            raise subprocess.CalledProcessError(code, command)
        return code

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
