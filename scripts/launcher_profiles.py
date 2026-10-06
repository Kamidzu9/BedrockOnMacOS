"""Managed local profiles; existing experimental prefixes remain the default."""
import json
import os
from pathlib import Path
import re
import uuid

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get('BOM_DATA_DIR', Path.home() / 'Library/Application Support/BedrockOnMacOS')).expanduser().resolve()
ENGINES = {'gamehub-x64': 'minecraft-probe-prefix', 'gamehub-fex': 'minecraft-fex-probe-prefix', 'gamehub-10': 'minecraft-10-probe-prefix'}
# Legacy folders remain part of archive/recovery and credential cleanup. They
# are storage identifiers, not selectable launcher runtimes.
SUPPORTED_ENGINES = ('gamehub-x64',)


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name('.' + path.name + '.tmp')
    try:
        temporary.write_text(json.dumps(value, indent=2) + '\n')
        temporary.chmod(0o600)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def profile_name(name):
    value = str(name).strip()
    if not value or len(value) > 40 or any(ord(c) < 32 for c in value):
        raise RuntimeError('Profile names must contain 1–40 printable characters.')
    return value


def profile_record(identifier, name):
    if identifier == 'default':
        prefixes = {engine: str(ROOT / 'artifacts' / folder) for engine, folder in ENGINES.items()}
    else:
        if str(uuid.UUID(identifier)) != identifier:
            raise RuntimeError('Invalid profile identifier.')
        prefixes = {engine: str(DATA / 'profiles' / identifier / 'prefixes' / engine) for engine in ENGINES}
    return {'id': identifier, 'name': name, 'prefixes': prefixes, 'managed': identifier != 'default'}


def profiles():
    output = [profile_record('default', 'Default')]
    for path in sorted((DATA / 'profiles').glob('*/profile.json')):
        if path.is_symlink() or path.parent.is_symlink():
            continue
        try:
            value = json.loads(path.read_text())
            if value['id'] != path.parent.name:
                continue
            output.append(profile_record(value['id'], profile_name(value['name'])))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            continue
    return output


def find_profile(identifier):
    match = next((p for p in profiles() if p['id'] == identifier), None)
    if match is None:
        raise RuntimeError('The selected profile no longer exists.')
    return match


def create_profile(name):
    name = profile_name(name)
    identifier = str(uuid.uuid4())
    folder = DATA / 'profiles' / identifier
    folder.mkdir(parents=True, mode=0o700)
    atomic_json(folder / 'profile.json', {'id': identifier, 'name': name})
    return profile_record(identifier, name)


def rename_profile(identifier, name):
    record = find_profile(identifier)
    if identifier == 'default':
        raise RuntimeError('The existing Default profile cannot be renamed.')
    atomic_json(DATA / 'profiles' / identifier / 'profile.json', {'id': identifier, 'name': profile_name(name)})
    return profile_record(identifier, profile_name(name))


def profile_environment(identifier):
    find_profile(identifier)
    env = dict(os.environ)
    # Always clear inherited scope when Default is selected. Keep the real HOME.
    env.pop('BOM_XODUS_PROFILE', None)
    if identifier != 'default':
        env['BOM_XODUS_PROFILE'] = identifier
    return env
