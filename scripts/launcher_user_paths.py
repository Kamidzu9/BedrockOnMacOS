"""Keep Minecraft's AppData location stable across Wine runner changes."""
import json
from pathlib import Path
import subprocess

from launcher_content_migration import MARKER, local_path
from prefix_setup import configure_registry


def user_directory(prefix):
    prefix = Path(prefix).resolve()
    users = prefix / 'drive_c/users'
    # Follow the last successful recovery, including a previously retained
    # steamuser profile. Never infer the active data tree from Wine's username.
    markers = []
    for marker in users.glob('*/AppData/Roaming/*/' + MARKER):
        local_path(marker, prefix)
        record = json.loads(marker.read_text())
        if record.get('version') == 1 and record.get('target') == marker.parent.relative_to(prefix).as_posix():
            markers.append(marker)
    if markers:
        return max(markers, key=lambda p: p.stat().st_mtime_ns).parents[3]
    for name in ('crossover', 'steamuser'):
        candidate = users / name
        if candidate.exists() or candidate.is_symlink():
            return local_path(candidate, prefix)
    return local_path(users / 'crossover', prefix)


def apply(wine, prefix, env, *, user=None):
    prefix = Path(prefix).resolve()
    user = user_directory(prefix) if user is None else local_path(user, prefix)
    if user.parent != prefix / 'drive_c/users':
        raise RuntimeError('The selected user must be inside this profile’s users directory.')
    windows = 'C:\\users\\' + user.name + '\\AppData\\'
    entries = {'Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\' + folder:
               {'AppData': windows + 'Roaming', 'Local AppData': windows + 'Local'}
               for folder in ('Shell Folders', 'User Shell Folders')}
    changed = configure_registry(wine, prefix, env, entries, hive='HKEY_CURRENT_USER')
    for folder in ('Roaming', 'Local'):
        local_path(user / 'AppData' / folder, prefix).mkdir(parents=True, exist_ok=True)
    if changed:
        for flag in ('-k', '-w'):
            result = subprocess.run([str(Path(wine).parent / 'wineserver'), flag],
                                    env=env, capture_output=True, timeout=25)
            if result.returncode and not (flag == '-k' and result.returncode == 1):
                raise RuntimeError('The selected Wine session could not restart for its user paths.')
    return user / 'AppData/Roaming'
