"""Drain inherited runtime output even after the launcher worker exits."""
import fcntl
import os
from pathlib import Path
import sys

MAX_LOG_BYTES = 16 * 1024 * 1024
LIMIT_NOTICE = b'\n[Launch log reached 16 MiB; further runtime output discarded.]\n'
KEEP_LOGS = 20
MAX_EVENT_BYTES = 1024 * 1024


def append_bounded(output, data, *, limit=MAX_LOG_BYTES, notice=LIMIT_NOTICE, whole=False):
    """Serialize all session writers and reserve room for a truncation notice."""
    fcntl.flock(output, fcntl.LOCK_EX)
    try:
        size = os.fstat(output.fileno()).st_size
        remaining = max(0, limit - len(notice) - size)
        if whole and len(data) > remaining:
            return
        if remaining:
            output.write(data[:remaining])
        if len(data) > remaining and size < limit:
            output.write(notice[:limit - os.fstat(output.fileno()).st_size])
    finally:
        fcntl.flock(output, fcntl.LOCK_UN)


def prune_logs(directory):
    """Keep recent sessions, skipping files still held by a capture process."""
    paths = sorted(Path(directory).glob('*.log'), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in paths[KEEP_LOGS - 1:]:  # Reserve a slot for the new session.
        try:
            with path.with_suffix('.lock').open('a') as stream:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                path.unlink()
                path.with_suffix('.events.jsonl').unlink(missing_ok=True)
                path.with_suffix('.lock').unlink(missing_ok=True)
        except (OSError, FileNotFoundError):
            continue


def capture(path):
    descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
    with os.fdopen(descriptor, 'ab', buffering=0) as output, open(Path(path).with_suffix('.lock'), 'a') as active:
        # Shared lifetime lock protects active sessions from retention cleanup.
        fcntl.flock(active, fcntl.LOCK_SH)
        while True:
            data = os.read(0, 65536)
            if not data:
                break
            # Multiple runtime helpers may append to the same session.
            append_bounded(output, data)


if __name__ == '__main__':
    capture(sys.argv[1])
