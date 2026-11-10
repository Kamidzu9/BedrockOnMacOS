"""One backed-up Minecraft library per launcher profile, across Wine runners.

Only recognized Minecraft directories are redirected. Registry, credentials,
accounts and Release/Preview remain separate. A durable journal finishes an
interrupted publication before another launch; original trees are never deleted.
"""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import uuid

import launcher_profiles as profiles
from launcher_content_migration import EDITIONS, MARKER, UNITS, clone, signature

LIBRARY = 'shared-content'
IDENTITY = '.blockintosh-shared-content.json'
JOURNAL = '.blockintosh-content-transaction.json'
LOCK = '.blockintosh-shared-content.lock'
BACKUPS = 'content-backups'


def plain(path, boundary):
    path, boundary = Path(path).absolute(), Path(boundary).absolute()
    if not path.is_relative_to(boundary) or '..' in path.parts:
        raise RuntimeError('Shared Minecraft storage is outside this profile.')
    for current in (path, *path.parents):
        if current.is_symlink():
            raise RuntimeError('Unexpected link in shared Minecraft storage: ' + str(current))
        if current == boundary:
            return path
    raise RuntimeError('Invalid Minecraft storage boundary.')


def context(prefix):
    """Explicit development prefixes never join a player's managed library."""
    prefix = Path(prefix).absolute()
    if prefix.name not in profiles.ENGINES or prefix.parent.name != 'prefixes':
        return None
    root = prefix.parent.parent
    data = profiles.DATA.absolute()
    if root == data / 'default':
        identifier = 'default'
    elif root.parent in (data / 'profiles', data / 'removed-profiles'):
        try:
            identifier = str(uuid.UUID(root.name))
            if identifier != root.name:
                return None
            metadata = plain(root / 'profile.json', data)
            if json.loads(metadata.read_text()).get('id') != identifier:
                raise RuntimeError('The Minecraft profile identity does not match its folder.')
        except (OSError, ValueError, AttributeError) as error:
            raise RuntimeError('Could not verify the Minecraft profile identity.') from error
    else:
        return None
    plain(prefix, data)
    return root, identifier


def alias_target(path, prefix):
    """Derive an exact permitted target; no journal/marker supplies a path."""
    scope = context(prefix)
    if scope is None:
        return None
    root, _ = scope
    path = Path(path).absolute()
    try:
        parts = path.relative_to(Path(prefix).absolute()).parts
    except ValueError:
        return None
    if len(parts) < 6 or parts[:2] != ('drive_c', 'users'):
        return None
    if parts[2].casefold() in ('public', 'default', 'default user'):
        return None
    if parts[3:5] == ('AppData', 'Roaming') and parts[5] in EDITIONS:
        return Path(prefix).absolute().joinpath(*parts[:6]), root / LIBRARY / parts[5]
    if (len(parts) >= 10 and parts[3:6] == ('AppData', 'Local', 'Packages')
            and parts[7:10] == ('LocalState', 'games', 'com.mojang')):
        package = parts[6]
        for stem, edition in zip(('Microsoft.MinecraftUWP_', 'Microsoft.MinecraftWindowsBeta_'), EDITIONS):
            if package.startswith(stem) and len(package) > len(stem):
                return (Path(prefix).absolute().joinpath(*parts[:10]),
                        root / LIBRARY / edition / 'Users/Shared/games/com.mojang')
    return None


def managed_path(path, prefix):
    """Allow only our exact edition alias; reject any other ancestor link."""
    spec = alias_target(path, prefix)
    if spec is None:
        return False
    alias, target = spec
    if not alias.is_symlink():
        return False
    root, identifier = context(prefix)
    plain(alias.parent, profiles.DATA)
    plain(target, root)
    marker = plain(root / LIBRARY / IDENTITY, root)
    if json.loads(marker.read_text()) != {'version': 1, 'profile': identifier}:
        raise RuntimeError('The shared Minecraft library identity is invalid.')
    if alias.resolve() != target.absolute() or os.path.isabs(os.readlink(alias)):
        raise RuntimeError('The Minecraft data link does not point to this profile’s shared library.')
    path = Path(path).absolute()
    plain(target / path.relative_to(alias), root)
    return True


def game_closed():
    active = subprocess.run(['/usr/bin/pgrep', '-f', r'/BedrockOnMacOS/Minecraft\.Windows\.exe'],
                            capture_output=True, timeout=5)
    if active.returncode == 0:
        raise RuntimeError('Close Minecraft before combining this profile’s worlds and add-ons.')
    if active.returncode != 1:
        raise RuntimeError('Could not check whether Minecraft is closed. Your data was left untouched.')


def durable_json(path, value):
    plain(path, path.parent)
    temporary = path.with_name('.' + path.name + '-' + uuid.uuid4().hex)
    try:
        with temporary.open('x') as stream:
            json.dump(value, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
        # Persist directory entries too, so the journal precedes data renames.
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    finally:
        temporary.unlink(missing_ok=True)


def sources(root, selected):
    prefixes = [selected] + [root / 'prefixes' / engine for engine in profiles.ENGINES
                             if root / 'prefixes' / engine != selected]
    output = []
    for prefix in prefixes:
        plain(prefix, root)
        users = prefix / 'drive_c/users'
        from launcher_user_paths import user_directory
        retained = user_directory(prefix) if users.is_dir() else None
        for user in sorted(users.glob('*'), key=lambda path: (path != retained, path.name)):
            if user.name.casefold() in ('public', 'default', 'default user'):
                continue
            plain(user, root)
            if not user.is_dir():
                continue
            # Both aliases exist even before that edition is first played.
            candidates = [user / 'AppData/Roaming' / edition for edition in EDITIONS]
            candidates += sorted(user.glob('AppData/Local/Packages/Microsoft.Minecraft*/LocalState/games/com.mojang'))
            for path in candidates:
                if alias_target(path, prefix) is None:
                    continue
                if managed_path(path, prefix):
                    continue
                plain(path, root)
                if path.exists() and not path.is_dir():
                    raise RuntimeError('Expected a Minecraft data folder: ' + str(path))
                output.append((path, alias_target(path, prefix)[1]))
    return output


def pack_identity(folder):
    if folder.is_symlink() or not folder.is_dir():
        return None
    try:
        from launcher_content import read_pack_manifest
        return str(uuid.UUID(read_pack_manifest(folder / 'manifest.json')['header']['uuid']))
    except (OSError, ValueError, TypeError, KeyError, RuntimeError):
        return None


def merge_library(source, destination, conflicts):
    """Copy worlds/packs as complete units, recording inactive alternatives."""
    for entry in sorted(source.iterdir()):
        if entry.name == MARKER:
            continue
        target = destination / entry.name
        if source.name in UNITS and source.name != 'minecraftWorlds':
            identity = pack_identity(entry)
            existing = next((p for p in sorted(destination.iterdir())
                             if identity is not None and pack_identity(p) == identity), None)
            if existing is not None:
                if signature(existing) != signature(entry):
                    conflicts.append({'source': str(entry), 'active': str(existing),
                                      'reason': 'Another version of this pack is active; original kept in backup.'})
                continue
            if target.exists() or target.is_symlink():
                if signature(entry) == signature(target):
                    continue
                if identity is None or pack_identity(target) is None:
                    conflicts.append({'source': str(entry), 'active': str(target),
                                      'reason': 'Pack identity could not be verified; original kept in backup.'})
                    continue
                # Different packs happened to use the same folder name.
                target = destination / (entry.name + '.recovered-' + signature(entry)[:12])
        if not target.exists() and not target.is_symlink():
            clone(entry, target)
        elif source.name == 'minecraftWorlds':
            if signature(entry) == signature(target):
                continue
            target = destination / (entry.name + '.recovered-' + signature(entry)[:12])
            if target.exists() or target.is_symlink():
                if signature(entry) != signature(target):
                    raise RuntimeError('A recovered world has changed. Both originals were kept; launch was stopped.')
            else:
                clone(entry, target)
        elif entry.is_dir() and target.is_dir() and not entry.is_symlink() and not target.is_symlink():
            if source.name not in UNITS:
                merge_library(entry, target, conflicts)


def sync_tree(folder):
    """Flush verified regular files before the durable journal permits renames."""
    for path in sorted(folder.rglob('*')):
        if not path.is_symlink() and path.is_file():
            with path.open('rb') as stream:
                os.fsync(stream.fileno())


def resume(root, identifier, *, emit):
    """Idempotent commit. All paths and snapshots are verified before mutation."""
    journal = plain(root / JOURNAL, root)
    if not journal.exists():
        return
    plan = json.loads(journal.read_text())
    if (not isinstance(plan, dict) or plan.get('version') != 1 or plan.get('profile') != identifier
            or not isinstance(plan.get('sources'), list)
            or not isinstance(plan.get('published'), bool)):
        raise RuntimeError('The shared content recovery record is invalid. Original data was kept.')
    try:
        session_id = str(uuid.UUID(plan['session']))
        if session_id != plan['session']:
            raise ValueError()
        for key in ('before', 'after'):
            empty = plan[key] is None and (key == 'before' or plan.get('linkOnly') is True and plan['published'])
            if not empty and not re.fullmatch('[0-9a-f]{64}', plan[key]):
                raise ValueError()
    except (KeyError, ValueError, TypeError) as error:
        raise RuntimeError('The shared content recovery record is invalid.') from error
    session = plain(root / BACKUPS / session_id, root)
    library = plain(root / LIBRARY, root)
    stage = plain(session / 'staged', root)
    previous = plain(session / 'previous-library', root)
    moves = []
    for item in plan['sources']:
        if not isinstance(item, dict) or not isinstance(item.get('path'), str):
            raise RuntimeError('Invalid Minecraft recovery source.')
        relative = Path(item['path'])
        if relative.is_absolute() or '..' in relative.parts or len(relative.parts) < 3:
            raise RuntimeError('Invalid Minecraft recovery source.')
        source = root / relative
        prefix = root / 'prefixes' / relative.parts[1]
        spec = alias_target(source, prefix)
        if relative.parts[0] != 'prefixes' or spec is None or spec[0] != source:
            raise RuntimeError('Invalid Minecraft recovery source.')
        backup = plain(session / 'originals' / relative, root)
        digest = item.get('signature')
        if digest is not None and not isinstance(digest, str):
            raise RuntimeError('Invalid Minecraft recovery fingerprint.')
        snapshot = plain(session / 'snapshots' / relative, root)
        if digest is not None and (not snapshot.is_dir() or signature(snapshot) != digest):
            raise RuntimeError('A Minecraft backup failed verification. Launch was stopped.')
        if source.is_symlink():
            if not managed_path(source, prefix):
                raise RuntimeError('Unexpected Minecraft data link during recovery.')
        elif source.exists():
            plain(source, root)
            if digest is None or signature(source) != digest or backup.exists():
                raise RuntimeError('Minecraft data changed during recovery. All copies were kept; launch was stopped.')
        elif digest is not None and (not backup.is_dir() or signature(backup) != digest):
            raise RuntimeError('The original Minecraft data could not be verified. Launch was stopped.')
        moves.append((source, spec[1], backup))
    game_closed()
    if not plan['published']:
        # Recover either side of an interrupted two-rename publication.
        current = signature(library) if library.exists() else None
        if current != plan['after']:
            if current != plan['before'] and not (current is None and previous.is_dir()):
                raise RuntimeError('The shared Minecraft library changed during recovery. All copies were kept.')
            if not stage.is_dir() or signature(stage) != plan['after']:
                raise RuntimeError('The staged Minecraft library failed verification. All originals were kept.')
            if library.exists():
                if previous.exists():
                    raise RuntimeError('The previous Minecraft backup already exists. All copies were kept.')
                library.rename(previous)
            try:
                stage.rename(library)
            except BaseException:
                if not library.exists() and previous.exists():
                    previous.rename(library)
                raise
        plan['published'] = True
        durable_json(journal, plan)
    if not library.is_dir() or json.loads((library / IDENTITY).read_text()) != {'version': 1, 'profile': identifier}:
        raise RuntimeError('The shared Minecraft library is missing or invalid. Backups were kept.')
    for source, target, backup in moves:
        if source.is_symlink():
            continue
        source.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if source.exists():
            backup.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            source.rename(backup)
        # A relative link keeps working when a profile is removed/recovered.
        source.symlink_to(os.path.relpath(target, source.parent), target_is_directory=True)
    durable_json(session / 'recovery.json', {**plan, 'state': 'complete'})
    journal.unlink()
    emit('Worlds and add-ons now stay together across FEX and Rosetta in this profile. '
         'Original data and conflicting pack versions were kept in ' + str(session))


def prepare(prefix, *, emit=print):
    scope = context(prefix)
    if scope is None:
        return False
    root, identifier = scope
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = plain(root / LOCK, root)
    with lock.open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        game_closed()
        resume(root, identifier, emit=emit)
        candidates = sources(root, Path(prefix).absolute())
        if not candidates:
            return True
        library = plain(root / LIBRARY, root)
        if library.exists() and json.loads(plain(library / IDENTITY, root).read_text()) != {'version': 1, 'profile': identifier}:
            raise RuntimeError('The shared Minecraft library identity is invalid.')
        session = plain(root / BACKUPS / str(uuid.uuid4()), root)
        session.mkdir(parents=True, mode=0o700)
        if library.is_dir() and all(not source.exists() for source, _ in candidates):
            # A new runner/user needs only aliases. Do not copy gigabytes of
            # already shared worlds merely to attach an empty Windows user.
            plan = {'version': 1, 'profile': identifier, 'session': session.name,
                    'before': None, 'after': None, 'published': True, 'linkOnly': True,
                    'sources': [{'path': source.relative_to(root).as_posix(), 'signature': None}
                                for source, _ in candidates]}
            durable_json(root / JOURNAL, plan)
            resume(root, identifier, emit=emit)
            return True
        emit('Combining this profile’s worlds and add-ons. Verifying backups before changing any folders…')
        before = signature(library) if library.exists() else None
        stage = session / 'staged'
        if library.exists():
            clone(library, stage)
            if signature(stage) != before:
                raise RuntimeError('The shared Minecraft copy failed verification. Original data was kept.')
        else:
            stage.mkdir()
            durable_json(stage / IDENTITY, {'version': 1, 'profile': identifier})
        for edition in EDITIONS:
            (stage / edition / 'Users/Shared/games/com.mojang').mkdir(parents=True, exist_ok=True)
        entries, conflicts = [], []
        for source, target in candidates:
            digest = signature(source) if source.exists() else None
            relative = source.relative_to(root)
            if digest is not None:
                snapshot = session / 'snapshots' / relative
                snapshot.parent.mkdir(parents=True, exist_ok=True)
                clone(source, snapshot)
                if signature(snapshot) != digest or signature(source) != digest:
                    raise RuntimeError('Minecraft data changed during backup. All originals were kept.')
                destination = stage / target.relative_to(library)
                destination.mkdir(parents=True, exist_ok=True)
                merge_library(snapshot, destination, conflicts)
            entries.append({'path': relative.as_posix(), 'signature': digest})
        if (signature(library) if library.exists() else None) != before:
            raise RuntimeError('Minecraft data changed during backup. All originals were kept.')
        plan = {'version': 1, 'profile': identifier, 'session': session.name, 'before': before,
                'after': signature(stage), 'sources': entries, 'published': False}
        for conflict in conflicts:
            conflict['active'] = str(library / Path(conflict['active']).relative_to(stage))
        durable_json(session / 'pack-conflicts.json', conflicts)
        sync_tree(session)
        durable_json(root / JOURNAL, plan)
        resume(root, identifier, emit=emit)
    return True
