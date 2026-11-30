"""The LeviMC mod library: LeviLamina client mods from the levimc.org catalogue, installed as lip installs them.

The catalogue (https://levimc.org/api/v4/mods/) is metadata only: index.json lists every mod, <id>/index.json one mod
with every version, the entries of each version's variants (side, platform, deps) and where its package file is. A
mod is installed from its own repository, as lip(1) defines (lip-package(7), lip.toml(5), lip-compatibility(7)): the
package file of its version tag (lip.toml, or tooth.json read as one), the entry of its variant for the Windows x64
client, and that entry's assets.

Blockintosh accepts less than lip does: GitHub repositories only; "mcmod" and "zip" assets only, each downloaded
from a release of the mod's own repository and checked against the SHA-256 GitHub publishes for it; files placed only
in the client's mods folder (never in LeviLamina's own); hooks never run. A mod's LeviLamina range must admit the
installed LeviLamina; the mods it depends on are installed with it.
"""
import fnmatch
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from launcher_paths import DATA
import launcher_levilamina as levilamina

CATALOGUE = 'https://levimc.org/api/v4/mods/index.json'
DETAIL = 'https://levimc.org/api/v4/mods/{id}/index.json'
LEVILAMINA = 'github.com/litelDev/levilamina'.casefold()
CACHE = 'levimc-mods.json'
MAX_AGE = 3600
RECORD = 'library.json'
# what an update keeps even where the new version ships its own: the player's settings and saved data
KEEP = ('config', 'data')
NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*$')
MAX_DEPTH = 6


# ---- version ranges -------------------------------------------------------------------------------------------------
# lip's ranges are Semver for .NET's SemVersionRange (npm's syntax): `||` between alternatives, comparators separated
# by spaces in each, with =, <, <=, >, >=, ^, ~, x-ranges (1.2.*, 1.x, *) and hyphen ranges (1.2 - 1.4).

def _parse_version(text):
    """(major, minor, patch, prerelease) with None for a wildcard or missing part; None when unreadable."""
    text = str(text).strip().lstrip('vV=').split('+', 1)[0]
    core, _, pre = text.partition('-')
    parts = core.split('.') if core else []
    if not parts or len(parts) > 3:
        return None
    numbers = []
    for part in parts:
        if part in ('*', 'x', 'X'):
            numbers.append(None)
        elif part.isdigit():
            if None in numbers:
                return None
            numbers.append(int(part))
        else:
            return None
    numbers += [None] * (3 - len(numbers))
    return numbers[0], numbers[1], numbers[2], tuple(pre.split('.')) if pre else ()


def _key(major, minor, patch, pre):
    tail = tuple((0, int(p), '') if p.isdigit() else (1, 0, p) for p in pre)
    return (major, minor, patch, 0 if pre else 1, tail)


def version_tuple(text):
    parsed = _parse_version(text)
    if parsed is None or None in parsed[:3]:
        return None
    return parsed


def _bounds(op, parsed):
    """[(op, key)] comparators for one range token."""
    major, minor, patch, pre = parsed
    if major is None:
        return []  # *: any version
    if op in ('', '='):
        if minor is None:
            return [('>=', _key(major, 0, 0, ('0',))), ('<', _key(major + 1, 0, 0, ('0',)))]
        if patch is None:
            return [('>=', _key(major, minor, 0, ('0',))), ('<', _key(major, minor + 1, 0, ('0',)))]
        return [('=', _key(major, minor, patch, pre))]
    if op == '^':
        low = _key(major, minor or 0, patch or 0, pre)
        if major > 0 or minor is None:
            high = _key(major + 1, 0, 0, ('0',))
        elif minor > 0 or patch is None:
            high = _key(0, minor + 1, 0, ('0',))
        else:
            high = _key(0, 0, patch + 1, ('0',))
        return [('>=', low), ('<', high)]
    if op == '~':
        low = _key(major, minor or 0, patch or 0, pre)
        high = _key(major + 1, 0, 0, ('0',)) if minor is None else _key(major, minor + 1, 0, ('0',))
        return [('>=', low), ('<', high)]
    if op in ('>', '<='):
        # a partial version is its whole span: >1.2 is >=1.3.0, <=1.2 is <1.3.0
        if minor is None:
            edge = _key(major + 1, 0, 0, ('0',))
            return [('>=' if op == '>' else '<', edge)]
        if patch is None:
            edge = _key(major, minor + 1, 0, ('0',))
            return [('>=' if op == '>' else '<', edge)]
        return [(op, _key(major, minor, patch, pre))]
    # >= and <: a partial version starts at its first version
    return [(op, _key(major, minor or 0, patch or 0, pre if patch is not None else ('0',) if op == '<' else ()))]


def parse_range(text):
    """[[(op, key)]]: alternatives of comparators. Raises ValueError for a range it cannot read."""
    alternatives = []
    for alternative in str(text).split('||'):
        alternative = alternative.strip()
        comparators = []
        hyphen = re.fullmatch(r'(\S+)\s+-\s+(\S+)', alternative)
        if hyphen:
            low, high = _parse_version(hyphen.group(1)), _parse_version(hyphen.group(2))
            if low is None or high is None:
                raise ValueError('Unreadable version range: ' + str(text))
            comparators += _bounds('>=', low) + _bounds('<=', high)
        else:
            tokens = re.findall(r'(>=|<=|>|<|=|\^|~>|~)?\s*([^\s<>=^~]+)', alternative)
            if alternative and not tokens:
                raise ValueError('Unreadable version range: ' + str(text))
            for op, version in tokens:
                parsed = _parse_version(version)
                if parsed is None:
                    raise ValueError('Unreadable version range: ' + str(text))
                comparators += _bounds('~' if op == '~>' else op, parsed)
        alternatives.append(comparators)
    return alternatives


def satisfies(version, text):
    """Whether a version satisfies a range. A pre-release only satisfies a comparator set naming a pre-release of
    the same major.minor.patch (npm's rule)."""
    parsed = version_tuple(version)
    if parsed is None:
        return False
    try:
        alternatives = parse_range(text)
    except ValueError:
        return False
    key = _key(*parsed)
    for comparators in alternatives:
        ok = True
        for op, bound in comparators:
            ok = ok and {'=': key == bound, '>': key > bound, '>=': key >= bound, '<': key < bound,
                         '<=': key <= bound}[op]
        if ok and parsed[3]:
            ok = any(bound[3] == 0 and bound[:3] == key[:3] and bound[4] != ((0, 0, ''),) for _, bound in comparators)
        if ok:
            return True
    return False


def dependency_id(key):
    """('github.com/owner/repo', variant) of a dependency key; the variant is '' without '#'."""
    path, _, variant = str(key).partition('#')
    return path, variant


def is_levilamina(key):
    return dependency_id(key)[0].casefold() == LEVILAMINA


# ---- the catalogue --------------------------------------------------------------------------------------------------

def fetch(url, limit=16 * 1024 * 1024):
    """levimc.org's catalogue JSON (only that host)."""
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.hostname != 'levimc.org' or parsed.username or parsed.password:
        raise RuntimeError('Invalid LeviMC catalogue URL.')
    try:
        with urlopen(Request(url, headers={'User-Agent': 'Blockintosh-mods', 'Accept': 'application/json'}),
                     timeout=30) as response:
            data = response.read(limit + 1)
    except HTTPError as error:
        raise RuntimeError(f'The LeviMC mod catalogue answered HTTP {error.code}.') from error
    except (OSError, URLError) as error:
        raise RuntimeError('Could not reach the LeviMC mod catalogue. Check your connection and retry.') from error
    if len(data) > limit:
        raise RuntimeError('The LeviMC catalogue answer is too large.')
    try:
        return json.loads(data)
    except ValueError as error:
        raise RuntimeError('The LeviMC catalogue sent something that is not JSON.') from error


def cache_path():
    return DATA / CACHE


def load_catalogue(refresh='auto', now=None):
    """(catalogue, error): levimc.org's index.json, kept in the launcher's data folder for an hour. A failed
    refresh keeps the copy on disk and returns why."""
    path = cache_path()
    try:
        cached = json.loads(path.read_text())
        if not isinstance(cached.get('mods'), list):
            cached = None
    except (OSError, ValueError, AttributeError):
        cached = None
    now = time.time() if now is None else now
    stale = cached is None or now - (cached.get('fetched') or 0) > MAX_AGE
    if refresh == 'force' or (refresh == 'auto' and stale):
        try:
            data = fetch(CATALOGUE)
            if not isinstance(data, dict) or not isinstance(data.get('mods'), list):
                raise RuntimeError('The LeviMC catalogue has no mod list.')
        except RuntimeError as error:
            return cached or {'mods': [], 'fetched': 0}, str(error)
        data['fetched'] = int(now)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + '.' + str(os.getpid()) + '.tmp')
        temporary.write_text(json.dumps(data))
        os.replace(temporary, path)
        return data, None
    return cached or {'mods': [], 'fetched': 0}, None


def detail(mod_id):
    """A mod's catalogue page, every version included."""
    if not re.fullmatch(r'github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', str(mod_id)):
        raise RuntimeError('Blockintosh installs mods from GitHub repositories only: ' + str(mod_id))
    data = fetch(DETAIL.format(id=mod_id))
    if not isinstance(data, dict) or str(data.get('id', '')).casefold() != mod_id.casefold():
        raise RuntimeError('The LeviMC catalogue has no mod ' + mod_id + '.')
    return data


def runs_on_client(mod):
    return 'client' in (mod.get('side') or []) and 'win-x64' in (mod.get('platform') or [])


def plays_on(game_versions, game_version):
    """Whether the catalogue's game versions (1.26.60) include this build (1.26.60.5)."""
    return any(str(game_version) == v or str(game_version).startswith(str(v) + '.') for v in game_versions or [])


def loader_range(deps):
    """The LeviLamina range a set of dependencies gives (several joined with ||), or None without one."""
    ranges = [str(v) for k, v in (deps or {}).items() if is_levilamina(k)]
    return ' || '.join(ranges) if ranges else None


def client_entry(version):
    """(variant, entry) of a catalogue version for the Windows x64 client: the default variant first, then
    "client" (tooth.json's label for client builds) and "client_<y>"."""
    variants = version.get('variants') or {}
    order = [''] + (['client'] if 'client' in variants else []) + sorted(v for v in variants if v.startswith('client_'))
    for name in order:
        for entry in variants.get(name) or []:
            if isinstance(entry, dict) and entry.get('side') == 'client' and entry.get('platform') == 'win-x64':
                return name, entry
    return None, None


def fits(entry, loader):
    """Whether an entry's LeviLamina range admits the installed LeviLamina. An entry without one is not installed:
    every LeviLamina mod depends on it, and legacy (format 1 and 2) package files declare it where the catalogue
    cannot see it."""
    wanted = loader_range(entry.get('deps'))
    return wanted is not None and loader is not None and satisfies(loader, wanted)


def choose_version(page, loader, requested=None):
    """(version, variant, entry) of a mod to install: the requested version, else the newest full release (then
    pre-release) whose client entry admits the installed LeviLamina."""
    versions = [v for v in page.get('versions') or [] if isinstance(v, dict) and v.get('version')]
    if requested:
        version = next((v for v in versions if v['version'] == str(requested).lstrip('v')), None)
        if version is None:
            raise RuntimeError(page.get('name', 'This mod') + ' has no version ' + str(requested) + '.')
        candidates = [version]
    else:
        candidates = [v for v in versions if not v.get('prerelease')] + [v for v in versions if v.get('prerelease')]
    reasons = []
    for version in candidates:
        variant, entry = client_entry(version)
        if entry is None:
            reasons.append('no Windows client build')
            continue
        if not fits(entry, loader):
            wanted = loader_range(entry.get('deps'))
            reasons.append('needs LeviLamina ' + wanted if wanted else 'declares no LeviLamina version')
            continue
        return version, variant, entry
    name = page.get('name') or page.get('id', 'This mod')
    if not reasons:
        raise RuntimeError(name + ' has no versions.')
    newest = next((r for r in reasons if r.startswith('needs')), reasons[0])
    raise RuntimeError(name + ' has no version for LeviLamina ' + str(loader) + ' (the newest ' + newest + ').')


def summary(mod, loader, game_version, installed, loaders=()):
    """A catalogue mod as the library lists it, with how it fits this build (from its newest version):
    fits: it admits the installed LeviLamina;
    switch: it admits another LeviLamina release for this build (loaderVersions, newest first);
    older: it is listed for this Minecraft build, so an earlier version may fit (found on install);
    other: made for other builds."""
    wanted = loader_range(mod.get('deps'))
    switch = [v for v in loaders if v != loader and satisfies(v, wanted)] if wanted else []
    if wanted and loader and satisfies(loader, wanted):
        state = 'fits'
    elif switch:
        state = 'switch'
    elif plays_on(mod.get('gameVersions'), game_version):
        state = 'older'
    else:
        state = 'other'
    return {'id': mod['id'], 'name': str(mod.get('name') or mod['id'])[:120],
            'description': str(mod.get('description') or '')[:300], 'owner': mod.get('owner'),
            'logo': mod.get('logo') if str(mod.get('logo') or '').startswith('https://') else None,
            'tags': [t for t in mod.get('tags') or [] if isinstance(t, str) and ':' not in t][:6],
            'stars': mod.get('stars') or 0, 'downloads': mod.get('downloads'), 'updated': mod.get('updated'),
            'url': mod.get('url'), 'leviLamina': wanted, 'gameVersions': (mod.get('gameVersions') or [])[:6],
            'requires': [dependency_id(k)[0] for k in (mod.get('deps') or {}) if not is_levilamina(k)],
            'fits': state, 'loaderVersions': switch[:3], 'installed': installed.get(mod['id'].casefold())}


def latest_versions(records, loader, page_for=None):
    """{catalogue id (lower case): the newest version that fits the installed LeviLamina} for the mods installed from
    the library (one catalogue page each; a mod whose page cannot be read is left out)."""
    page_for = page_for or detail
    output = {}
    for record in records.values():
        identifier = str(record.get('id', '')) if isinstance(record, dict) else ''
        if not identifier or identifier.casefold() in output:
            continue
        try:
            output[identifier.casefold()] = choose_version(page_for(identifier), loader)[0]['version']
        except RuntimeError:
            continue
    return output


def library(catalogue, loader, game_version, records, error=None, loaders=(), latest=None):
    """The library for one build: the catalogue's Windows client mods, in its order (relevance), each with whether
    it fits the installed LeviLamina and whether it is installed. loaders: the LeviLamina releases for this build."""
    installed = {}
    for folder, record in records.items():
        if isinstance(record, dict) and record.get('id'):
            newest = (latest or {}).get(str(record['id']).casefold())
            installed.setdefault(str(record['id']).casefold(), {
                'folder': folder, 'version': record.get('version'), 'latest': newest,
                'updateAvailable': bool(newest and record.get('version') and newest != record.get('version') and
                                        levilamina.version_key(newest) > levilamina.version_key(record['version']))})
    mods = [summary(m, loader, game_version, installed, loaders) for m in catalogue.get('mods') or []
            if isinstance(m, dict) and m.get('id') and runs_on_client(m)]
    return {'leviLamina': loader, 'gameVersion': game_version, 'mods': mods, 'total': len(mods),
            'fetched': catalogue.get('fetched'), 'url': catalogue.get('url') or 'https://levimc.org/mods/',
            'error': error}


# ---- installing -----------------------------------------------------------------------------------------------------

def _repo(mod_id):
    return mod_id[len('github.com/'):]


def _render(text, package_id, version):
    rendered = str(text).replace('{{id}}', package_id).replace('{{tooth}}', package_id).replace('{{version}}', version)
    if '{{' in rendered:
        raise RuntimeError('The package file uses a template Blockintosh does not read: ' + str(text))
    return rendered


def package_entry(mod_id, version, variant, github_fetch):
    """(manifest name, assets) of the entry of a version's package file for the Windows x64 client."""
    name, text = levilamina.tag_manifest(_repo(mod_id), 'v' + version, github_fetch)
    if text is None:
        raise RuntimeError(mod_id + ' ' + version + ' has no package file at its tag v' + version + '.')
    manifest = levilamina.parse_manifest(name, text)
    if manifest.get('version') and manifest['version'].lstrip('v') != version and name == 'lip.toml':
        raise RuntimeError('The package file at v' + version + ' is for version ' + manifest['version'] + '.')
    found = [v for v in manifest['variants'] if (v['label'] or '') == variant and v['platform'] in (None, '', 'win-x64')
             and v['side'] in (None, 'client')]
    if not found:
        raise RuntimeError(mod_id + ' ' + version + ' has no Windows client entry in its package file.')
    entry = next((v for v in found if v['side'] == 'client'), found[0])
    assets = []
    for variant_entry in ([entry] if name == 'lip.toml' else found):
        assets += variant_entry['assets']
    return name, assets


def _placed(files, placements):
    """{dest path: data} for a zip asset's placements (dir, file and glob forms)."""
    if not placements:
        raise RuntimeError('A zip asset without placements puts its files nowhere Blockintosh accepts.')
    output = {}
    for place in placements:
        src = str(place['src']).replace('\\', '/').strip('/') if place.get('type') != 'file' else str(place['src'])
        dest = str(place['dest']).replace('\\', '/')
        kind = place.get('type')
        if any(c in str(place['src']) for c in '*?['):
            target = dest.rstrip('/')
            for name, data in files.items():
                if fnmatch.fnmatchcase(name, str(place['src'])):
                    output[(target + '/' if target else '') + PurePosixPath(name).name] = data
        elif kind == 'file' or (kind is None and not str(place['src']).endswith('/') and str(place['src']) in files):
            if str(place['src']) not in files:
                raise RuntimeError('The archive has no ' + str(place['src']) + '.')
            output[dest.rstrip('/')] = files[str(place['src'])]
        else:
            prefix = src + '/' if src else ''
            selected = {k[len(prefix):]: v for k, v in files.items() if k.startswith(prefix)}
            if not selected:
                raise RuntimeError('The archive has no ' + (src or 'files') + '.')
            for relative, data in selected.items():
                output[dest.rstrip('/') + '/' + relative if dest.strip('/') else relative] = data
    return output


def _mod_folders(placed):
    """{mod folder name: {path inside it: data}} for files placed under mods/; anything else is refused."""
    folders = {}
    for path, data in placed.items():
        parts = PurePosixPath(path).parts
        if len(parts) < 3 or parts[0] != 'mods' or any(p in ('', '.', '..') or '\\' in p or ':' in p for p in parts):
            raise RuntimeError('This mod puts files outside the mods folder (' + path + '); Blockintosh does not install it.')
        if parts[1].casefold() == 'levilamina' or not NAME.fullmatch(parts[1]):
            raise RuntimeError('This mod writes into ' + parts[1] + '; Blockintosh does not install it.')
        folders.setdefault(parts[1], {})['/'.join(parts[2:])] = data
    return folders


def download_package(mod_id, version, variant, github_fetch, verify_release):
    """{mod folder: {path: data}}: a version's client assets, downloaded from its own GitHub release and checked
    against the release's SHA-256 digests."""
    import launcher_enhancements as enhancements
    _, assets = package_entry(mod_id, version, variant, github_fetch)
    if not assets:
        raise RuntimeError(mod_id + ' ' + version + ' has nothing to install for the Windows client.')
    folders = {}
    digests = None
    for asset in assets:
        kind = asset.get('type')
        if kind not in ('mcmod', 'zip'):
            raise RuntimeError('This mod is packaged as "' + str(kind) + '", which Blockintosh does not install. '
                               'Download it from its page and use Install mod… instead.')
        if not asset.get('urls'):
            raise RuntimeError('A mod asset has no download.')
        url = _render(asset['urls'][0], mod_id, version)
        own = 'https://' + mod_id + '/releases/download/'
        if not url.casefold().startswith(own.casefold()):
            raise RuntimeError('This mod downloads from outside its own GitHub releases (' + url + ').')
        if digests is None:
            digests = verify_release(mod_id, version)
        expected = digests.get(url) or next((d for u, d in digests.items() if u.casefold() == url.casefold()), None)
        if not expected:
            raise RuntimeError('GitHub publishes no SHA-256 for ' + url.rsplit('/', 1)[-1] + ', so Blockintosh does not install it.')
        print('Downloading ' + url.rsplit('/', 1)[-1], flush=True)
        data = github_fetch(url, enhancements.MOD_LIMIT)
        if hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError(url.rsplit('/', 1)[-1] + ' failed its SHA-256 check.')
        files = enhancements.zip_files(data)
        if kind == 'mcmod':
            manifest = enhancements._mod_manifest(files.get('manifest.json', b'')) if 'manifest.json' in files else None
            if manifest is None or not NAME.fullmatch(manifest['name']):
                raise RuntimeError('The mod archive has no LeviLamina manifest.json at its root.')
            placed = {'mods/' + manifest['name'] + '/' + k: v for k, v in files.items()}
        else:
            placed = _placed(files, [{**p, 'src': _render(p['src'], mod_id, version), 'dest': _render(p['dest'], mod_id, version)}
                                     for p in asset.get('placements') or []])
        for folder, content in _mod_folders(placed).items():
            folders.setdefault(folder, {}).update(content)
    return folders


def release_digests(mod_id, version, github_fetch):
    """{download URL: sha256} of a version's GitHub release."""
    release = json.loads(github_fetch('https://api.github.com/repos/' + _repo(mod_id) + '/releases/tags/v' + version,
                                      4 * 1024 * 1024))
    output = {}
    for asset in release.get('assets') or []:
        digest = asset.get('digest') if isinstance(asset, dict) else None
        if isinstance(digest, str) and re.fullmatch(r'sha256:[0-9a-fA-F]{64}', digest):
            output[asset.get('browser_download_url')] = digest[7:].lower()
    return output


def read_records(levi_root):
    try:
        records = json.loads((Path(levi_root) / RECORD).read_text())
    except (OSError, ValueError):
        return {}
    return records if isinstance(records, dict) else {}


def write_records(levi_root, records):
    from launcher_profiles import atomic_json
    atomic_json(Path(levi_root) / RECORD, records)


def plan(mod_id, loader, records, requested=None, page_for=detail):
    """[(page, version, variant, entry)] to install: the mod and the mods it depends on that are not installed in
    a version their range admits, dependencies first."""
    order, seen = [], set()

    def visit(identifier, wanted_range, wanted_version, depth):
        key = identifier.casefold()
        if key in seen:
            return
        if depth > MAX_DEPTH:
            raise RuntimeError('This mod\'s dependencies go too deep to install.')
        seen.add(key)
        if depth:
            present = next((r for r in records.values() if isinstance(r, dict) and str(r.get('id', '')).casefold() == key), None)
            if present and (wanted_range is None or satisfies(str(present.get('version')), wanted_range)):
                return
        page = page_for(identifier)
        if wanted_range is not None:
            fitting = [v for v in page.get('versions') or [] if satisfies(str(v.get('version')), wanted_range)]
            page = {**page, 'versions': fitting}
        version, variant, entry = choose_version(page, loader, wanted_version)
        for dep, dep_range in (entry.get('deps') or {}).items():
            if is_levilamina(dep):
                continue
            dep_id, dep_variant = dependency_id(dep)
            if dep_variant not in ('', 'client') and not dep_variant.startswith('client_'):
                raise RuntimeError(page.get('name', identifier) + ' depends on ' + dep + ', which Blockintosh cannot install.')
            visit(dep_id, str(dep_range), None, depth + 1)
        order.append((page, version, variant, entry))

    visit(mod_id, None, requested, 0)
    return order


def install(levi_root, loader, mod_id, requested=None, github_fetch=None, page_for=detail, digests_for=None):
    """Install a library mod (and the mods it depends on) into a LeviLamina install's mods folder. An installed copy
    of a mod is replaced, keeping its config and data folders. Returns [(name, version)]."""
    import launcher_enhancements as enhancements
    github_fetch = github_fetch or enhancements.fetch
    digests_for = digests_for or (lambda identifier, version: release_digests(identifier, version, github_fetch))
    mods = Path(levi_root) / 'payload/mods'
    records = read_records(levi_root)
    steps = plan(mod_id, loader, records, requested, page_for)
    # everything is downloaded and checked before anything is installed
    staged = [(page, version, variant, entry, download_package(page['id'], version['version'], variant, github_fetch, digests_for))
              for page, version, variant, entry in steps]
    installed = []
    mods.mkdir(parents=True, exist_ok=True)
    for page, version, variant, entry, folders in staged:
        for folder, files in folders.items():
            with tempfile.TemporaryDirectory(prefix='.mod-', dir=mods) as staging:
                stage = Path(staging) / folder
                destination = enhancements.local(mods, folder)
                if destination.is_dir() and not destination.is_symlink():
                    # an update, as lip(1) updates a package: the files the installed version wrote go, the new
                    # version's are written, and everything else in the folder stays (shader packs, logs, settings)
                    shutil.copytree(destination, stage, symlinks=True)
                    owned = (records.get(folder) or {}).get('files') if isinstance(records.get(folder), dict) else None
                    for relative in owned if isinstance(owned, list) else []:
                        if not isinstance(relative, str) or PurePosixPath(relative).parts[:1] in [(k,) for k in KEEP]:
                            continue
                        try:
                            old = enhancements.local(stage, relative)
                        except RuntimeError:
                            continue
                        if old.is_file() or old.is_symlink():
                            old.unlink()
                    kept = {relative for relative in files if PurePosixPath(relative).parts[0] in KEEP
                            and (stage / relative).exists()}
                    enhancements.write_files(stage, {k: v for k, v in files.items() if k not in kept})
                    previous = Path(staging) / '.previous'
                    destination.rename(previous)
                elif destination.exists() or destination.is_symlink():
                    raise RuntimeError(folder + ' in the mods folder is not a mod folder.')
                else:
                    enhancements.write_files(stage, files)
                stage.rename(destination)
            for other, record in list(records.items()):
                if isinstance(record, dict) and str(record.get('id', '')).casefold() == page['id'].casefold() and other not in folders:
                    records.pop(other)  # an earlier version used another folder name
            records[folder] = {'id': page['id'], 'name': page.get('name'), 'version': version['version'],
                               'variant': variant, 'leviLamina': loader_range(entry.get('deps')),
                               'url': page.get('url'), 'installed': int(time.time()),
                               # what it wrote: removed when it is updated, the rest of the folder kept
                               'files': sorted(files)}
        installed.append((page.get('name') or page['id'], version['version']))
        write_records(levi_root, records)
    print('Installed from the mod library: ' + ', '.join(n + ' ' + v for n, v in installed) +
          '. It loads the next time you launch this build.', flush=True)
    return installed


def forget(levi_root, folder):
    """A removed mod's record."""
    records = read_records(levi_root)
    if folder in records:
        records.pop(folder)
        write_records(levi_root, records)
