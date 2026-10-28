"""Managed local profiles; existing experimental prefixes remain the default."""
import json
import os
from pathlib import Path
import re
import uuid
from launcher_paths import DATA, ENGINE, LEGACY_ENGINE, default_prefix

ROOT = Path(__file__).resolve().parent.parent
ENGINES = {'metalsharp-fex': 'minecraft-metalsharp-probe-prefix', ENGINE: 'minecraft-probe-prefix', LEGACY_ENGINE: 'minecraft-probe-prefix',
           'gamehub-fex': 'minecraft-fex-probe-prefix', 'gamehub-10': 'minecraft-10-probe-prefix'}
# Legacy folders remain part of archive/recovery and credential cleanup. They
# are storage identifiers, not selectable launcher runtimes. MetalSharp uses
# its own optional prefix. LEGACY_ENGINE also
# keeps archives written under the former engine name restorable.
SUPPORTED_ENGINES = (ENGINE, 'metalsharp-fex')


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


def adopt_legacy_prefix(prefixes):
    """Move a prefix saved under the former engine name to the current one.

    The folder name is the only record of where a profile's worlds, accounts
    and registry live, so the rename has to happen before anything reads the
    path. Renaming within one directory is atomic, and a pre-existing current
    prefix always wins so a half-migrated profile is never merged.
    """
    legacy, current = Path(prefixes[LEGACY_ENGINE]), Path(prefixes[ENGINE])
    if legacy == current or current.exists() or current.is_symlink():
        return
    if legacy.is_symlink() or not legacy.is_dir():
        return
    try:
        current.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        legacy.rename(current)
    except OSError as error:
        raise RuntimeError('Could not move this profile to the renamed runtime folder: ' + str(error))


def profile_record(identifier, name, *, adopt=True):
    if identifier == 'default':
        prefixes = {engine: str(default_prefix(engine)) for engine in ENGINES}
    else:
        if str(uuid.UUID(identifier)) != identifier:
            raise RuntimeError('Invalid profile identifier.')
        prefixes = {engine: str(DATA / 'profiles' / identifier / 'prefixes' / engine) for engine in ENGINES}
    if adopt:
        adopt_legacy_prefix(prefixes)
    return {'id': identifier, 'name': name, 'prefixes': prefixes, 'managed': identifier != 'default'}


def profile_inventory():
    """Discover identities without moving prefixes or requiring a selection."""
    output = [profile_record('default', 'Default', adopt=False)]
    issues = []
    for folder in sorted((DATA / 'profiles').glob('*')):
        if not folder.is_dir():
            continue
        path = folder / 'profile.json'
        if path.is_symlink() or path.parent.is_symlink():
            issues.append({'id': folder.name, 'reason': 'Profile metadata is linked; it was not followed.'})
            continue
        try:
            value = json.loads(path.read_text())
            if value['id'] != path.parent.name:
                raise ValueError('Profile ID does not match its folder.')
            output.append(profile_record(value['id'], profile_name(value['name']), adopt=False))
        except FileNotFoundError:
            issues.append({'id': folder.name, 'reason': 'profile.json is missing; existing files were left untouched.'})
        except OSError as error:
            issues.append({'id': folder.name, 'reason': 'Could not read profile.json: ' + str(error)})
        except (ValueError, KeyError, TypeError, RuntimeError):
            issues.append({'id': folder.name, 'reason': 'profile.json has invalid metadata or a mismatched ID; existing files were left untouched.'})
    return {'profiles': output, 'issues': issues, 'dataDirectory': str(DATA)}


def profiles():
    return profile_inventory()['profiles']


def find_profile(identifier):
    match = next((p for p in profiles() if p['id'] == identifier), None)
    if match is None:
        raise RuntimeError('The selected profile no longer exists.')
    # Migration failures must remain explicit errors, never hide the identity
    # from discovery or make a valid profile appear deleted.
    adopt_legacy_prefix(match['prefixes'])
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
