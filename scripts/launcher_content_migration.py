"""Recover Minecraft data after a Wine runner changes its Windows user folder.

Publish a staged union into the runtime's actual AppData folder. Original legacy
trees and the previous destination are retained. World databases are copied as
whole directories and never merged file by file.
"""
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import stat
import subprocess
import tempfile
import uuid

EDITIONS = ('Minecraft Bedrock', 'Minecraft Bedrock Preview')
MARKER = '.blockintosh-content-migration.json'
UNITS = {'minecraftWorlds', 'resource_packs', 'behavior_packs', 'skin_packs',
         'world_templates', 'development_resource_packs', 'development_behavior_packs'}


def local_path(path, prefix):
    path, prefix = Path(path).absolute(), Path(prefix).absolute()
    if not path.is_relative_to(prefix):
        raise RuntimeError('Minecraft data recovery must stay inside the selected profile.')
    current = path
    while current != prefix.parent:
        if current.is_symlink():
            raise RuntimeError('Minecraft data recovery cannot follow a linked user or data directory.')
        current = current.parent
    return path


def migrated_sources(prefix):
    prefix = Path(prefix).resolve()
    sources = set()
    for edition in EDITIONS:
        candidates = []
        for marker in prefix.glob('drive_c/users/*/AppData/Roaming/' + edition + '/' + MARKER):
            try:
                local_path(marker, prefix)
                record = json.loads(marker.read_text())
                target = marker.parent
                if record.get('version') != 1 or record.get('target') != target.relative_to(prefix).as_posix():
                    continue
                candidates.append((marker.stat().st_mtime_ns, target, record))
            except (OSError, ValueError, TypeError, AttributeError, RuntimeError):
                continue
        if candidates:
            _, target, record = max(candidates, key=lambda value: value[0])
            for name in record.get('sources', []):
                try:
                    if not isinstance(name, str):
                        continue
                    relative = Path(name)
                    if relative.is_absolute() or '..' in relative.parts:
                        continue
                    source = local_path(prefix / relative, prefix)
                    if source != target and source.name == edition and source.parent.name == 'Roaming':
                        sources.add(source)
                except (OSError, ValueError, TypeError, AttributeError, RuntimeError):
                    continue
    return sources


def signature(path):
    """Compare complete directory contents without following linked packs."""
    path = Path(path)
    digest = hashlib.sha256()
    entries = [path] + sorted(path.rglob('*')) if path.is_dir() and not path.is_symlink() else [path]
    for entry in entries:
        relative = entry.relative_to(path).as_posix()
        digest.update(relative.encode() + b'\0')
        mode = entry.lstat().st_mode
        if stat.S_ISLNK(mode):
            digest.update(b'link\0' + os.readlink(entry).encode())
        elif stat.S_ISREG(mode):
            digest.update(b'file\0')
            with entry.open('rb') as stream:
                digest.update(hashlib.file_digest(stream, 'sha256').digest())
        elif stat.S_ISDIR(mode):
            digest.update(b'dir\0')
        else:
            raise RuntimeError('Minecraft data contains a non-regular file. Recovery stopped without replacing it.')
    return digest.hexdigest()


def clone(source, destination):
    if source.is_symlink():
        destination.symlink_to(source.resolve(), target_is_directory=source.is_dir())
    elif source.is_dir():
        shutil.copytree(source, destination, symlinks=True)
        # A pack linked outside the copied subtree must keep its original target.
        for link in destination.rglob('*'):
            if link.is_symlink():
                original = source / link.relative_to(destination)
                resolved = original.resolve()
                if not resolved.is_relative_to(source):
                    link.unlink()
                    link.symlink_to(resolved, target_is_directory=original.is_dir())
    else:
        shutil.copy2(source, destination)


def merge(source, destination):
    for entry in sorted(source.iterdir()):
        if entry.name == MARKER:
            continue
        target = destination / entry.name
        if not target.exists() and not target.is_symlink():
            clone(entry, target)
        elif source.name == 'minecraftWorlds':
            if signature(entry) == signature(target):
                continue
            # Two versions of one world remain independently playable. In
            # particular, never combine LevelDB files from different versions.
            recovered = destination / (entry.name + '.recovered-' + signature(entry)[:12])
            if recovered.exists() or recovered.is_symlink():
                if signature(recovered) != signature(entry):
                    raise RuntimeError('A recovered world has changed. Recovery stopped to preserve both versions.')
            else:
                clone(entry, recovered)
        elif entry.is_dir() and target.is_dir() and not entry.is_symlink() and not target.is_symlink():
            if source.name not in UNITS:
                merge(entry, target)
            # Existing packs/settings in the active Windows user take priority;
            # their legacy versions remain intact in the original user folder.


def recover(prefix, roaming, emit=print):
    try:
        relative = Path(roaming).absolute().relative_to(Path(prefix).absolute())
    except ValueError:
        raise RuntimeError('Minecraft data recovery must stay inside the selected profile.') from None
    prefix = Path(prefix).resolve()
    roaming = local_path(prefix / relative, prefix)
    backups = []
    for edition in EDITIONS:
        target = local_path(roaming / edition, prefix)
        local_path(target / MARKER, prefix)
        already = migrated_sources(prefix)
        sources = [local_path(p, prefix) for p in sorted(prefix.glob('drive_c/users/*/AppData/Roaming/' + edition))
                   if p != target and p not in already and p.is_dir()]
        if not sources:
            continue
        roaming.mkdir(parents=True, exist_ok=True)
        stage = Path(tempfile.mkdtemp(prefix='.blockintosh-recover-', dir=roaming))
        staged = stage / edition
        backup = None
        try:
            if target.exists():
                clone(target, staged)
            else:
                staged.mkdir()
            for source in sources:
                merge(source, staged)
            previous = []
            if (target / MARKER).is_file():
                previous = json.loads((target / MARKER).read_text()).get('sources', [])
            record = {'version': 1, 'target': target.relative_to(prefix).as_posix(),
                      'sources': sorted(set(previous + [p.relative_to(prefix).as_posix() for p in sources]))}
            (staged / MARKER).write_text(json.dumps(record, indent=2) + '\n')
            if target.exists():
                backup = local_path(prefix / '.blockintosh-content-backups' / str(uuid.uuid4()) / edition, prefix)
                backup.parent.mkdir(parents=True)
                target.rename(backup)
            try:
                staged.rename(target)
            except BaseException:
                if backup is not None:
                    backup.rename(target)
                raise
            if backup is not None:
                backups.append(str(backup))
            emit('Recovered ' + edition + ' data into ' + str(target) + '. Legacy data was preserved.')
            if backup is not None:
                emit('Previous runtime data backup: ' + str(backup))
        finally:
            shutil.rmtree(stage)
    return backups


def prepare(wine, prefix, env, *, roaming=None):
    # Query the actual runner instead of assuming steamuser, crossover, or the
    # macOS login name. The service invokes this while holding operation.lock.
    active = subprocess.run(['/usr/bin/pgrep', '-f', r'/BedrockOnMacOS/Minecraft\.Windows\.exe'],
                            capture_output=True, timeout=5)
    if active.returncode == 0:
        raise RuntimeError('Close Minecraft before recovering this profile’s data.')
    if active.returncode != 1:
        raise RuntimeError('Could not check whether Minecraft is running. Data recovery was not started.')
    if roaming is not None:
        return recover(prefix, roaming)
    # Wine services may retain console handles after cmd exits. Files let us
    # wait for cmd itself without waiting for a background service's pipe EOF.
    with tempfile.TemporaryFile(mode='w+t') as output, tempfile.TemporaryFile(mode='w+t') as errors:
        subprocess.run([str(wine), 'cmd', '/d', '/c', 'echo %APPDATA%'],
                       env=env, stdout=output, stderr=errors, timeout=45, check=True)
        output.seek(0)
        lines = [line.strip() for line in output.read(65536).splitlines() if line.strip()]
    if len(lines) != 1:
        raise RuntimeError('Could not identify the runtime’s Minecraft data folder. Launch was stopped to protect saves.')
    windows = PureWindowsPath(lines[0])
    if windows.drive.lower() != 'c:' or not windows.is_absolute() or '..' in windows.parts:
        raise RuntimeError('The runtime returned an unsupported AppData folder. Launch was stopped to protect saves.')
    relative = windows.parts[1:]
    if len(relative) != 4 or tuple(p.lower() for p in (relative[0], *relative[2:])) != ('users', 'appdata', 'roaming'):
        raise RuntimeError('The runtime returned an unsupported user data layout.')
    users = Path(prefix) / 'drive_c/users'
    username = next((p.name for p in users.glob('*') if p.name.casefold() == relative[1].casefold()), relative[1])
    return recover(prefix, users / username / 'AppData/Roaming')
