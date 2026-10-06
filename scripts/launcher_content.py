"""Account-aware Minecraft content imports and non-destructive world archives.

Account selection and pack classification follow BedrockOnLinux bol.content
(MIT); the archive validation and transactional staging are implemented here.
"""
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import time
import uuid
import unicodedata
import zipfile

MAX_ARCHIVE_BYTES = 16 * 1024**3
MAX_ARCHIVE_ENTRIES = 100_000


def options_files(prefix):
    return list((Path(prefix) / 'drive_c/users').glob(
        '*/AppData/Roaming/Minecraft Bedrock/Users/*/games/com.mojang/minecraftpe/options.txt'))


def latest_options(prefix):
    paths = options_files(prefix)
    return max(paths, key=lambda p: p.stat().st_mtime_ns) if paths else None


def shared_content(prefix):
    paths = list((Path(prefix) / 'drive_c/users').glob(
        '*/AppData/Roaming/Minecraft Bedrock/Users/Shared/games/com.mojang'))
    if len(paths) == 1:
        return paths[0]
    latest = latest_options(prefix)
    if latest:
        return latest.parents[4] / 'Shared/games/com.mojang'
    users = [p for p in (Path(prefix) / 'drive_c/users').glob('*')
             if p.is_dir() and p.name.lower() not in ('public', 'default', 'default user')]
    if len(users) != 1:
        raise RuntimeError('Prepare this profile before importing Minecraft content.')
    return users[0] / 'AppData/Roaming/Minecraft Bedrock/Users/Shared/games/com.mojang'


def active_content(prefix):
    latest = latest_options(prefix)
    return latest.parent.parent if latest else shared_content(prefix)


def content_destination(prefix, subfolder):
    if subfolder in ('minecraftWorlds', 'world_templates', 'custom_skins'):
        return active_content(prefix) / subfolder
    return shared_content(prefix) / subfolder


def worlds(prefix):
    try:
        root = content_destination(prefix, 'minecraftWorlds')
    except RuntimeError:
        return []
    output = []
    for folder in sorted(root.glob('*')):
        if folder.is_symlink() or not folder.is_dir() or not (folder / 'level.dat').is_file():
            continue
        try:
            name = (folder / 'levelname.txt').read_text(encoding='utf-8').strip()[:200]
        except (OSError, UnicodeError):
            name = folder.name
        output.append({'id': folder.name, 'name': name or folder.name, 'path': str(folder),
                       'modified': (folder / 'level.dat').stat().st_mtime})
    return output


def world_folder(prefix, identifier):
    match = next((w for w in worlds(prefix) if w['id'] == identifier), None)
    if match is None:
        raise RuntimeError('The selected world was not found in this profile.')
    return Path(match['path'])


def regular_tree(folder):
    for root, dirs, files in os.walk(folder, followlinks=False):
        for name in dirs + files:
            path = Path(root) / name
            if path.is_symlink():
                raise RuntimeError('Content contains a symbolic link: ' + name)
            if name in files and not stat.S_ISREG(path.stat().st_mode):
                raise RuntimeError('Content contains a non-regular file: ' + name)
        for name in files:
            yield Path(root) / name


def export_world(prefix, identifier, destination):
    folder = world_folder(prefix, identifier)
    destination = Path(destination).expanduser().absolute()
    if destination.suffix.lower() != '.mcworld':
        raise RuntimeError('Choose a .mcworld destination.')
    if destination.exists() or destination.is_symlink():
        raise RuntimeError('Choose a new filename; existing exports are not overwritten.')
    if destination.resolve().is_relative_to(folder.resolve()):
        raise RuntimeError('Export outside the live world folder.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.world-export-', dir=destination.parent)
    os.close(fd)
    staged = Path(temporary)
    try:
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for path in regular_tree(folder):
                archive.write(path, path.relative_to(folder).as_posix())
        with zipfile.ZipFile(staged) as archive:
            bad = archive.testzip()
            if bad:
                raise RuntimeError('Archive verification failed: ' + bad)
        # Atomic publication with no overwrite, even if another process wins.
        os.link(staged, destination)
    finally:
        staged.unlink(missing_ok=True)
    return str(destination)


def validate_entries(archive, budget):
    entries = archive.infolist()
    budget['count'] += len(entries)
    budget['bytes'] += sum(entry.file_size for entry in entries)
    if budget['count'] > MAX_ARCHIVE_ENTRIES or budget['bytes'] > MAX_ARCHIVE_BYTES:
        raise RuntimeError('This content archive is too large to import.')
    seen = set()
    components = {}
    kinds = {}
    for entry in entries:
        raw = entry.filename
        path = PurePosixPath(raw)
        mode = entry.external_attr >> 16
        if (not raw or '\\' in raw or ':' in raw or path.is_absolute() or '..' in path.parts or
            any(ord(c) < 32 for c in raw) or not path.parts or
            stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR))):
            raise RuntimeError('Unsafe content archive path: ' + raw)
        key = unicodedata.normalize('NFC', '/'.join(path.parts)).casefold()
        if key in seen:
            raise RuntimeError('Duplicate content archive path: ' + raw)
        seen.add(key)
        for length in range(1, len(path.parts) + 1):
            spelling = '/'.join(path.parts[:length])
            component = unicodedata.normalize('NFC', spelling).casefold()
            if component in components and components[component] != spelling:
                raise RuntimeError('Case-colliding content archive path: ' + raw)
            components[component] = spelling
            kind = 'directory' if length < len(path.parts) or entry.is_dir() else 'file'
            if component in kinds and kinds[component] != kind:
                raise RuntimeError('Conflicting content archive path: ' + raw)
            kinds[component] = kind


def safe_extract(source, destination, budget):
    with zipfile.ZipFile(source) as archive:
        validate_entries(archive, budget)
        archive.extractall(destination)


def pack_type(manifest):
    modules = manifest.get('modules', [])
    types = {str(m.get('type', '')).lower() for m in modules if isinstance(m, dict)}
    if types & {'skin_pack', 'skins'}:
        return 'skin_packs'
    if types & {'data', 'script', 'client_data'}:
        return 'behavior_packs'
    if 'world_template' in types:
        return 'world_templates'
    return 'resource_packs'


def safe_name(name):
    return re.sub(r'[^\w .()-]', '_', str(name).strip())[:80] or 'Imported'


def import_content(prefix, source):
    source = Path(source).expanduser().resolve()
    extension = source.suffix.lower()
    if extension not in ('.mcworld', '.mcpack', '.mcaddon', '.mctemplate', '.mcskin'):
        raise RuntimeError('Choose a Minecraft world, pack, addon, template or skin archive.')
    if not source.is_file() or not zipfile.is_zipfile(source):
        raise RuntimeError('The selected file is not a Minecraft ZIP archive.')
    base = active_content(prefix)
    base.mkdir(parents=True, exist_ok=True)
    budget = {'count': 0, 'bytes': 0}
    committed = []
    with tempfile.TemporaryDirectory(prefix='.import-', dir=base) as temporary:
        staging = Path(temporary) / 'payload'
        staging.mkdir()
        safe_extract(source, staging, budget)
        if extension in ('.mcworld', '.mctemplate'):
            # Support both archives rooted at the world and one enclosing folder.
            levels = list(staging.rglob('level.dat'))
            roots = [p.parent for p in levels if (p.parent / 'db').is_dir()]
            if len(roots) != 1:
                raise RuntimeError('The archive must contain one complete Bedrock world (level.dat and db).')
            plans = [(roots[0], 'minecraftWorlds' if extension == '.mcworld' else 'world_templates', source.stem)]
        else:
            # .mcaddon commonly contains nested .mcpack archives.
            expanded = set()
            for depth in range(5):
                nested = [p for p in staging.rglob('*') if p.suffix.lower() in ('.mcpack', '.mcaddon') and p not in expanded]
                if not nested:
                    break
                if depth == 4:
                    raise RuntimeError('Content archives are nested too deeply.')
                for path in nested:
                    expanded.add(path)
                    target = path.parent / ('.unpacked-' + uuid.uuid4().hex)
                    target.mkdir()
                    safe_extract(path, target, budget)
            plans = []
            claimed = []
            for path in sorted(staging.rglob('manifest.json'), key=lambda p: len(p.parts)):
                folder = path.parent
                if any(folder.is_relative_to(parent) for parent in claimed):
                    continue
                manifest = json.loads(path.read_text(encoding='utf-8-sig'))
                if not isinstance(manifest, dict) or not manifest.get('header') or not manifest.get('modules'):
                    raise RuntimeError('A pack has an invalid manifest.')
                name = manifest['header'].get('name', source.stem)
                plans.append((folder, pack_type(manifest), name))
                claimed.append(folder)
            if not plans:
                raise RuntimeError('No Minecraft pack manifest was found.')
        destinations = []
        # Validate all roots before publishing any part of an addon.
        for folder, subfolder, name in plans:
            list(regular_tree(folder))
            target_root = content_destination(prefix, subfolder)
            target_root.mkdir(parents=True, exist_ok=True)
            destination = target_root / (safe_name(name) + '-' + uuid.uuid4().hex[:12])
            destinations.append((folder, destination))
        try:
            for folder, destination in destinations:
                folder.rename(destination)
                committed.append(destination)
        except BaseException:
            # Only newly imported directories are rolled back; existing data is untouched.
            for i, destination in enumerate(committed):
                destination.rename(Path(temporary) / ('rollback-' + str(i)))
            raise
    return [str(path) for path in committed]
