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
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import uuid
import zipfile

from launcher_profiles import atomic_json
from launcher_paths import ROOT
from launcher_content import content_roots, installed_packs, read_pack_manifest, worlds
from launcher_versions import game_version, manifest_version, receipt_matches
import launcher_levilamina as levilamina

IDS = ('levilamina', 'betterrtx', 'vanillartx-tuner')
MATERIALS = ('RTXStub.material.bin', 'RTXPostFX.Tonemapping.material.bin', 'RTXPostFX.Bloom.material.bin')
MAX_BYTES = 256 * 1024 * 1024
# LeviLamina's releases, the Minecraft build each supports and their dependencies: launcher_levilamina's index.
# A tooth.json or lip.toml asset placement never runs the manifest's scripts on the encrypted game files.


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


LEGACY = '.blockintosh-enhancements'
# development keeps one probe prefix per runtime, all of them the default profile's
DEV_PREFIXES = ('minecraft-probe-prefix', 'minecraft-metalsharp-probe-prefix', 'minecraft-fex-probe-prefix',
                'minecraft-10-probe-prefix')


def shared_store(prefix):
    """The profile's own enhancements folder, which its FEX and Rosetta runtimes share, and the profile's runtime
    prefixes; None for other prefixes."""
    import launcher_profiles as profiles
    from launcher_shared_content import context
    # the prefix as the profile records spell it, also when it reaches here resolved (/private/var for /var)
    data = Path(profiles.DATA).absolute()
    candidates = [prefix]
    try:
        candidates.append(data / prefix.resolve().relative_to(data.resolve()))
    except (OSError, ValueError):
        pass
    for candidate in candidates:
        try:
            scope = context(candidate)
        except RuntimeError:
            scope = None
        if scope is not None:
            prefixes = scope[0] / 'prefixes'
            runtimes = sorted(prefixes.iterdir()) if prefixes.is_dir() and not prefixes.is_symlink() else []
            return scope[0] / 'enhancements', [p for p in runtimes if p.is_dir() and not p.is_symlink()]
    from launcher_paths import ARTIFACTS
    if prefix.parent == Path(ARTIFACTS).absolute() and prefix.name in DEV_PREFIXES:
        return prefix.parent / 'default-enhancements', [prefix.parent / name for name in DEV_PREFIXES]
    return None


def adopt(legacy, shared):
    """Move a runtime's own enhancements into the profile's shared folder. One the shared folder already has for the
    same build stays in the runtime, set aside under another name, never deleted."""
    if legacy.is_symlink() or not legacy.is_dir():
        return
    shared.mkdir(parents=True, exist_ok=True)
    for build in sorted(legacy.iterdir()):
        target = shared / build.name
        try:
            if build.is_symlink():
                continue
            if not target.exists():
                shutil.move(str(build), str(target))
            elif build.is_dir() and target.is_dir():
                for item in sorted(build.iterdir()):
                    if not item.is_symlink() and not (target / item.name).exists():
                        shutil.move(str(item), str(target / item.name))
                if not any(build.iterdir()):
                    build.rmdir()
        except FileNotFoundError:
            continue  # another launcher process moved it first
    try:
        if any(legacy.iterdir()):
            legacy.rename(legacy.with_name(LEGACY + '.set-aside-' + str(time.time_ns())))
        else:
            legacy.rmdir()
    except FileNotFoundError:
        pass


def store(prefix):
    """Where a profile's enhancements live. One install serves both of its runtimes: LeviLamina, its mods, BetterRTX
    and the RTX tuner are Windows content keyed by the Minecraft build, the same on FEX and Rosetta."""
    prefix = Path(prefix).absolute()
    scope = shared_store(prefix)
    if scope is None:
        return prefix / LEGACY
    shared, prefixes = scope
    # what any of the profile's runtimes installed before, this one first
    for runtime in [prefix] + [p for p in prefixes if p != prefix]:
        adopt(runtime / LEGACY, shared)
    return shared


def base(prefix, game):
    key = hashlib.sha256(str(Path(game).resolve()).encode()).hexdigest()[:24]
    return local(store(prefix), key)


def root_for(prefix, game, identifier):
    if identifier not in IDS:
        raise RuntimeError('Unknown optional enhancement.')
    if identifier == 'vanillartx-tuner':
        return local(store(prefix), 'pack-tuner')
    return local(base(prefix, game), identifier)


def read_json(path):
    return json.loads(Path(path).read_text())


# an installed enhancement left out of launches until it is enabled again (its files stay installed)
DISABLED = 'disabled'


def installed_on(prefix, identifier):
    """The Minecraft versions of this profile's builds that have an enhancement installed (a receipt per build)."""
    versions = []
    for receipt in sorted(store(prefix).glob('*/' + identifier + '/receipt.json')):
        try:
            version = read_json(receipt).get('gameVersion')
        except (OSError, ValueError):
            continue
        if isinstance(version, str) and version not in versions:
            versions.append(version)
    return versions


def set_enabled(prefix, game, identifier, enabled):
    """LeviLamina and BetterRTX: left out of launches while disabled. The tuner, whose changes are in the packs
    themselves: disabled, its packs get their original files back (backups and saved values kept); enabled, each pack
    is tuned again with its saved values."""
    root = root_for(prefix, game, identifier)
    if not (root / 'receipt.json').is_file():
        raise RuntimeError('Install this enhancement first.')
    marker = root / DISABLED
    if enabled:
        marker.unlink(missing_ok=True)
        if identifier == 'vanillartx-tuner':
            for pack, tuning in saved_tuning(prefix, game).items():
                try:
                    tune(prefix, game, pack, tuning['fog'], tuning['emissivity'], tuning['roughness'])
                except RuntimeError as error:
                    print('Could not tune a pack again: ' + str(error), flush=True)
    else:
        if identifier == 'vanillartx-tuner':
            put_back_originals(prefix, root)
        marker.write_text('Left out of launches until enabled in Add-ons → Enhancements.\n')
    print(('Enabled ' if enabled else 'Disabled ') + identifier + ' for this build.', flush=True)


def put_back_originals(prefix, root):
    """The tuned packs' original files back in place; their backups stay, for tuning them again."""
    packs = {p['id']: p for p in tunable_packs(prefix)}
    for record in (root / 'backups').glob('*/pack.json'):
        info = read_json(record)
        pack = packs.get(info.get('id'))
        if pack is None or pack['path'] != info.get('path') or pack['uuid'] != info.get('uuid'):
            print('A tuned pack changed or was removed; its originals stay in the tuner backups.', flush=True)
            continue
        originals = record.parent / 'original'
        for source in originals.rglob('*'):
            if source.is_symlink():
                raise RuntimeError('Tuner backups must not be symbolic links.')
            if source.is_file():
                shutil.copy2(source, local(pack['path'], source.relative_to(originals).as_posix()))


def status(prefix, game, version):
    result = []
    for identifier in IDS:
        root = root_for(prefix, game, identifier)
        receipt = root / 'receipt.json'
        record = read_json(receipt) if receipt.is_file() and not receipt.is_symlink() else {}
        reason = None
        extra = {}
        if identifier == 'levilamina':
            index, _ = levilamina.load_index()
            pick = levilamina.recommended(index, version)
            if pick is None and not record:
                reason = levilamina.unsupported_reason(index, version) + ' Select a supported build to install it.'
            current = record.get('version')
            extra = {'recommended': pick['version'] if pick else None,
                     'loaderGameVersion': record.get('loaderGameVersion'),
                     # a newer compatible release than the installed one
                     'updateAvailable': bool(record and pick and current and
                                             levilamina.version_key(pick['version']) > levilamina.version_key(current))}
        if record and identifier != 'vanillartx-tuner' and not receipt_matches(record, game, version):
            reason = 'This build changed. Remove this enhancement and install it again for the new version.'
        result.append({'id': identifier, 'installed': bool(record), 'version': record.get('version'),
                       'enabled': not (root / DISABLED).exists(), 'preset': record.get('preset'),
                       'detail': reason, 'canInstall': reason is None,
                       # the build to install or select first, where that is why it can't be installed
                       'requiresGame': levilamina.newest_game(index) if identifier == 'levilamina' and reason and not record else None,
                       # the builds of this profile it is installed on, when not on this one
                       'installedOn': installed_on(prefix, identifier) if identifier != 'vanillartx-tuner' and not record else [],
                       **extra})
    saved = saved_tuning(prefix, game)
    packs = [{'id': p['id'], 'name': p['name'], 'tuning': saved.get(p['id'])} for p in tunable_packs(prefix)]
    worlds_with_rtx = rtx_worlds(prefix)
    for world in worlds_with_rtx:
        for pack in world.get('tunablePacks', []):
            pack['tuning'] = saved.get(pack['id'])
    return {'items': result, 'packs': packs, 'rtxWorlds': worlds_with_rtx, 'mods': installed_mods(prefix, game),
            'moddedWorlds': modded_worlds(prefix, game)}


def tunable_packs(prefix):
    """The resource packs the RTX tuner can change: the profile's own, and the ray-traced or PBR packs a world carries
    inside its folder (RTX showcase worlds do), named with their world."""
    packs = [p for p in installed_packs(prefix)
             if p['kind'] in ('resource_packs', 'development_resource_packs') and not p.get('linked')]
    for world in worlds(prefix):
        folder = Path(world['path'])
        if folder.is_symlink():
            continue
        for pack in sorted((folder / 'resource_packs').glob('*')):
            try:
                if pack.is_symlink() or not pack.is_dir():
                    continue
                manifest = read_pack_manifest(pack / 'manifest.json')
                header = manifest.get('header') or {}
                if not {'raytraced', 'pbr'} & set(manifest.get('capabilities') or []):
                    continue
                version = header.get('version', [])
                name = re.sub(r'\u00a7.', '', str(header.get('name') or pack.name)).strip() or pack.name
                packs.append({'id': str(pack), 'path': str(pack), 'kind': 'world_resource_packs', 'linked': False,
                              'name': (name + ' · ' + world['name'])[:200], 'uuid': str(header.get('uuid', '')),
                              'version': '.'.join(map(str, version)) if isinstance(version, list) else str(version)})
            except (OSError, ValueError, RuntimeError, AttributeError, TypeError):
                continue
    return packs


def _raytraced_packs(folder):
    """{uuid: name} of the ray-traced resource packs (manifest capability "raytraced") directly in a folder."""
    found = {}
    for pack in sorted(Path(folder).glob('*')):
        try:
            if not pack.is_dir():
                continue
            manifest = read_pack_manifest(pack / 'manifest.json')
            capabilities = manifest.get('capabilities') or []
            header = manifest.get('header') or {}
            if 'raytraced' in capabilities and header.get('uuid'):
                # without Minecraft's formatting codes (§ and a character)
                found[str(header['uuid']).lower()] = re.sub(r'\u00a7.', '', str(header.get('name') or pack.name)).strip()[:200] or pack.name
        except (OSError, ValueError, RuntimeError, AttributeError, TypeError):
            continue
    return found


def _active_pack_ids(path):
    try:
        entries = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return []
    return [str(entry.get('pack_id', '')).lower() for entry in entries if isinstance(entry, dict)] if isinstance(entries, list) else []


def rtx_worlds(prefix, limit=12):
    """The worlds a ray-tracing enhancement (BetterRTX, the RTX tuner) shows in: those with a ray-traced resource pack
    active, in the world's own pack list (from the profile or carried inside the world) or in the global one, newest
    first, with the world's icon."""
    shared, active_globally = {}, []
    for root in content_roots(prefix):
        for kind in ('resource_packs', 'development_resource_packs'):
            shared.update(_raytraced_packs(root / kind))
        active_globally += _active_pack_ids(root / 'minecraftpe/global_resource_packs.json')
    tunable = tunable_packs(prefix)
    output = []
    for world in worlds(prefix):
        folder = Path(world['path'])
        available = {**shared, **_raytraced_packs(folder / 'resource_packs')}
        active = _active_pack_ids(folder / 'world_resource_packs.json') + active_globally
        names = list(dict.fromkeys(available[pack] for pack in active if pack in available))
        if not names:
            continue
        # the packs the tuner can change for this world: those it carries, and the profile's packs it has active
        carried = str(folder / 'resource_packs') + '/'
        own = [{'id': p['id'], 'name': p['name'].split(' · ')[0] if p['id'].startswith(carried) else p['name'],
                'shared': not p['id'].startswith(carried)}
               for p in tunable if p['id'].startswith(carried) or (p.get('uuid') or '').lower() in active]
        icon = folder / 'world_icon.jpeg'
        output.append({'id': world['id'], 'name': world['name'], 'path': world['path'], 'edition': world['edition'],
                       'modified': world['modified'], 'tunablePacks': own,
                       'packs': names, 'iconPath': str(icon) if icon.is_file() else None})
    output.sort(key=lambda world: world['modified'], reverse=True)
    return output[:limit]


class NotFound(RuntimeError):
    """An official download that does not exist (HTTP 404), such as a manifest a tag does not carry."""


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
        if error.code == 404:
            raise NotFound(f'{Path(parsed.path).name} was not found on {parsed.hostname}.') from error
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


def _pins():
    return read_json(ROOT / 'sources.lock.json').get('levilamina_client_downloads', {})


def _release_for(repo, version, listings):
    """A dependency's GitHub release (its assets and their digests): from a listing already read, else its tag."""
    found = next((r for r in listings.get(repo, []) if str(r.get('tag_name', '')).lstrip('v') == version), None)
    if found is None:
        found = json.loads(fetch('https://api.github.com/repos/' + repo + '/releases/tags/v' + version, 2 * 1024 * 1024))
    return found


def resolve_dependency(repo, spec, listings):
    """A dependency's concrete version: an exact spec as is; a wildcard one ("1.4.*") as the newest full release
    that matches, from the package's GitHub releases."""
    spec = str(spec).strip().lstrip('v')
    if spec and '*' not in spec:
        return spec
    if repo not in listings:
        listings[repo] = levilamina.list_releases(repo, fetch)
    found = [str(r['tag_name']).lstrip('v') for r in listings[repo]
             if not r.get('prerelease') and levilamina.matches_spec(str(r['tag_name']).lstrip('v'), spec)]
    if not found:
        raise RuntimeError('No ' + repo.split('/')[-1] + ' release matches ' + spec + '.')
    return max(found, key=levilamina.version_key)


def levi_plan(release):
    """What installing a LeviLamina release downloads, without downloading it: LeviLamina's client build and each
    client dependency its manifest declares, at a concrete version, with the variant, the URLs and the SHA-256 each
    archive must have. Every URL is a release download of the package's own LiteLDev repository; a checksum comes
    from Blockintosh's pins, else from GitHub's published digest, and an archive with neither is refused."""
    listings, pins, plan = {}, _pins(), []
    packages = [(levilamina.REPO, release['version'], 'client')]
    for key, spec in release.get('dependencies', {}).items():
        repo, label = levilamina.split_dependency(key)
        packages.append((repo, resolve_dependency(repo, spec, listings), label))
    for repo, version, label in packages:
        package = repo.split('/')[-1]
        name, text = levilamina.tag_manifest(repo, 'v' + version, fetch)
        if text is None:
            raise RuntimeError(package + ' ' + version + ' has no package manifest.')
        variant = levilamina.client_variant(levilamina.parse_manifest(name, text), label)
        if variant is None or not variant['assets']:
            raise RuntimeError('The ' + package + ' release has no matching Windows x64 client variant.')
        downloads = []
        for asset in variant['assets']:
            if asset['type'] == 'self':
                # Language files are optional at runtime: the tagged source archive, placed as the manifest says.
                downloads.append({'url': 'https://github.com/' + repo + '/archive/refs/tags/v' + version + '.zip',
                                  'sha256': None, 'self': True, 'placements': asset['placements']})
                continue
            if not asset['urls']:
                raise RuntimeError('The ' + package + ' release lists an asset without a download.')
            url = levilamina.asset_url(asset['urls'][0], repo, version)
            if not url.startswith('https://github.com/' + repo + '/releases/download/'):
                raise RuntimeError('Invalid official enhancement download URL.')
            if url in pins:
                expected = release_checksum(url, {}, package)
            elif repo == levilamina.REPO and (release.get('asset') or {}).get('url') == url and release['asset'].get('sha256'):
                expected = release_checksum(url, {'digest': 'sha256:' + release['asset']['sha256']}, package)
            else:
                entry = next((a for a in _release_for(repo, version, listings).get('assets', [])
                              if a.get('browser_download_url') == url), None)
                if entry is None:
                    raise RuntimeError('The ' + package + ' release does not contain ' + Path(urlsplit(url).path).name + '.')
                expected = release_checksum(url, entry, package)
            downloads.append({'url': url, 'sha256': expected, 'self': False, 'placements': asset['placements']})
        plan.append({'package': package, 'repo': repo, 'version': version, 'label': label, 'manifest': name,
                     'downloads': downloads})
    return plan


def levi_payload(destination, release):
    """LeviLamina's client build and its dependencies, verified and placed as their manifests say. Scripts from
    the manifests are deliberately not executed on encrypted game files. Returns {package: version}."""
    plan = levi_plan(release)
    for item in plan:
        print('Downloading ' + item['package'] + ' ' + item['version'], flush=True)
        for download in item['downloads']:
            data = fetch(download['url'])
            if download['self']:
                release_files = zip_files(data)
                prefix = next(iter(release_files)).split('/')[0] + '/'
                release_files = {k[len(prefix):]: v for k, v in release_files.items()}
            else:
                if hashlib.sha256(data).hexdigest() != download['sha256']:
                    raise RuntimeError('The ' + item['package'] + ' release failed its SHA-256 check.')
                release_files = zip_files(data)
            for placement in download['placements']:
                source, target = placement['src'].rstrip('/'), placement['dest'].rstrip('/')
                kind = placement.get('type') or ('file' if source in release_files else 'dir')
                selected = {target: release_files[source]} if kind == 'file' and source in release_files else {
                    target + '/' + k[len(source) + 1:]: v for k, v in release_files.items() if k.startswith(source + '/')}
                if not selected:
                    raise RuntimeError('Missing client files in the ' + item['package'] + ' release.')
                write_files(destination, selected)
    for relative in ('PreLoader.dll', 'PeEditor.exe', 'mods/LeviLamina/manifest.json', 'bedrock_runtime_data'):
        if not local(destination, relative).is_file():
            raise RuntimeError('The LeviLamina client dependency set is incomplete: ' + relative)
    return {item['package']: item['version'] for item in plan}


def levi_release(version, requested=None):
    """The LeviLamina release to install on a build: the one asked for, else the recommended one. The index on disk
    is used; GitHub is asked only when that has no answer and is more than six hours old (the version picker
    refreshes it before an install)."""
    index, _ = levilamina.load_index()
    try:
        return levilamina.choose(index, version, requested)
    except RuntimeError:
        refreshed, error = levilamina.load_index('auto')
        if error or refreshed.get('fetched') == index.get('fetched'):
            raise
        return levilamina.choose(refreshed, version, requested)


# LeviLamina's own files in an install, replaced when it changes version; everything else in its folder (the
# player's mods, LeviLamina's config, the worlds played with mods) is kept.
LEVI_KEEP = ('payload/mods/LeviLamina/config',)


def _keep_levi_data(current, stage):
    """Copy the player's data from an installed LeviLamina into a newly staged one (copied, so a failed switch
    leaves the installed one whole)."""
    def copy(source, target):
        if target.exists() or source.is_symlink() and not source.exists():
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir() and not source.is_symlink():
            shutil.copytree(source, target, symlinks=True)
        else:
            shutil.copy2(source, target, follow_symlinks=False)
    for item in current.iterdir():
        if item.name not in ('payload', 'receipt.json'):
            copy(item, stage / item.name)
    mods = current / 'payload/mods'
    if mods.is_dir() and not mods.is_symlink():
        for item in mods.iterdir():
            if item.name.casefold() != 'levilamina':
                copy(item, stage / 'payload/mods' / item.name)
    for relative in LEVI_KEEP:
        # the player's settings over any defaults the new release ships
        if (current / relative).exists() and not (current / relative).is_symlink():
            target = stage / relative
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            elif target.exists() or target.is_symlink():
                target.unlink()
            copy(current / relative, target)


def install(prefix, game, version, identifier, source=None, replace=False, loader_version=None):
    """replace: a BetterRTX preset in place of the installed one, or another LeviLamina release in place of the
    installed one (an upgrade or downgrade: the player's mods and settings are kept); the installed one stays until
    the new one is ready, and the enhancement keeps its on or off state. loader_version: the LeviLamina release to
    install, which must support this build; the recommended one when not given."""
    current = root_for(prefix, game, identifier)
    replacing = replace and identifier in ('betterrtx', 'levilamina') and (current / 'receipt.json').is_file()
    if current.exists() and not replacing:
        raise RuntimeError('Remove the existing enhancement before installing another version.')
    release = levi_release(version, loader_version) if identifier == 'levilamina' else None
    current.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.install-', dir=current.parent) as folder:
        stage = Path(folder) / identifier
        stage.mkdir()
        if identifier == 'levilamina':
            print('LeviLamina ' + release['version'] + ' for Minecraft ' + release['gameVersion'], flush=True)
            dependencies = levi_payload(stage / 'payload', release)
        elif identifier == 'betterrtx':
            if source is None or Path(source).stat().st_size > MAX_BYTES:
                raise RuntimeError('Choose a BetterRTX .rtpack preset from bedrock.graphics.')
            files = zip_files(Path(source).read_bytes())
            materials = {PurePosixPath(name).name: data for name, data in files.items() if PurePosixPath(name).name in MATERIALS}
            if set(materials) != set(MATERIALS) or any(not data for data in materials.values()):
                raise RuntimeError('This preset must contain all three BetterRTX material files.')
            write_files(stage / 'payload', materials)
        receipt = {'version': release['version'] if identifier == 'levilamina' else version,
                   'gameVersion': version, 'packageVersion': manifest_version(game)}
        if identifier == 'betterrtx':
            receipt['preset'] = Path(source).stem[:200]
        if identifier == 'levilamina':
            receipt.update(loaderGameVersion=release['gameVersion'],
                           dependencies=dependencies if isinstance(dependencies, dict) else {})
        atomic_json(stage / 'receipt.json', receipt)
        if replacing and identifier == 'levilamina':
            _keep_levi_data(current, stage)
        if replacing:
            if (current / DISABLED).exists():
                (stage / DISABLED).write_text((current / DISABLED).read_text())
            previous = Path(folder) / 'previous'
            current.rename(previous)
            stage.rename(current)
        else:
            stage.rename(current)
    if identifier == 'levilamina':
        print('Installed LeviLamina ' + release['version'] + '.', flush=True)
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
        if not (root / 'receipt.json').is_file() or (root / DISABLED).exists():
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
            mods = payload / 'mods'
            for source in payload.rglob('*'):
                if source.is_symlink():
                    raise RuntimeError('LeviLamina files must not be linked.')
                relative = source.relative_to(payload)
                # an installed mod (not LeviLamina's own folder) is linked as one folder, so what it saves beside itself
                # (Arke's shaderpacks, config.json and logs) stays in the profile instead of the RAM disk
                if source.parent == mods and source.is_dir() and source.name.casefold() != 'levilamina':
                    overlay_file(stage, relative.as_posix(), source, linked=True)
                    continue
                if mods in source.parents and source.relative_to(mods).parts[0].casefold() != 'levilamina':
                    continue
                if source.is_file():
                    # Public loader/dependency files stay in the profile. Only
                    # licensed images and patch scratch need RAM storage.
                    overlay_file(stage, relative.as_posix(), source, linked=True)
            leviconfig = Path(stage) / 'mods/LeviLamina/config/config.json'
            if not (payload / 'mods/LeviLamina/config/config.json').is_file() and not leviconfig.exists():
                # LeviLamina's crash logger in the game's own process: its CrashLogger.exe would start as a second
                # program attached to the game as a debugger, flashing a console window as the game starts. LeviLamina
                # fills in its defaults around this one setting (this RAM-disk copy is rewritten every launch).
                leviconfig.parent.mkdir(parents=True, exist_ok=True)
                leviconfig.write_text(json.dumps({'modules': {'crashLogger': {'builtin': True}}}, indent=4) + '\n')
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


# LeviLamina mods: each is a folder of its own in the client's mods folder, beside LeviLamina's, named by its manifest
# (name, entry: its library, type), which the loader reads at startup.
MOD_LIMIT = 512 * 1024 * 1024


def mods_folder(prefix, game):
    root = root_for(prefix, game, 'levilamina')
    if not (root / 'receipt.json').is_file():
        raise RuntimeError('Install LeviLamina for this build first.')
    return root / 'payload/mods'


def _mod_manifest(data):
    try:
        manifest = json.loads(data.decode('utf-8-sig'))
    except (UnicodeError, ValueError):
        return None
    if not isinstance(manifest, dict) or not all(isinstance(manifest.get(key), str) and manifest[key]
                                                  for key in ('name', 'entry', 'type')):
        return None
    return manifest


def _mods_in(files):
    """{folder in the archive: manifest} for every LeviLamina mod in a set of files (a manifest with name, entry, type)."""
    found = {}
    for name, data in files.items():
        path = PurePosixPath(name)
        if path.name != 'manifest.json' or '__MACOSX' in path.parts:
            continue
        manifest = _mod_manifest(data)
        if manifest is not None:
            found[path.parent.as_posix()] = manifest
    # a mod inside another mod's folder (sample data, say) is part of that mod
    return {folder: manifest for folder, manifest in found.items()
            if not any(other != folder and (other == '.' or folder.startswith(other + '/')) for other in found)}


def _mod_files(source):
    source = Path(source)
    if source.is_dir():
        files, total = {}, 0
        for path in sorted(source.rglob('*')):
            if path.is_symlink():
                raise RuntimeError('Mod files must not be symbolic links.')
            if path.is_file() and '__MACOSX' not in path.parts and path.name != '.DS_Store':
                total += path.stat().st_size
                if total > MOD_LIMIT:
                    raise RuntimeError('This mod is larger than 512 MB.')
                files[path.relative_to(source).as_posix()] = path.read_bytes()
        return files
    if source.stat().st_size > MOD_LIMIT:
        raise RuntimeError('This mod is larger than 512 MB.')
    try:
        return zip_files(source.read_bytes())
    except zipfile.BadZipFile:
        raise RuntimeError('Choose a mod’s .zip file or its folder.') from None


def mod_candidates(folder, limit=8):
    """Recent .zip files in a folder (Downloads) that hold a LeviLamina mod: [{path, names}]."""
    output = []
    zips = sorted((p for p in Path(folder).glob('*.zip') if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in zips[:40]:
        try:
            if path.stat().st_size > MOD_LIMIT:
                continue
            with zipfile.ZipFile(path) as archive:
                manifests = {entry.filename: archive.read(entry) for entry in archive.infolist()
                             if PurePosixPath(entry.filename).name == 'manifest.json' and entry.file_size < 65536}
            mods = _mods_in(manifests)
        except (OSError, zipfile.BadZipFile, RuntimeError):
            continue
        if mods:
            output.append({'path': str(path), 'name': path.stem,
                           'mods': [m['name'] for m in mods.values()], 'modified': path.stat().st_mtime})
        if len(output) >= limit:
            break
    return output


def install_mod(prefix, game, source):
    """A mod from its .zip or folder, unpacked into the mods folder as LeviLamina expects; one already there by the same
    name is replaced (its settings stay in the profile's config folder)."""
    target = mods_folder(prefix, game)
    files = _mod_files(source)
    mods = _mods_in(files)
    if not mods:
        raise RuntimeError('No LeviLamina mod found: a mod has a manifest.json with its name and entry.')
    installed = []
    for folder, manifest in mods.items():
        name = re.sub(r'[^A-Za-z0-9._ -]', '_', manifest['name']).strip(' .')[:100]
        if not name or name.casefold() == 'levilamina':
            raise RuntimeError('This archive does not hold a mod that can be installed: ' + manifest['name'])
        if manifest.get('platform') == 'server':
            raise RuntimeError(manifest['name'] + ' is a server plugin; it does not run in the game client.')
        prefix_path = '' if folder == '.' else folder + '/'
        payload = {name_[len(prefix_path):]: data for name_, data in files.items()
                   if name_.startswith(prefix_path) and '__MACOSX' not in PurePosixPath(name_).parts
                   and PurePosixPath(name_).name != '.DS_Store'}
        entry = manifest['entry']
        if entry not in payload:
            raise RuntimeError(manifest['name'] + '’s manifest names ' + entry + ', which is not in the mod.')
        with tempfile.TemporaryDirectory(prefix='.mod-', dir=target) as staging:
            stage = Path(staging) / name
            write_files(stage, payload)
            destination = local(target, name)
            if destination.exists():
                shutil.rmtree(destination)
            stage.rename(destination)
        installed.append(manifest['name'] + ' ' + str(manifest.get('version', '')).strip())
    print('Installed mod: ' + ', '.join(installed) + '. It loads the next time you launch this build.', flush=True)


def installed_mods(prefix, game):
    """The mods in a build's mods folder; one installed from the mod library has its catalogue id, version and
    LeviLamina range (and whether that admits the installed LeviLamina, which can change after a switch)."""
    import launcher_levimc_mods as library
    levi = root_for(prefix, game, 'levilamina')
    root = levi / 'payload/mods'
    records = library.read_records(levi)
    try:
        loader = read_json(levi / 'receipt.json').get('version')
    except (OSError, ValueError):
        loader = None
    output = []
    for folder in sorted(root.glob('*')) if root.is_dir() else []:
        if folder.name.casefold() == 'levilamina' or folder.is_symlink() or not folder.is_dir():
            continue
        try:
            manifest = _mod_manifest((folder / 'manifest.json').read_bytes()) or {}
        except OSError:
            manifest = {}
        record = records.get(folder.name) if isinstance(records.get(folder.name), dict) else None
        wanted = record.get('leviLamina') if record else None
        output.append({'folder': folder.name, 'name': manifest.get('name', folder.name),
                       'version': str(manifest.get('version', '')) or None, 'valid': bool(manifest),
                       'libraryId': record.get('id') if record else None,
                       'libraryVersion': record.get('version') if record else None,
                       'leviLamina': wanted,
                       'fitsLoader': None if not wanted or not loader else library.satisfies(loader, wanted)})
    return output


SESSIONS = 'sessions.json'


def begin_mod_session(prefix, game):
    """A LeviLamina session starting (the game launching with its mods): its start and the mods loaded, or None
    without LeviLamina."""
    root = root_for(prefix, game, 'levilamina')
    if not (root / 'receipt.json').is_file() or (root / DISABLED).exists():
        return None
    return {'start': time.time(), 'mods': [m['name'] for m in installed_mods(prefix, game) if m['valid']]}


def end_mod_session(prefix, game, session, end=None):
    """The session over: the worlds saved while it ran played with its mods; kept with the session (the last 200)."""
    if not session:
        return
    root = root_for(prefix, game, 'levilamina')
    end = end or time.time()
    played = [w['id'] for w in worlds(prefix) if session['start'] - 5 <= w['modified'] <= end + 120]
    record = root / SESSIONS
    try:
        sessions = json.loads(record.read_text()) if record.is_file() else []
    except (OSError, ValueError):
        sessions = []
    sessions.append({**session, 'end': end, 'worlds': played})
    atomic_json(record, sessions[-200:])


def modded_worlds(prefix, game, limit=24):
    """The worlds played with LeviLamina's mods on this build, newest modded play first: each with its activity, its last
    modded play, how many modded sessions, and the mods it ran with."""
    record = root_for(prefix, game, 'levilamina') / SESSIONS
    try:
        sessions = json.loads(record.read_text()) if record.is_file() else []
    except (OSError, ValueError):
        return []
    known = {w['id']: w for w in worlds(prefix)}
    found = {}
    for session in sessions:
        for identifier in session.get('worlds', []):
            world = known.get(identifier)
            if world is None:
                continue
            entry = found.setdefault(identifier, {'id': identifier, 'name': world['name'], 'path': world['path'],
                                                  'modified': world['modified'], 'lastModded': 0, 'sessions': 0, 'mods': []})
            entry['sessions'] += 1
            entry['lastModded'] = max(entry['lastModded'], session.get('end', 0))
            for mod in session.get('mods', []):
                if mod not in entry['mods']:
                    entry['mods'].append(mod)
    return sorted(found.values(), key=lambda w: w['lastModded'], reverse=True)[:limit]


def remove_mod(prefix, game, folder):
    target = mods_folder(prefix, game)
    path = local(target, folder)
    if folder.casefold() == 'levilamina' or not path.is_dir() or len(PurePosixPath(folder).parts) != 1:
        raise RuntimeError('That mod is not installed.')
    shutil.rmtree(path)
    import launcher_levimc_mods as library
    library.forget(root_for(prefix, game, 'levilamina'), path.name)
    print('Removed mod: ' + folder + '.', flush=True)


def tune(prefix, game, pack_id, fog=1.0, emissivity=1.0, roughness=1.0):
    from launcher_rtx_tuner import tuned_files
    root = root_for(prefix, game, 'vanillartx-tuner')
    if not (root / 'receipt.json').is_file():
        raise RuntimeError('Install the optional Vanilla RTX tuning controls first.')
    if (root / DISABLED).exists():
        raise RuntimeError('The tuner is disabled. Enable it to tune packs.')
    if any(not math.isfinite(value) or not 0 <= value <= 4 for value in (fog, emissivity, roughness)):
        raise RuntimeError('Tuning multipliers must be between 0 and 4.')
    pack = next((p for p in tunable_packs(prefix) if p['id'] == pack_id), None)
    if pack is None:
        raise RuntimeError('Select a resource pack in this profile or one of its worlds.')
    path = Path(pack['path'])
    backup = local(root, 'backups/' + hashlib.sha256(str(path).encode()).hexdigest()[:24])
    backup.mkdir(parents=True, exist_ok=True)
    previous = backup / 'pack.json'
    if previous.is_file():
        identity = read_json(previous)
        if identity.get('uuid') != pack['uuid'] or identity.get('version') != pack.get('version'):
            raise RuntimeError('This resource pack changed. Remove and reinstall the tuner before tuning its new version.')
    # Track the actual pack identity and path, rather than a user-supplied path.
    record = {'id': pack_id, 'path': str(path), 'uuid': pack['uuid'], 'version': pack.get('version')}
    if previous.is_file() and isinstance(read_json(previous).get('tuning'), dict):
        record['tuning'] = read_json(previous)['tuning']
    atomic_json(backup / 'pack.json', record)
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
    # the values this pack is tuned with now, which the tuner's controls start from next time
    record['tuning'] = {'fog': fog, 'emissivity': emissivity, 'roughness': roughness, 'applied': time.time()}
    atomic_json(backup / 'pack.json', record)
    print('Tuned ' + pack['name'] + '. Original files are backed up; repeated passes use those originals.', flush=True)


def saved_tuning(prefix, game):
    """{pack id: the multipliers it was last tuned with} for this build's tuner."""
    root = root_for(prefix, game, 'vanillartx-tuner')
    saved = {}
    for record in (root / 'backups').glob('*/pack.json') if (root / 'receipt.json').is_file() else []:
        try:
            info = read_json(record)
        except (OSError, ValueError):
            continue
        tuning = info.get('tuning')
        if isinstance(tuning, dict) and isinstance(info.get('id'), str):
            saved[info['id']] = {key: float(tuning.get(key, 1.0)) for key in ('fog', 'emissivity', 'roughness')} | \
                                {'applied': float(tuning.get('applied', 0))}
    return saved


def restore_tuning(prefix, root):
    packs = tunable_packs(prefix)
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
