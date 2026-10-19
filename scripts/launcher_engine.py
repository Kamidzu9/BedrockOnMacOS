"""Finish a Wine runner transition before applying retained profile settings."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import launcher_profiles as profiles


def prepare(wine, prefix, env):
    wine, prefix = Path(wine), Path(prefix)
    # Paths can change through app relocation; the actual core identifies the
    # runner. Flush a previous runner before reading or importing its registry.
    core = wine.parent.parent / 'lib/wine/x86_64-unix/ntdll.so'
    if not core.is_file():
        core = next((wine.parent.parent / 'lib/wine').glob('*-unix/ntdll.so'))
    digest = hashlib.sha256(core.read_bytes()).hexdigest()
    marker = prefix / '.blockintosh-engine.json'
    if marker.is_symlink():
        raise RuntimeError('The profile runtime marker must not be a symbolic link.')
    previous = json.loads(marker.read_text()) if marker.is_file() else {}
    sync_mode = 'msync' if env.get('WINEMSYNC') == '1' else 'server'
    core_changed = previous.get('coreSHA256') != digest
    if not core_changed and previous.get('synchronization') == sync_mode:
        return False
    server = wine.parent / 'wineserver'

    def stop():
        for flag in ('-k', '-w'):
            result = subprocess.run([str(server), flag], env=env, capture_output=True, timeout=25)
            if result.returncode and not (flag == '-k' and result.returncode == 1):
                raise RuntimeError('The selected Wine session could not stop for its runtime update.')

    prefix.mkdir(parents=True, exist_ok=True, mode=0o700)
    stop()
    # wineboot may reset shell-folder defaults during an engine upgrade. Run
    # it first; launcher_user_paths then restores this profile's actual AppData.
    if core_changed:
        with tempfile.TemporaryFile() as log:
            subprocess.run([str(wine), 'wineboot', '-u'], env=env, stdout=log,
                           stderr=log, timeout=90, check=True)
        stop()
    profiles.atomic_json(marker, {'coreSHA256': digest, 'synchronization': sync_mode})
    return True
