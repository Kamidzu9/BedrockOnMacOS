"""Quit a running game at once (Cmd+Opt+Q, or D-Pad Up + Y / Triangle) and keep its options.txt intact.

The quit stops every Wine process of the profile's prefix with that prefix's own wineserver -k (never a global
kill), so a hung or zombie game goes with its services. The handoff waiting on the game then finishes as usual (mod
session, RAM disk). A marker in the prefix tells it the exit was asked for, so it reports a normal quit, and the
options.txt files the game had at launch are restored if the kill left one empty or cut short.
"""
import os
from pathlib import Path
import subprocess
import time

MARKER = '.blockintosh-quit-requested'


def marker(prefix):
    return Path(prefix) / MARKER


def request(prefix):
    """Record that the player asked to quit the game running in this prefix."""
    path = marker(prefix)
    if Path(prefix).is_dir():
        path.write_text(str(time.time()) + '\n')
    return path


def consume(prefix):
    """True once if a quit was asked for since the last call."""
    path = marker(prefix)
    if path.is_file():
        path.unlink(missing_ok=True)
        return True
    return False


def stop_prefix(prefix, wineserver):
    """wineserver -k, then -w, for this prefix alone. False when no Wine session was running there."""
    from launcher_wine_paths import wine_prefix
    env = dict(os.environ, WINEPREFIX=str(wine_prefix(Path(prefix))), WINEDEBUG='-all')
    env.pop('DYLD_INSERT_LIBRARIES', None)
    killed = subprocess.run([str(wineserver), '-k'], env=env, capture_output=True, timeout=25)
    # -k exits 1 when no server is running in the prefix
    subprocess.run([str(wineserver), '-w'], env=env, capture_output=True, timeout=25)
    return killed.returncode == 0


def snapshot_options(prefix):
    """The options.txt files of every Minecraft edition in the prefix, as they are before the game runs."""
    from launcher_content import options_files
    snapshot = {}
    for path in options_files(prefix):
        try:
            snapshot[path] = path.read_bytes()
        except OSError:
            continue
    return snapshot


def lines(data):
    return [line for line in data.splitlines() if line.strip()]


def damaged(before, after):
    """A killed write leaves options.txt missing, empty or cut short; the game then resets every setting."""
    if after is None or not after.strip():
        return bool(before.strip())
    old, new = len(lines(before)), len(lines(after))
    return old >= 10 and new < old // 2


def repair_options(snapshot, emit=print):
    """Restore any options.txt the quit damaged, keeping the damaged copy beside it."""
    restored = []
    for path, before in snapshot.items():
        try:
            after = path.read_bytes() if path.is_file() else None
        except OSError:
            after = None
        if not damaged(before, after):
            continue
        if after is not None:
            path.with_name(f'options.damaged-{time.time_ns()}.txt').write_bytes(after)
        temporary = path.with_name('.options-quit-restore.tmp')
        temporary.write_bytes(before)
        temporary.replace(path)
        restored.append(path)
        emit('Restored options.txt from launch time after the quit: ' + str(path))
    return restored
