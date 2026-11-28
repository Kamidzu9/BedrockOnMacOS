"""Record the Xbox Live game events Minecraft writes, for achievements work.

Minecraft's achievements are event based: the game reports gameplay through
XGameEventWrite and Xbox Live grades achievements from those reports. The
GDK runtime (patches/gdk/0006) appends each call, exactly as the game made it,
to the file this module names in BOM_GAME_EVENT_LOG. Nothing here uploads,
edits, merges or replays an event; whether events may ever be sent to Xbox
Live is a separate, unvalidated step (docs/achievements.md).

On for a profile that turned on Xbox achievements (xboxAchievements in its
launch settings, off by default) or with BOM_GAME_EVENTS=record, and only for
an online session with a signed-in account. Files are private to that account (0700 folder, 0600
files) and only the last few sessions are kept.
"""
import json
import os
from pathlib import Path
import time
import uuid

from launcher_profiles import DATA

ENVIRONMENT = 'BOM_GAME_EVENT_LOG'
MODES = ('off', 'record')
KEEP_SESSIONS = 5
RECORD_LIMIT = 4 * 65536 + 4096


def mode(environ=None):
    value = (os.environ if environ is None else environ).get('BOM_GAME_EVENTS', 'off').strip().lower()
    return value if value in MODES else 'off'


def achievements_enabled(profile):
    """Opt-in per profile, like Xbox presence; off unless the player turns it on."""
    import launcher_graphics as graphics
    path = graphics.settings_path(profile)
    if not path.exists():
        return False
    if path.is_symlink() or path.stat().st_size > 16384:
        raise RuntimeError('The profile launch settings are invalid.')
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise RuntimeError('The profile launch settings are invalid.')
    return value.get('xboxAchievements') is True


def save_achievements(profile, value):
    import launcher_graphics as graphics
    import launcher_profiles as profiles
    path = graphics.settings_path(profile)
    if path.is_symlink() or path.parent.is_symlink() or path.exists() and path.stat().st_size > 16384:
        raise RuntimeError('The profile launch settings are invalid.')
    settings = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(settings, dict):
        raise RuntimeError('The profile launch settings are invalid.')
    settings.setdefault('graphicsBackend', graphics.DEFAULT)
    profiles.atomic_json(path, {**settings, 'xboxAchievements': bool(value)})


def folder(account):
    import launcher_accounts as accounts
    accounts.valid_id(account)
    root = DATA / 'accounts' / account
    path = root / 'game-events'
    if root.is_symlink() or path.is_symlink():
        raise RuntimeError('Account storage must be a local directory.')
    return path


def wine_path(path):
    return 'Z:' + str(Path(path)).replace('/', '\\')


class Session:
    """One launch's event file; inert when path is None."""

    def __init__(self, path=None):
        self.path = path

    @property
    def active(self):
        return self.path is not None

    def records(self):
        if not self.active:
            return []
        return read_records(self.path)

    def summary(self):
        if not self.active:
            return None
        records = self.records()
        names = {}
        for record in records:
            names[record['name']] = names.get(record['name'], 0) + 1
        if not records:
            return 'Xbox game events: none recorded this session.'
        # Event names and counts only; property bags can describe the world.
        listed = ', '.join(name + ' x' + str(count) for name, count in sorted(names.items()))
        return ('Xbox game events: ' + str(len(records)) + ' recorded this session (' + listed + '). '
                'Record kept on this Mac: ' + str(self.path))


def prepare(env, account, environ=None, enabled=False):
    """Create this session's private event file and point the runtime at it."""
    env.pop(ENVIRONMENT, None)
    if account is None or (mode(environ) == 'off' and not enabled):
        return Session()
    path = folder(account)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    prune(path, keep=KEEP_SESSIONS - 1)
    name = time.strftime('session-%Y%m%dT%H%M%SZ-', time.gmtime()) + uuid.uuid4().hex[:8] + '.jsonl'
    log = path / name
    descriptor = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(descriptor)
    env[ENVIRONMENT] = wine_path(log)
    return Session(log)


def prune(path, keep):
    sessions = sorted(p for p in path.glob('session-*.jsonl') if p.is_file() and not p.is_symlink())
    for old in sessions[:max(0, len(sessions) - keep)]:
        old.unlink(missing_ok=True)


def valid(record):
    return (isinstance(record, dict) and record.get('version') == 1
            and all(isinstance(record.get(key), str) for key in
                    ('time', 'xuid', 'scid', 'playSessionId', 'name', 'dimensions', 'measurements'))
            and record['xuid'].isdigit() and record['name'] != '' and record['scid'] != '')


def read_records(path):
    """Complete, well-formed lines only; a line still being written is skipped."""
    records = []
    try:
        with open(path, 'rb') as stream:
            data = stream.read()
    except OSError:
        return records
    for line in data.split(b'\n')[:-1] if not data.endswith(b'\n') else data.split(b'\n'):
        if not line.strip() or len(line) > RECORD_LIMIT:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if valid(record):
            records.append(record)
    return records


def finish(session, emit=print):
    try:
        line = session.summary()
        if line:
            emit(line)
    except Exception:
        pass  # Never let event bookkeeping fail or delay a launch's cleanup.
