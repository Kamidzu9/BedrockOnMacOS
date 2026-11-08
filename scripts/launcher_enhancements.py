"""Opt-in client loader, shader overlays, and reversible RTX pack tuning.

Game modifications live per profile/runtime/build. Plaintext PE editing occurs
only in wine-handoff's verified RAM disk; licensed game files remain intact.
"""
import hashlib
import json
import math
import os
import re
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import tempfile
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import uuid
import zipfile

from launcher_profiles import atomic_json
from launcher_paths import ROOT
from launcher_content import installed_packs
from launcher_versions import game_version, manifest_version, receipt_matches

IDS = ('levilamina', 'betterrtx', 'vanillartx-tuner')
MATERIALS = ('RTXStub.material.bin', 'RTXPostFX.Tonemapping.material.bin', 'RTXPostFX.Bloom.material.bin')
MAX_BYTES = 256 * 1024 * 1024
LEVI_VERSION = '26.60.5'
# Official client tooth.json dependency set, pinned to its supported game line.
LEVI_PACKAGES = [('LeviLamina', LEVI_VERSION, 'client'), ('PreLoader', '1.16.8', ''),
                 ('PeEditor', '3.9.0', ''), ('CrashLogger', '1.4.0', ''),
                 ('levilamina-loc', '1.7.0', ''), ('bedrock-runtime-data', '26.60.5-client.12', '')]


def local(root, relative):
    root = Path(root).absolute()
    relative = PurePosixPath(str(relative))
    if relative.is_absolute() or not relative.parts or any(x in ('..', '') or '\\' in x or ':' in x for x in relative.parts):
        raise RuntimeError('Invalid enhancement file path.')
    path = root.joinpath(*relative.parts)
    current = path
    while current != root.parent:
        if current.is_symlink():
            raise RuntimeError('Enhancement files must not follow symbolic links.')
        current = current.parent
    return path


def base(prefix, game):
    key = hashlib.sha256(str(Path(game).resolve()).encode()).hexdigest()[:24]
    return local(prefix, '.blockintosh-enhancements/' + key)


def root_for(prefix, game, identifier):
    if identifier not in IDS:
        raise RuntimeError('Unknown optional enhancement.')
    if identifier == 'vanillartx-tuner':
        return local(prefix, '.blockintosh-enhancements/pack-tuner')
    return local(base(prefix, game), identifier)


def read_json(path):
    return json.loads(Path(path).read_text())


def status(prefix, game, version):
    result = []
    for identifier in IDS:
        root = root_for(prefix, game, identifier)
        receipt = root / 'receipt.json'
        record = read_json(receipt) if receipt.is_file() and not receipt.is_symlink() else {}
        reason = None
        if identifier == 'levilamina' and not version.startswith('1.26.60.'):
            reason = 'This loader supports Minecraft 1.26.60 Release. Select that build to install it.'
        if record and identifier != 'vanillartx-tuner' and not receipt_matches(record, game, version):
            reason = 'This build changed. Remove this enhancement and install it again for the new version.'
        result.append({'id': identifier, 'installed': bool(record), 'version': record.get('version'),
                       'detail': reason, 'canInstall': reason is None})
    packs = [{'id': p['id'], 'name': p['name']} for p in installed_packs(prefix)
             if p['kind'] in ('resource_packs', 'development_resource_packs') and not p.get('linked')]
    return {'items': result, 'packs': packs}


def fetch(url, limit=MAX_BYTES):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.hostname not in (
            'github.com', 'api.github.com', 'raw.githubusercontent.com'):
        raise RuntimeError('Invalid official enhancement download URL.')
    try:
        with urlopen(Request(url, headers={'User-Agent': 'Blockintosh-enhancements'}), timeout=45) as response:
            data = response.read(limit + 1)
        if len(data) > limit:
            raise RuntimeError('The enhancement download is too large.')
        return data
    except HTTPError as error:
        raise RuntimeError(f'Could not download {Path(parsed.path).name} from {parsed.hostname} (HTTP {error.code}). Retry the installation.') from error
    except (OSError, URLError) as error:
        raise RuntimeError(f'Could not download {Path(parsed.path).name} from {parsed.hostname}. Check your connection and retry.') from error


def zip_files(data):
    from io import BytesIO
    files, total, seen = {}, 0, set()
    with zipfile.ZipFile(BytesIO(data)) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            path = PurePosixPath(entry.filename)
            if (path.is_absolute() or '..' in path.parts or '\\' in entry.filename or ':' in entry.filename or
                    stat.S_ISLNK(entry.external_attr >> 16)):
                raise RuntimeError('The archive contains an unsafe file path.')
            total += entry.file_size
            if total > MAX_BYTES or len(files) >= 10000 or entry.filename.casefold() in seen:
                raise RuntimeError('The archive is too large or contains duplicate file names.')
            seen.add(entry.filename.casefold())
            files[entry.filename] = archive.read(entry)
    return files


def write_files(root, files):
    for name, data in files.items():
        path = local(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def release_checksum(url, entry, package):
    # GitHub did not backfill asset.digest for older releases. Keep the hash
    # published by the author in the lock file instead of skipping verification.
    pins = read_json(ROOT / 'sources.lock.json').get('levilamina_client_downloads', {})
    pinned = pins.get(url, {}).get('sha256')
    api_digest = entry.get('digest')
    upstream = api_digest[7:] if isinstance(api_digest, str) and re.fullmatch(r'sha256:[0-9a-fA-F]{64}', api_digest) else None
    if pinned is not None and not re.fullmatch(r'[0-9a-fA-F]{64}', pinned):
        raise RuntimeError('Invalid pinned checksum for ' + package + '. Update Blockintosh.')
    if pinned and upstream and pinned.lower() != upstream.lower():
        raise RuntimeError('The published ' + package + ' checksum changed. Update Blockintosh before installing it.')
    expected = pinned or upstream
    if not expected:
        raise RuntimeError('No verified checksum is available for ' + package + '. Update Blockintosh before installing it.')
    return expected.lower()


def levi_payload(destination):
    for package, version, label in LEVI_PACKAGES:
        print('Downloading ' + package + ' ' + version, flush=True)
        repo = 'LiteLDev/' + package
        manifest = json.loads(fetch('https://raw.githubusercontent.com/' + repo + '/v' + version + '/tooth.json', 1024 * 1024))
        variant = next((v for v in manifest.get('variants', []) if v.get('platform') == 'win-x64' and v.get('label', '') == label), None)
        if variant is None:
            raise RuntimeError('The ' + package + ' release has no matching Windows x64 client variant.')
        for asset in variant['assets']:
            if asset['type'] == 'self':
                # Language files are optional at runtime. Fetch the tagged source
                # archive and apply its explicit lang/ placement below.
                release_files = zip_files(fetch('https://github.com/' + repo + '/archive/refs/tags/v' + version + '.zip'))
                prefix = next(iter(release_files)).split('/')[0] + '/'
                release_files = {k[len(prefix):]: v for k, v in release_files.items()}
            else:
                url = asset['urls'][0].replace('{{tooth}}', 'github.com/' + repo).replace('{{version}}', version)
                pins = read_json(ROOT / 'sources.lock.json').get('levilamina_client_downloads', {})
                if url in pins:
                    expected = release_checksum(url, {}, package)
                else:
                    release = json.loads(fetch('https://api.github.com/repos/' + repo + '/releases/tags/v' + version, 2 * 1024 * 1024))
                    entry = next((a for a in release.get('assets', []) if a.get('browser_download_url') == url), None)
                    if entry is None:
                        raise RuntimeError('The ' + package + ' release does not contain ' + Path(urlsplit(url).path).name + '.')
                    expected = release_checksum(url, entry, package)
                data = fetch(url)
                if hashlib.sha256(data).hexdigest() != expected:
                    raise RuntimeError('The ' + package + ' release failed its SHA-256 check.')
                release_files = zip_files(data)
            for placement in asset['placements']:
                source, target = placement['src'].rstrip('/'), placement['dest'].rstrip('/')
                selected = {target: release_files[source]} if placement['type'] == 'file' else {
                    target + '/' + k[len(source) + 1:]: v for k, v in release_files.items() if k.startswith(source + '/')}
                if not selected:
                    raise RuntimeError('Missing client files in the ' + package + ' release.')
                write_files(destination, selected)
    # Scripts from tooth.json are deliberately not executed on encrypted game files.
    for relative in ('PreLoader.dll', 'PeEditor.exe', 'mods/LeviLamina/manifest.json', 'bedrock_runtime_data'):
        if not local(destination, relative).is_file():
            raise RuntimeError('The LeviLamina client dependency set is incomplete: ' + relative)


def install(prefix, game, version, identifier, source=None):
    current = root_for(prefix, game, identifier)
    if current.exists():
        raise RuntimeError('Remove the existing enhancement before installing another version.')
    if identifier == 'levilamina' and not version.startswith('1.26.60.'):
        raise RuntimeError('LeviLamina ' + LEVI_VERSION + ' requires Minecraft 1.26.60 Release.')
    current.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.install-', dir=current.parent) as folder:
        stage = Path(folder) / identifier
        stage.mkdir()
        if identifier == 'levilamina':
            levi_payload(stage / 'payload')
        elif identifier == 'betterrtx':
            if source is None or Path(source).stat().st_size > MAX_BYTES:
                raise RuntimeError('Choose a BetterRTX .rtpack preset from bedrock.graphics.')
            files = zip_files(Path(source).read_bytes())
            materials = {PurePosixPath(name).name: data for name, data in files.items() if PurePosixPath(name).name in MATERIALS}
            if set(materials) != set(MATERIALS) or any(not data for data in materials.values()):
                raise RuntimeError('This preset must contain all three BetterRTX material files.')
            write_files(stage / 'payload', materials)
        atomic_json(stage / 'receipt.json', {'version': LEVI_VERSION if identifier == 'levilamina' else version,
                                            'gameVersion': version, 'packageVersion': manifest_version(game)})
        stage.rename(current)
    print('Installed optional enhancement: ' + identifier, flush=True)


def remove(prefix, game, identifier):
    root = root_for(prefix, game, identifier)
    if identifier == 'vanillartx-tuner':
        restore_tuning(prefix, root)
    if identifier == 'levilamina' and root.exists():
        # Client mods supplied by the player are user data, not disposable
        # loader components. Keep them and their configuration on uninstall.
        mods = root / 'payload/mods'
        custom = [p for p in mods.iterdir() if p.name != 'LeviLamina'] if mods.is_dir() else []
        configuration = root / 'config'
        if custom or configuration.is_dir():
            retained = local(prefix, '.blockintosh-enhancement-backups/' + str(uuid.uuid4()))
            retained.mkdir(parents=True)
            for source in custom + ([configuration] if configuration.is_dir() else []):
                target = retained / ('config' if source == configuration else 'mods/' + source.name)
                target.parent.mkdir(parents=True, exist_ok=True)
                if source.is_dir():
                    shutil.copytree(source, target, symlinks=True)
                else:
                    shutil.copy2(source, target, follow_symlinks=False)
            print('Kept client mods and configuration at: ' + str(retained), flush=True)
    if root.exists():
        shutil.rmtree(root)
    print('Removed optional enhancement: ' + identifier, flush=True)


def overlay_file(stage, relative, source, *, linked=False):
    """Break only RAM-disk asset links along an overlay's path."""
    parts = PurePosixPath(relative).parts
    parent = Path(stage)
    for part in parts[:-1]:
        child = parent / part
        if child.is_symlink():
            original = child.resolve()
            child.unlink()
            child.mkdir()
            for item in original.iterdir():
                (child / item.name).symlink_to(item, target_is_directory=item.is_dir())
        else:
            child.mkdir(exist_ok=True)
        parent = child
    target = parent / parts[-1]
    if target.is_symlink():
        target.unlink()
    if linked:
        target.symlink_to(source)
    else:
        shutil.copy2(source, target)


def prepare_launch(prefix, game, stage, wine, env):
    for identifier in ('betterrtx', 'levilamina'):
        root = root_for(prefix, game, identifier)
        if not (root / 'receipt.json').is_file():
            continue
        raw = manifest_version(game)
        if raw is None or not receipt_matches(read_json(root / 'receipt.json'), game, game_version(raw)):
            raise RuntimeError('This build changed. Reinstall its enhancements in Add-ons → Enhancements.')
        payload = root / 'payload'
        if identifier == 'betterrtx':
            for name in MATERIALS:
                if not (Path(game) / 'data/renderer/materials' / name).is_file():
                    raise RuntimeError('BetterRTX is incompatible with this build’s materials. Remove it in Add-ons → Enhancements.')
                overlay_file(stage, 'data/renderer/materials/' + name, local(payload, name))
        else:
            # LeviLamina rewrites the manifest's display name at startup.
            # Asset links must never let it edit the shared downloaded build.
            for metadata in Path(game).iterdir():
                if metadata.name.casefold() in ('appxmanifest.xml', 'microsoftgame.config') and metadata.is_file():
                    overlay_file(stage, metadata.name, metadata)
            for source in payload.rglob('*'):
                if source.is_symlink():
                    raise RuntimeError('LeviLamina files must not be linked.')
                if source.is_file():
                    # Public loader/dependency files stay in the profile. Only
                    # licensed images and patch scratch need RAM storage.
                    overlay_file(stage, source.relative_to(payload).as_posix(), source, linked=True)
            configuration = local(root, 'config')
            configuration.mkdir(exist_ok=True)
            config_stage = Path(stage) / 'config'
            if config_stage.exists() or config_stage.is_symlink():
                raise RuntimeError('This build already has a config folder; the client loader did not replace it.')
            config_stage.symlink_to(configuration, target_is_directory=True)
            # The main image is now a real, decrypted file on the verified RAM
            # disk. PeEditor creates its .bak here too; nothing is persisted.
            image = Path(stage) / 'Minecraft.Windows.exe'
            if image.is_symlink():
                raise RuntimeError('LeviLamina requires the licensed main image on the RAM disk.')
            if shutil.disk_usage(stage).free < image.stat().st_size + 16 * 1024 * 1024:
                raise RuntimeError('The temporary RAM disk needs more space to prepare LeviLamina. Restart the launcher and try again.')
            subprocess.run([str(wine), str(Path(stage) / 'PeEditor.exe'), '-mb', '--exe',
                            'Minecraft.Windows.exe', '--inplace'], cwd=stage, env=env, check=True, timeout=60)
            (Path(stage) / 'Minecraft.Windows.exe.bak').unlink(missing_ok=True)
            print('LeviLamina client prepared on the RAM disk.', flush=True)


def tune(prefix, game, pack_id, fog=1.0, emissivity=1.0, roughness=1.0):
    from launcher_rtx_tuner import tuned_files
    root = root_for(prefix, game, 'vanillartx-tuner')
    if not (root / 'receipt.json').is_file():
        raise RuntimeError('Install the optional Vanilla RTX tuning controls first.')
    if any(not math.isfinite(value) or not 0 <= value <= 4 for value in (fog, emissivity, roughness)):
        raise RuntimeError('Tuning multipliers must be between 0 and 4.')
    packs = installed_packs(prefix)
    pack = next((p for p in packs if p['id'] == pack_id and p['kind'] in ('resource_packs', 'development_resource_packs') and not p.get('linked')), None)
    if pack is None:
        raise RuntimeError('Select an installed resource pack in this profile.')
    path = Path(pack['path'])
    backup = local(root, 'backups/' + hashlib.sha256(str(path).encode()).hexdigest()[:24])
    backup.mkdir(parents=True, exist_ok=True)
    previous = backup / 'pack.json'
    if previous.is_file():
        identity = read_json(previous)
        if identity.get('uuid') != pack['uuid'] or identity.get('version') != pack.get('version'):
            raise RuntimeError('This resource pack changed. Remove and reinstall the tuner before tuning its new version.')
    # Track the actual pack identity and path, rather than a user-supplied path.
    atomic_json(backup / 'pack.json', {'id': pack_id, 'path': str(path), 'uuid': pack['uuid'], 'version': pack.get('version')})
    updates = tuned_files(path, backup / 'original', fog, emissivity, roughness)
    if not updates:
        raise RuntimeError('This pack has no supported fog or MER texture settings to tune.')
    originals = {name: local(path, name).read_bytes() for name in updates}
    try:
        for name, data in originals.items():
            original = local(backup / 'original', name)
            if not original.exists():
                original.parent.mkdir(parents=True, exist_ok=True)
                original.write_bytes(data)
        write_files(path, updates)
    except BaseException:
        write_files(path, originals)
        raise
    print('Tuned ' + pack['name'] + '. Original files are backed up; repeated passes use those originals.', flush=True)


def restore_tuning(prefix, root):
    packs = installed_packs(prefix)
    for record in (root / 'backups').glob('*/pack.json'):
        info = read_json(record)
        pack = next((p for p in packs if p['id'] == info['id'] and p['path'] == info['path'] and p['uuid'] == info['uuid']
                     and p.get('version') == info.get('version') and not p.get('linked')), None)
        if pack is None:
            retained = local(prefix, '.blockintosh-enhancement-backups/' + str(uuid.uuid4()))
            retained.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(record.parent, retained, symlinks=True)
            print('A tuned pack changed or was removed. Kept its originals at: ' + str(retained), flush=True)
            continue
        originals = record.parent / 'original'
        for source in originals.rglob('*'):
            if source.is_file():
                target = local(pack['path'], source.relative_to(originals).as_posix())
                if source.is_symlink():
                    raise RuntimeError('Tuner backups must not be symbolic links.')
                shutil.copy2(source, target)
