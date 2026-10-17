"""Profile Retina rendering preferences and Wine display initialization."""
from pathlib import Path
import subprocess
import launcher_graphics as graphics
from prefix_setup import configure_registry


def enabled(identifier):
    value = graphics.read_settings(identifier).get('highDPI', False)
    if not isinstance(value, bool):
        raise RuntimeError('The profile HiDPI setting is invalid.')
    return value


def save(identifier, high_dpi):
    if not isinstance(high_dpi, bool):
        raise ValueError('HiDPI must be enabled or disabled.')
    graphics.save_settings(identifier, {'highDPI': high_dpi})


def apply(wine, prefix, env, high_dpi):
    entries = {r'Software\Wine\Mac Driver': {'RetinaMode': 'y' if high_dpi else 'n'}}
    changed = configure_registry(wine, prefix, env, entries, hive='HKEY_CURRENT_USER')
    if changed:
        # Driver options are cached per process. Stop only this selected prefix,
        # after importing and flushing the setting, before any game starts.
        server = Path(wine).parent / 'wineserver'
        for flag in ('-k', '-w'):
            result = subprocess.run([str(server), flag], env=env, capture_output=True, timeout=25)
            if result.returncode and not (flag == '-k' and result.returncode == 1):
                raise RuntimeError('The selected Wine session could not restart for its display settings.')
    print('HiDPI rendering: ' + ('on' if high_dpi else 'off') + ' (applies to this profile).', flush=True)
    return changed
