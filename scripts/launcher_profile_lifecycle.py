"""Data-only profile archives and reversible local profile removal.

The service holds operation.lock and checks Minecraft is closed. Wine prefixes
are stopped before reading saves; portable archives exclude registry hives,
Keychain credentials, Xbox caches and runtime binaries.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
import stat
import uuid
import zipfile

import launcher_profiles as profiles
import launcher_accounts as accounts
from launcher_content import safe_extract
import launcher_content as content
import launcher_display as display
import launcher_graphics as graphics
import launcher_video as video
import launcher_presence as presence

EXTENSION = '.bomprofile'
# Launcher-wide state a reset clears. Profile folders, their Wine prefixes
# (worlds and add-ons), DATA/backups and removed-profiles are never touched.
RESET_DATA = ('launcher-settings.json', 'account-selection.json', 'accounts',
              'game-sessions', 'world-activity', 'logs')


def local_folder(path, boundary):
    path, boundary = Path(path), Path(boundary).absolute()
    if not path.absolute().is_relative_to(boundary):
        raise RuntimeError('Profile storage is outside its managed directory.')
    current = path
    while current != boundary.parent:
        if current.is_symlink():
            raise RuntimeError('Profile storage must not contain symbolic links.')
        current = current.parent
    return path


def managed_folder(identifier):
    record = profiles.find_profile(identifier)
    if not record['managed']:
        raise RuntimeError('Default cannot be removed; archive its Minecraft data instead.')
    return local_folder(profiles.DATA / 'profiles' / identifier, profiles.DATA)


def stop_profile(record):
    import launcher_xbox as xbox
    for engine, path in record['prefixes'].items():
        # Also scrub stale handoff credentials before retaining a local prefix.
        xbox.clear_registry(Path(path), engine)


def data_roots(record):
    for engine, prefix in record['prefixes'].items():
        prefix = Path(prefix)
        if prefix.is_symlink():
            raise RuntimeError('Profile prefixes must not be symbolic links.')
        for root in sorted(prefix.glob('drive_c/users/*/AppData/Roaming/Minecraft Bedrock/Users/*/games/com.mojang')):
            local_folder(root, prefix)
            if root.is_dir():
                wine_user = root.parents[6].name
                account = root.parents[1].name
                if account != 'Shared' and not (account.isascii() and account.isdigit()):
                    raise RuntimeError('Unrecognized Minecraft account directory: ' + account)
                yield root, Path('data') / engine / wine_user / account


def archive_profile(identifier, destination, *, prefix_override=None, engine=None):
    record = profiles.find_profile(identifier)
    if prefix_override is not None:
        if record['managed'] or engine not in profiles.ENGINES:
            raise RuntimeError('Only Default can use an explicit experimental prefix.')
        record = {**record, 'prefixes': {engine: str(Path(prefix_override).expanduser().resolve())}}
    if record['managed']:
        managed_folder(identifier)
        for path in record['prefixes'].values():
            local_folder(path, profiles.DATA)
    destination = Path(destination).expanduser().absolute()
    if destination.suffix.lower() != EXTENSION:
        raise RuntimeError('Choose a .bomprofile destination.')
    if destination.exists() or destination.is_symlink():
        raise RuntimeError('Choose a new filename; profile archives are never overwritten.')
    for prefix in record['prefixes'].values():
        if destination.resolve().is_relative_to(Path(prefix).resolve()):
            raise RuntimeError('Save the archive outside the live profile prefixes.')
    stop_profile(record)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.profile-export-', dir=destination.parent)
    os.close(fd)
    staged = Path(temporary)
    try:
        with zipfile.ZipFile(staged, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('profile.json', json.dumps({'format': 'BedrockOnMacOS-profile', 'version': 1,
                'name': record['name'], 'graphicsBackend': graphics.read_backend(identifier),
                'xboxPresence': presence.enabled(identifier), 'highDPI': display.enabled(identifier),
                'metal3Fallback': graphics.read_settings(identifier).get('metal3Fallback'),
                'videoSettings': video.preferences(identifier),
                'createdAt': datetime.now(timezone.utc).isoformat()}))
            count, size = 1, 0
            for folder, relative in data_roots(record):
                # Explicit directory entries preserve even empty world DBs and
                # pack folders. Prefix junctions are outside these data roots.
                for root, dirs, files in os.walk(folder, followlinks=False):
                    paths = [Path(root)] + [Path(root) / name for name in files]
                    if any((Path(root) / name).is_symlink() for name in dirs):
                        raise RuntimeError('Profile data contains a symbolic link.')
                    for path in paths:
                        mode = path.lstat().st_mode
                        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                            raise RuntimeError('Profile data contains a link or non-regular file.')
                        count += 1
                        size += path.stat().st_size if path.is_file() else 0
                        if count > content.MAX_ARCHIVE_ENTRIES or size > content.MAX_ARCHIVE_BYTES:
                            raise RuntimeError('This profile exceeds the archive restore size limit.')
                        archive.write(path, (relative / path.relative_to(folder)).as_posix())
        with zipfile.ZipFile(staged) as archive:
            content.validate_entries(archive, {'count': 0, 'bytes': 0})
            if archive.testzip() is not None:
                raise RuntimeError('Profile archive verification failed.')
        os.link(staged, destination)
    finally:
        staged.unlink(missing_ok=True)
    return str(destination)


def restore_profile(source, name=None):
    source = Path(source).expanduser().resolve()
    if source.suffix.lower() != EXTENSION or not zipfile.is_zipfile(source):
        raise RuntimeError('Choose a BedrockOnMacOS .bomprofile archive.')
    parent = profiles.DATA / 'profiles'
    local_folder(parent, profiles.DATA)
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    identifier = str(uuid.uuid4())
    destination = parent / identifier
    with tempfile.TemporaryDirectory(prefix='.profile-restore-', dir=parent) as temporary:
        staging = Path(temporary)
        payload = staging / 'payload'
        payload.mkdir()
        safe_extract(source, payload, {'count': 0, 'bytes': 0})
        manifest_path = payload / 'profile.json'
        if not manifest_path.is_file() or manifest_path.stat().st_size > 16_384:
            raise RuntimeError('The profile archive has no valid manifest.')
        manifest = json.loads(manifest_path.read_text())
        if (not isinstance(manifest, dict) or manifest.get('format') != 'BedrockOnMacOS-profile'
                or manifest.get('version') != 1):
            raise RuntimeError('Unsupported profile archive format.')
        requested_name = name if name is not None else manifest.get('name')
        if not isinstance(requested_name, str):
            raise RuntimeError('The profile archive has no valid name.')
        restored_name = profiles.profile_name(requested_name)
        high_dpi = manifest.get('highDPI', False)
        if not isinstance(high_dpi, bool):
            raise RuntimeError('The archive contains an invalid HiDPI setting.')
        metal3 = manifest.get('metal3Fallback')
        if metal3 is not None and not isinstance(metal3, bool):
            raise RuntimeError('The archive contains an invalid Metal 3 fallback setting.')
        frame_pacing = video.validate_preferences(manifest.get('videoSettings', {}))
        backend = manifest.get('graphicsBackend', graphics.DEFAULT)
        if backend in graphics.RETIRED_BACKENDS:
            backend = graphics.DEFAULT
        if backend not in graphics.BACKENDS:
            raise RuntimeError('The archive contains an unknown graphics backend.')
        # Accept legacy archives, but never restore an app-wide preference.
        compatibility = manifest.get('previewRuntimeCompatibility', False)
        if not isinstance(compatibility, bool):
            raise RuntimeError('The archive contains an invalid Preview compatibility setting.')
        online_presence = manifest.get('xboxPresence', True)
        if not isinstance(online_presence, bool):
            raise RuntimeError('The archive contains an invalid Xbox presence setting.')
        # Validate every payload path before publishing a profile. Only the
        # account-aware com.mojang roots have a destination in a new prefix.
        output = staging / 'profile'
        output.mkdir(mode=0o700)
        paths = sorted(payload.rglob('*'), key=lambda p: (len(p.parts), p.as_posix()))
        for path in paths:
            parts = path.relative_to(payload).parts
            if parts == ('profile.json',):
                continue
            # Container directories carry no payload and are not published.
            if path.is_dir() and len(parts) < 4:
                continue
            if (len(parts) < 4 or path.is_file() and len(parts) < 5 or parts[0] != 'data' or parts[1] not in profiles.ENGINES
                    or parts[2].casefold() in ('public', 'default', 'default user')
                    or not (parts[3] == 'Shared' or parts[3].isascii() and parts[3].isdigit())):
                raise RuntimeError('The archive contains unsupported profile data.')
            engine, wine_user, account = parts[1:4]
            target = output / 'prefixes' / engine / 'drive_c/users' / wine_user / 'AppData/Roaming/Minecraft Bedrock/Users' / account / 'games/com.mojang'
            target = target.joinpath(*parts[4:])
            if path.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                path.rename(target)
        profiles.atomic_json(output / 'profile.json', {'id': identifier, 'name': restored_name})
        profiles.atomic_json(output / 'launch-settings.json', {'graphicsBackend': backend,
            'xboxPresence': online_presence, 'highDPI': high_dpi, 'videoSettings': frame_pacing,
            **({'metal3Fallback': metal3} if metal3 is not None else {})})
        # Never import credential references or silently inherit the selected
        # account. Save Offline before publication; roll it back on failure.
        previous = accounts.state()
        updated = json.loads(json.dumps(previous))
        updated['profiles'][identifier] = 'offline'
        updated.setdefault('storeProfiles', {})[identifier] = identifier
        accounts.save(updated)
        try:
            output.rename(destination)
        except BaseException:
            accounts.save(previous)
            raise
    return profiles.find_profile(identifier)


def removed_profiles():
    output = []
    parent = local_folder(profiles.DATA / 'removed-profiles', profiles.DATA)
    for path in sorted(parent.glob('*/profile.json')):
        try:
            local_folder(path, profiles.DATA)
            value = json.loads(path.read_text())
            identifier = path.parent.name
            if str(uuid.UUID(identifier)) != identifier or value['id'] != identifier:
                continue
            output.append({'id': identifier, 'name': profiles.profile_name(value['name'])})
        except (OSError, ValueError, TypeError, KeyError, RuntimeError):
            continue
    return output


def remove_profile(identifier):
    source = managed_folder(identifier)
    destination = local_folder(profiles.DATA / 'removed-profiles' / identifier, profiles.DATA)
    if destination.exists():
        raise RuntimeError('A removed copy of this profile already exists. Recover it first.')
    # Persist discovered legacy account references before taking the profile
    # out of discovery; Keychain services and global accounts stay untouched.
    accounts.save(accounts.state())
    record = profiles.find_profile(identifier)
    for path in record['prefixes'].values():
        local_folder(path, profiles.DATA)
    stop_profile(record)
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    source.rename(destination)
    return {'id': identifier, 'name': record['name']}


def recover_profile(identifier):
    if not any(p['id'] == identifier for p in removed_profiles()):
        raise RuntimeError('The removed profile was not found.')
    source = local_folder(profiles.DATA / 'removed-profiles' / identifier, profiles.DATA)
    destination = local_folder(profiles.DATA / 'profiles' / identifier, profiles.DATA)
    if destination.exists() or destination.is_symlink():
        raise RuntimeError('This profile already exists; recovery will not overwrite it.')
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    source.rename(destination)
    return profiles.find_profile(identifier)


def repair_backup(identifier, *, prefix_override=None, engine=None):
    destination = profiles.DATA / 'backups' / identifier / ('before-runtime-repair-' + str(uuid.uuid4()) + EXTENSION)
    return archive_profile(identifier, destination, prefix_override=prefix_override, engine=engine)


def reset_launcher():
    """Clear launcher settings and every saved credential, keeping player data.

    Worlds, add-ons and world backups live in the profile prefixes and in
    DATA/backups, so this removes neither. Each saved Xbox identity is signed
    out (Keychain entry, pre-auth cache and prefix refresh tokens), the saved
    Microsoft Store credentials are deleted per namespace, and per-profile and
    app-wide preference files are removed so defaults apply on the next launch.
    """
    import launcher_xbox as xbox
    value = accounts.state()
    records = profiles.profiles()
    # Collect credential namespaces before sign-out rewrites the selection.
    scopes = {record['id'] for record in records}
    scopes.update(account['storeScope'] for account in value['accounts'])
    scopes.update(value.get('storeProfiles', {}).values())
    if value.get('storeGlobal'):
        scopes.add(value['storeGlobal'])
    signed_out = []
    for account in list(value['accounts']):
        xbox.sign_out(account['id'])
        signed_out.append(account['id'])
    cleared = sorted(scope for scope in scopes if accounts.store_forget(scope))
    for record in records:
        stop_profile(record)  # Scrub any refresh token left in a prefix registry.
        local_folder(graphics.settings_path(record['id']), profiles.DATA).unlink(missing_ok=True)
    for name in RESET_DATA:
        target = local_folder(profiles.DATA / name, profiles.DATA)
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink(missing_ok=True)
    return {'accounts': signed_out, 'storeScopes': cleared,
            'profiles': [record['name'] for record in records]}
