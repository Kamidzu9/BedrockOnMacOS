"""LeviLamina's releases and the Minecraft builds each one supports.

The index lists every release of github.com/LiteLDev/LeviLamina from its GitHub releases, read with the package
manifest each release tags (tooth.json up to v26.60.7, lip.toml from v26.60.8 on). A release's client build is made
for one Minecraft build: its client variant depends on github.com/LiteLDev/bedrock-runtime-data at a version
"<game>-client.<n>", where <game> is that build (26.60.5 is Minecraft 1.26.60.5, 1.21.132 is Minecraft 1.21.132).
That published dependency is the compatibility data used here; nothing is inferred from release names or dates.

A copy of the index ships with Blockintosh (levilamina-index.json) and is refreshed from GitHub into the launcher's
data folder, so the version picker works offline and only new releases' manifests are fetched.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import time
import tomllib

from launcher_paths import DATA, ROOT

REPO = 'LiteLDev/LeviLamina'
OWNER = 'github.com/LiteLDev/'
RUNTIME_DATA = OWNER + 'bedrock-runtime-data'
SERVER = OWNER + 'bds'
RELEASES = 'https://api.github.com/repos/{repo}/releases?per_page=100&page={page}'
RAW = 'https://raw.githubusercontent.com/{repo}/{tag}/{name}'
SNAPSHOT = 'levilamina-index.json'
CACHE = 'levilamina-index.json'
MAX_AGE = 6 * 3600
SCHEMA = 1


# ---- versions -------------------------------------------------------------------------------------------------------

def version_key(version):
    """Sort key for LeviLamina-style versions: 26.60.12 > 26.60.5, 1.8.0 > 1.8.0-rc.2, 26.60.5-client.20 >
    26.60.5-client.9. Unreadable versions sort first."""
    text = str(version or '').lstrip('v')
    core, _, pre = text.partition('-')
    if not re.fullmatch(r'\d+(\.\d+)*', core):
        return ((), 0, ())
    tail = tuple((0, int(p), '') if p.isdigit() else (1, 0, p) for p in pre.split('.')) if pre else ()
    return (tuple(int(p) for p in core.split('.')), 0 if pre else 1, tail)


def matches_spec(version, spec):
    """Whether a version satisfies a manifest dependency: exact ("1.16.8", "26.60.5-client.20") or with wildcards
    ("1.4.*", "*"). Pre-releases only match an exact spec."""
    version, spec = str(version).lstrip('v'), str(spec).strip().lstrip('v')
    if not spec or spec == '*':
        return '-' not in version
    if '*' not in spec:
        return version == spec
    if '-' in version:
        return False
    wanted, have = spec.split('.'), version.split('.')
    return len(have) >= len(wanted) and all(w == '*' or w == h for w, h in zip(wanted, have))


def game_for_runtime_data(spec):
    """The Minecraft build a client bedrock-runtime-data version is for: 26.60.5-client.20 → 1.26.60.5,
    1.21.132-client.11 → 1.21.132; None for server data or anything else. Minecraft's 2026 versions are named
    26.x but its Windows packages, and Blockintosh's build versions, are 1.26.x."""
    match = re.fullmatch(r'v?(\d+(?:\.\d+)+)-client(?:\.\d+)?', str(spec or '').strip())
    if not match:
        return None
    core = match.group(1)
    return core if core.startswith('1.') else '1.' + core


def supports(release_game, game_version):
    """Whether a release made for release_game runs on game_version: the release names the build to the precision
    its runtime data has (1.26.60.5 exactly; 1.21.132 for any 1.21.132.x)."""
    if not release_game or not game_version:
        return False
    wanted, have = str(release_game).split('.'), str(game_version).split('.')
    return len(have) >= len(wanted) and have[:len(wanted)] == wanted


# ---- manifests ------------------------------------------------------------------------------------------------------

def _placements(asset):
    """[{src, dest}] from tooth.json "placements" or lip.toml "place"; whether each is a file or a folder is read
    from the archive when it is unpacked."""
    output = []
    for place in asset.get('placements') or asset.get('place') or []:
        if isinstance(place, dict) and isinstance(place.get('src'), str) and isinstance(place.get('dest'), str):
            output.append({'src': place['src'], 'dest': place['dest'], 'type': place.get('type')})
    return output


def parse_manifest(name, text):
    """A package manifest, tooth.json (format 2 and 3) or lip.toml (format 4), as
    {format, version, variants: [{label, side, platform, deps, assets: [{type, urls, placements}]}]}."""
    if name == 'lip.toml':
        data = tomllib.loads(text)
        variants = []
        for label, entries in (data.get('variants') or {}).items():
            for entry in entries if isinstance(entries, list) else [entries]:
                if not isinstance(entry, dict):
                    continue
                variants.append({'label': label, 'side': entry.get('side'), 'platform': entry.get('platform'),
                                 'deps': dict(entry.get('deps') or {}),
                                 'assets': [{'type': a.get('type'), 'urls': list(a.get('urls') or []),
                                             'placements': _placements(a)} for a in entry.get('assets') or []]})
        return {'format': data.get('format'), 'version': str(data.get('version', '')), 'variants': variants}
    data = json.loads(text)
    variants = []
    for entry in data.get('variants') or []:
        if not isinstance(entry, dict):
            continue
        variants.append({'label': entry.get('label', ''), 'side': None, 'platform': entry.get('platform'),
                         'deps': dict(entry.get('dependencies') or {}),
                         'assets': [{'type': a.get('type'), 'urls': list(a.get('urls') or []),
                                     'placements': _placements(a)} for a in entry.get('assets') or []]})
    return {'format': data.get('format_version'), 'version': str(data.get('version', '')), 'variants': variants}


def client_variant(manifest, label='client'):
    """The Windows x64 client variant: tooth.json's "client" label (or the default one, for a dependency declared
    without #client), lip.toml's default variant with side "client"."""
    def candidates(wanted):
        return [v for v in manifest['variants'] if (v['label'] or '') == wanted and v['platform'] in (None, 'win-x64')
                and v['side'] in (None, 'client')]
    for wanted in ([label, ''] if label else ['']):
        found = candidates(wanted)
        if found:
            # lip.toml: an entry made for the client before one for either side
            return next((v for v in found if v['side'] == 'client'), found[0])
    return None


def asset_url(template, repo, version):
    return (template.replace('{{tooth}}', 'github.com/' + repo).replace('{{id}}', 'github.com/' + repo)
            .replace('{{version}}', version))


def split_dependency(key):
    """'github.com/LiteLDev/CrashLogger#client' → ('LiteLDev/CrashLogger', 'client'). Only LiteLDev's packages on
    GitHub are accepted, like every other LeviLamina download."""
    path, _, label = str(key).partition('#')
    if not path.startswith(OWNER) or not re.fullmatch(r'[A-Za-z0-9._-]+', path[len(OWNER):]):
        raise RuntimeError('LeviLamina depends on a package Blockintosh does not download: ' + path)
    return path[len('github.com/'):], label


# ---- the index ------------------------------------------------------------------------------------------------------

def release_entry(release, manifest_name=None, manifest_text=None):
    """One index entry from a GitHub release and the manifest at its tag."""
    tag = str(release.get('tag_name', ''))
    version = tag.lstrip('v')
    entry = {'version': version, 'tag': tag, 'published': str(release.get('published_at') or '')[:10],
             'prerelease': bool(release.get('prerelease')), 'url': release.get('html_url'),
             'manifest': manifest_name, 'gameVersion': None, 'runtimeData': None, 'serverVersion': None,
             'dependencies': {}, 'asset': None}
    if not manifest_text:
        return entry
    try:
        manifest = parse_manifest(manifest_name, manifest_text)
    except (ValueError, tomllib.TOMLDecodeError, AttributeError, TypeError):
        entry['manifest'] = None
        return entry
    server = next((v for v in manifest['variants'] if SERVER in v['deps']), None)
    if server:
        entry['serverVersion'] = str(server['deps'][SERVER])
    client = client_variant(manifest)
    runtime = str((client or {}).get('deps', {}).get(RUNTIME_DATA, ''))
    game = game_for_runtime_data(runtime)
    if client is None or game is None:
        return entry
    urls = [asset_url(u, REPO, version) for a in client['assets'] if a['type'] != 'self' for u in a['urls']]
    assets = {a.get('browser_download_url'): a for a in release.get('assets') or [] if isinstance(a, dict)}
    url = next((u for u in urls if u in assets), urls[0] if urls else None)
    digest = (assets.get(url) or {}).get('digest')
    entry.update(gameVersion=game, runtimeData=runtime,
                 dependencies={str(k): str(v) for k, v in client['deps'].items()},
                 asset={'name': url.rsplit('/', 1)[-1], 'url': url, 'available': url in assets,
                        'sha256': digest[7:].lower() if isinstance(digest, str)
                        and re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest) else None} if url else None)
    return entry


def _default_fetch(url, limit):
    import launcher_enhancements
    return launcher_enhancements.fetch(url, limit)


def tag_manifest(repo, tag, fetch=None):
    """(name, text) of the package manifest a tag carries, lip.toml before tooth.json; (None, None) without one."""
    import launcher_enhancements
    fetch = fetch or _default_fetch
    for name in ('lip.toml', 'tooth.json'):
        try:
            return name, fetch(RAW.format(repo=repo, tag=tag, name=name), 1024 * 1024).decode('utf-8-sig')
        except launcher_enhancements.NotFound:
            continue
    return None, None


def list_releases(repo, fetch=None):
    """Every published release of a repository, newest first, as GitHub lists them (drafts left out)."""
    fetch = fetch or _default_fetch
    releases = []
    for page in range(1, 21):
        batch = json.loads(fetch(RELEASES.format(repo=repo, page=page), 16 * 1024 * 1024))
        if not isinstance(batch, list):
            raise RuntimeError('GitHub returned an unexpected release list for ' + repo + '.')
        releases += [r for r in batch if isinstance(r, dict) and not r.get('draft') and r.get('tag_name')]
        if len(batch) < 100:
            break
    return releases


def build_index(previous=None, fetch=None, workers=8):
    """The index from GitHub. Manifests already read for a tag in `previous` are reused (a tag's files do not
    change); a release whose assets changed has its digests read again from the listing."""
    fetch = fetch or _default_fetch
    known = {e['tag']: e for e in (previous or {}).get('releases', []) if isinstance(e, dict) and e.get('tag')}
    releases = list_releases(REPO, fetch)
    missing = [r for r in releases if r['tag_name'] not in known or known[r['tag_name']].get('manifest') is None]

    def read(release):
        return release['tag_name'], tag_manifest(REPO, release['tag_name'], fetch)
    with ThreadPoolExecutor(max(1, workers)) as pool:
        manifests = dict(pool.map(read, missing))
    entries = []
    for release in releases:
        tag = release['tag_name']
        if tag in manifests:
            entry = release_entry(release, *manifests[tag])
        else:
            entry = dict(known[tag])
            # the listing is current: refresh what can change (pre-release flag, assets, digests)
            fresh = release_entry(release, None, None)
            entry.update(prerelease=fresh['prerelease'], url=fresh['url'], published=fresh['published'])
            if entry.get('asset'):
                assets = {a.get('browser_download_url'): a for a in release.get('assets') or [] if isinstance(a, dict)}
                digest = (assets.get(entry['asset']['url']) or {}).get('digest')
                entry['asset'] = {**entry['asset'], 'available': entry['asset']['url'] in assets,
                                  'sha256': digest[7:].lower() if isinstance(digest, str) and
                                  re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest) else entry['asset'].get('sha256')}
        entries.append(entry)
    entries.sort(key=lambda e: version_key(e['version']), reverse=True)
    return {'schema': SCHEMA, 'source': 'https://github.com/' + REPO + '/releases', 'fetched': int(time.time()),
            'releases': entries}


def _read(path):
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get('schema') != SCHEMA or not isinstance(data.get('releases'), list):
        return None
    return data


def cache_path():
    return DATA / CACHE


def snapshot_path():
    return ROOT / SNAPSHOT


def load_index(refresh='never', fetch=None, now=None):
    """(index, error). refresh: 'never' reads what is on disk (the newer of the launcher's copy and the shipped
    one); 'auto' refreshes from GitHub when that is older than six hours; 'force' always does. A failed refresh
    keeps the copy on disk and returns why."""
    known = [i for i in (_read(cache_path()), _read(snapshot_path())) if i]
    index = max(known, key=lambda i: i.get('fetched') or 0) if known else None
    now = time.time() if now is None else now
    stale = index is None or now - (index.get('fetched') or 0) > MAX_AGE
    if refresh == 'force' or (refresh == 'auto' and stale):
        try:
            index = build_index(index, fetch)
        except (RuntimeError, ValueError, KeyError, TypeError) as error:
            return index or {'schema': SCHEMA, 'fetched': 0, 'releases': []}, str(error) or 'Could not check LeviLamina releases.'
        path = cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + '.' + str(os.getpid()) + '.tmp')
        temporary.write_text(json.dumps(index, indent=1) + '\n')
        os.replace(temporary, path)
    return index or {'schema': SCHEMA, 'fetched': 0, 'releases': []}, None


def installable(entry):
    return bool(entry.get('gameVersion') and entry.get('asset') and entry['asset'].get('available', True))


def compatible(index, game_version):
    """The releases whose client build runs on this Minecraft build, newest first."""
    return [e for e in index.get('releases', []) if installable(e) and supports(e['gameVersion'], game_version)]


def recommended(index, game_version):
    """The release installed when the player does not choose one: the newest compatible full release (a
    pre-release only when there is nothing else)."""
    found = compatible(index, game_version)
    return next((e for e in found if not e['prerelease']), found[0] if found else None)


def choose(index, game_version, requested=None):
    """The release to install: the requested version when it supports this build, else the recommended one."""
    if requested:
        requested = str(requested).lstrip('v')
        entry = next((e for e in index.get('releases', []) if e['version'] == requested), None)
        if entry is None:
            raise RuntimeError('LeviLamina ' + requested + ' is not a known release. Check for new versions and try again.')
        if not installable(entry):
            raise RuntimeError('LeviLamina ' + requested + ' has no client build.')
        if not supports(entry['gameVersion'], game_version):
            raise RuntimeError('LeviLamina ' + requested + ' is made for Minecraft ' + entry['gameVersion'] +
                               ', not ' + str(game_version) + '.')
        return entry
    entry = recommended(index, game_version)
    if entry is None:
        raise RuntimeError(unsupported_reason(index, game_version))
    return entry


def newest_game(index):
    """The newest Minecraft build any full release supports."""
    games = [e['gameVersion'] for e in index.get('releases', []) if installable(e) and not e['prerelease']]
    return max(games, key=version_key) if games else None


def supported_games(index):
    """[{gameVersion, releases, newest}] for every Minecraft build with a LeviLamina client release, newest first."""
    groups = {}
    for entry in index.get('releases', []):
        if installable(entry):
            groups.setdefault(entry['gameVersion'], []).append(entry['version'])
    return [{'gameVersion': game, 'releases': len(versions), 'newest': max(versions, key=version_key)}
            for game, versions in sorted(groups.items(), key=lambda item: version_key(item[0]), reverse=True)]


def unsupported_reason(index, game_version):
    newest = newest_game(index)
    if newest is None:
        return 'No LeviLamina releases are known yet. Check your connection and try again.'
    return ('No LeviLamina release supports Minecraft ' + str(game_version) + '. The newest LeviLamina supports ' +
            'Minecraft ' + newest + '.')


def summary(entry):
    """What the app shows for a release."""
    return {'version': entry['version'], 'gameVersion': entry['gameVersion'], 'published': entry.get('published'),
            'prerelease': entry.get('prerelease', False), 'url': entry.get('url'),
            'verified': bool((entry.get('asset') or {}).get('sha256'))}


def versions(index, game_version, installed=None, error=None):
    """The version picker's data for one build."""
    found = compatible(index, game_version)
    pick = recommended(index, game_version)
    return {'gameVersion': game_version, 'installed': installed,
            'recommended': pick['version'] if pick else None,
            'releases': [summary(e) for e in found],
            'detail': None if found else unsupported_reason(index, game_version),
            'requiresGame': None if found else newest_game(index),
            'supportedGames': supported_games(index)[:12],
            'total': len(index.get('releases', [])), 'fetched': index.get('fetched'), 'error': error}
