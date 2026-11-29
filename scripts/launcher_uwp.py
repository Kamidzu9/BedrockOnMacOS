"""Prototype: Minecraft for Windows 10 (UWP) builds from before Minecraft moved to GDK.

Downloads go through Windows Update (FE3), as UWP version launchers fetch them. Each one runs only after the profile's
Microsoft Store account proves it owns Minecraft for Windows: Microsoft's licensing service must issue that account a
licence (Xodus `license`). The package is Microsoft's file, unmodified. Its SHA-1 digest comes from Windows Update over
HTTPS (pinned to Microsoft Root Certificate Authority 2011, which macOS doesn't trust by default), and every block is
checked against the package's own AppxBlockMap.xml.

Builds run on Rosetta with D3DMetal (GPTK 3 or 4). Blockintosh Wine 6.0's own DLLs are used, plus the WinRT and
kernel DLLs built from wine-uwp with Blockintosh's patches (patches/uwp, scripts/build-uwp-overlay.py), loaded ahead of
the runtime's own through D3DMetal's DLL directory, so nothing in Wine or the prefix is replaced. The game signs in with
the profile's real Xbox account, and sees a Store licence only when Microsoft's licensing service issues one to the
profile's Store account just before the launch: nothing is made up. See docs/uwp-feasibility.md and
docs/uwp-account-bridge.md.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import struct
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import zlib

from launcher_paths import ARTIFACTS, DATA, PACKAGED, ROOT, engine_root, ENGINE

EDITION = 'uwp'
PACKAGE_NAME = 'Microsoft.MinecraftUWP'
PACKAGE_FAMILY = 'Microsoft.MinecraftUWP_8wekyb3d8bbwe'
# Minecraft for Windows (9NBLGGH2JHXJ): the same Store product as the UWP builds. Its content licence is what proves
# ownership; it is requested only to check it is issued, and its keys are deleted at once.
CONTENT_ID = '7792d9ce-355a-493c-afbd-768f4a77c3b0'
VERSIONS_URL = 'https://raw.githubusercontent.com/MCMrARM/mc-w10-versiondb/master/versions.json.min'
FE3_URL = 'https://fe3.delivery.mp.microsoft.com/ClientWebService/client.asmx/secured'
MICROSOFT_ROOT = ROOT / 'assets/uwp/microsoft-root-2011.pem'
MICROSOFT_ROOT_SHA256 = '847df6a78497943f27fc72eb93f9a637320a02b561d0a91b09e87a7807ed7c61'
# Microsoft's VC++ runtime framework package, from Microsoft's winget release on GitHub; only this member is read.
VCLIBS = {'archive': 'https://github.com/microsoft/winget-cli/releases/download/v1.29.380/DesktopAppInstaller_Dependencies.zip',
          'member': 'x64/Microsoft.VCLibs.140.00_14.0.33519.0_x64.appx',
          'sha256': '9c17b521f9d690a1f504da5108ed6eec5669eb3a8fd1331eef43e40d84e74283'}
MARKER = '.blockintosh-uwp.json'
GAMES = ARTIFACTS / 'games' / EDITION
STATE = DATA / 'uwp'
OVERLAY = ROOT / 'artifacts/uwp-build'
SETTINGS = DATA / 'launcher-settings.json'
SETTING = 'uwpExperimental'
BACKENDS = ('d3dmetal', 'd3dmetal-gptk3')
DEFAULT_BACKEND = 'd3dmetal-gptk3'
UPDATE_ID = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
VERSION = re.compile(r'\d+(?:\.\d+){3}')
USER_AGENT = 'Blockintosh'


def available():
    """This build carries the UWP DLLs (assets/compiled-uwp, installed by scripts/uwp_cache.py)."""
    return (OVERLAY / 'x86_64-windows/twinapi.appcore.dll').is_file()


def _settings():
    try:
        value = json.loads(SETTINGS.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def enabled():
    """The Windows 10 Edition (UWP) builds are an experiment the player turns on in Settings (launcher-settings.json
    uwpExperimental), and on by default in prototype builds (bundle.json uwpPrototype) or with BOM_UWP_PROTOTYPE=1."""
    if os.environ.get('BOM_UWP_PROTOTYPE') == '1':
        return True
    if not available():
        return False
    setting = _settings().get(SETTING)
    if isinstance(setting, bool):
        return setting
    bundle = ROOT / 'bundle.json'
    return PACKAGED and bundle.is_file() and json.loads(bundle.read_text()).get('uwpPrototype') is True


def set_enabled(value):
    if not isinstance(value, bool):
        raise ValueError('The Windows 10 Edition setting must be on or off.')
    if value and not available():
        raise RuntimeError('This Blockintosh build does not include the Windows 10 Edition (UWP) components.')
    settings = _settings()
    settings[SETTING] = value
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    temporary = SETTINGS.with_name('.launcher-settings.json.tmp')
    temporary.write_text(json.dumps(settings, indent=2) + '\n')
    os.chmod(temporary, 0o600)
    temporary.replace(SETTINGS)


def emit(**event):
    print(json.dumps(event), flush=True)


def progress(phase, completed=0, total=0):
    emit(type='download-progress', phase=phase, completedBytes=completed, totalBytes=total)


def default_context():
    bundled = ROOT / 'python/cert.pem'
    return ssl.create_default_context(cafile=str(bundled) if bundled.is_file() else None)


def microsoft_context():
    pem = MICROSOFT_ROOT.read_text()
    der = ssl.PEM_cert_to_DER_cert(pem)
    if hashlib.sha256(der).hexdigest() != MICROSOFT_ROOT_SHA256:
        raise RuntimeError('The pinned Microsoft root certificate is damaged. Reinstall the prototype.')
    context = ssl.create_default_context(cadata=pem)
    return context


def fetch(url, *, context=None, data=None, headers=None, timeout=60):
    request = urllib.request.Request(url, data=data, headers={'User-Agent': USER_AGENT, **(headers or {})})
    return urllib.request.urlopen(request, timeout=timeout, context=context or default_context())


# ---------------------------------------------------------------- catalogue

def catalogue():
    """Release builds Windows Update can still deliver, newest first: [{'version', 'updateId'}]."""
    cache = STATE / 'versions.json'
    try:
        with fetch(VERSIONS_URL, timeout=20) as response:
            payload = json.load(response)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(payload))
    except (OSError, ValueError):
        if not cache.is_file():
            raise RuntimeError('Could not load the list of Windows 10 Edition builds; check your network connection.')
        payload = json.loads(cache.read_text())
    builds = {}
    for entry in payload if isinstance(payload, list) else []:
        if (isinstance(entry, list) and len(entry) == 3 and entry[2] == 0 and isinstance(entry[0], str) and
                VERSION.fullmatch(entry[0]) and isinstance(entry[1], str) and UPDATE_ID.fullmatch(entry[1])):
            builds[entry[0]] = entry[1].lower()
    ordered = sorted(builds, key=lambda v: tuple(map(int, v.split('.'))), reverse=True)
    return [{'version': version, 'updateId': builds[version]} for version in ordered]


# ---------------------------------------------------------------- ownership

def verify_ownership(xodus, env):
    """Microsoft's licensing service must issue the profile's Store account a Minecraft for Windows licence.
    Raises when it doesn't. The licence's content keys are written to a private folder and deleted at once."""
    with tempfile.TemporaryDirectory(prefix='.uwp-licence-', dir=STATE) as folder:
        os.chmod(folder, 0o700)
        result = subprocess.run([str(xodus), 'license', CONTENT_ID, str(Path(folder) / 'keys')],
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=180)
        # Only Xodus's own error categories are shown, never response bodies.
        lines = [line for line in result.stderr.splitlines() if line.strip()]
        issued = result.returncode == 0 and any((Path(folder) / 'keys').glob('*.cik'))
    if not issued:
        detail = lines[-1][:200] if lines else 'exit status ' + str(result.returncode)
        raise RuntimeError('Microsoft did not issue a Minecraft for Windows licence to this profile\'s Microsoft Store '
                           'account (' + detail + '). Sign in to the Store with the account that owns Minecraft, then '
                           'retry. Windows 10 Edition builds are offered only to owners.')
    print('Microsoft Store licence for Minecraft for Windows verified for this account.', flush=True)


# ---------------------------------------------------------------- Windows Update

def fe3_request(update_id):
    now = time.time()
    stamp = lambda t: time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(t))
    return f'''<s:Envelope xmlns:a="http://www.w3.org/2005/08/addressing" xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Header><a:Action s:mustUnderstand="1">http://www.microsoft.com/SoftwareDistribution/Server/ClientWebService/GetExtendedUpdateInfo2</a:Action><a:MessageID>urn:uuid:{update_id}</a:MessageID><a:To s:mustUnderstand="1">{FE3_URL}</a:To><o:Security s:mustUnderstand="1" xmlns:o="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"><Timestamp xmlns="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"><Created>{stamp(now)}</Created><Expires>{stamp(now + 300)}</Expires></Timestamp><wuws:WindowsUpdateTicketsToken wsu:id="ClientMSA" xmlns:wsu="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd" xmlns:wuws="http://schemas.microsoft.com/msus/2014/10/WindowsUpdateAuthorization"><TicketType Name="AAD" Version="1.0" Policy="MBI_SSL"></TicketType></wuws:WindowsUpdateTicketsToken></o:Security></s:Header><s:Body><GetExtendedUpdateInfo2 xmlns="http://www.microsoft.com/SoftwareDistribution/Server/ClientWebService"><updateIDs><UpdateIdentity><UpdateID>{update_id}</UpdateID><RevisionNumber>1</RevisionNumber></UpdateIdentity></updateIDs><infoTypes><XmlUpdateFragmentType>FileUrl</XmlUpdateFragmentType></infoTypes><deviceAttributes>E:BranchReadinessLevel=CBB&amp;CurrentBranch=rs4_release&amp;FlightRing=Retail&amp;InstallLanguage=en-US&amp;OSUILocale=en-US&amp;InstallationType=Client&amp;OSSkuId=48&amp;App=WU&amp;AppVer=10.0.17134.471&amp;OSArchitecture=AMD64&amp;IsFlightingEnabled=0&amp;TelemetryLevel=1&amp;WuClientVer=10.0.17134.471&amp;OSVersion=10.0.17134.472&amp;DeviceFamily=Windows.Desktop</deviceAttributes></GetExtendedUpdateInfo2></s:Body></s:Envelope>'''


def resolve(update_id):
    """The package's download URL and SHA-1 digest (bytes), from Windows Update over pinned HTTPS."""
    if not UPDATE_ID.fullmatch(update_id):
        raise RuntimeError('Invalid Windows Update identity.')
    try:
        with fetch(FE3_URL, context=microsoft_context(), data=fe3_request(update_id).encode(),
                   headers={'Content-Type': 'application/soap+xml; charset=utf-8'}, timeout=45) as response:
            document = ET.fromstring(response.read(4 * 1024 * 1024))
    except (OSError, ET.ParseError) as error:
        raise RuntimeError('Windows Update did not answer for this build: ' + str(error)[:200]) from error
    ns = {'wu': 'http://www.microsoft.com/SoftwareDistribution/Server/ClientWebService'}
    for location in document.iterfind('.//wu:FileLocation', ns):
        url = location.findtext('wu:Url', namespaces=ns) or ''
        digest = location.findtext('wu:FileDigest', namespaces=ns) or ''
        parsed = urllib.parse.urlparse(url)
        # The package itself; the other file listed is its separate block map.
        if parsed.scheme in ('http', 'https') and parsed.hostname == 'tlu.dl.delivery.mp.microsoft.com':
            try:
                sha1 = base64.b64decode(digest, validate=True)
            except ValueError:
                sha1 = b''
            if len(sha1) != 20:
                raise RuntimeError('Windows Update gave no usable digest for this build.')
            return url, sha1
    raise RuntimeError('Windows Update no longer offers this build.')


def download_file(url, destination, sha1):
    digest = hashlib.sha1()
    with fetch(url, timeout=60) as response, open(destination, 'wb') as output:
        total = int(response.headers.get('Content-Length') or 0)
        done, reported = 0, 0.0
        progress('downloading', 0, total)
        while chunk := response.read(1024 * 1024):
            output.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if time.monotonic() - reported > 0.25:
                progress('downloading', done, total)
                reported = time.monotonic()
        progress('downloading', done, total)
    if digest.digest() != sha1:
        raise RuntimeError('The downloaded package does not match the digest Windows Update gave for it. Retry.')


# ---------------------------------------------------------------- packages

def package_name(name):
    """A zip member's real name: Appx packages percent-encode some characters (edit%400.5x.png)."""
    decoded = urllib.parse.unquote(name)
    parts = Path(decoded).parts
    if not parts or decoded.startswith('/') or '..' in parts or '\\' in decoded:
        raise RuntimeError('Unsafe file name in the package: ' + name[:80])
    return decoded


def unpack(appx, destination):
    with zipfile.ZipFile(appx) as archive:
        for member in archive.infolist():
            name = package_name(member.filename)
            target = destination / name
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, open(target, 'wb') as output:
                shutil.copyfileobj(source, output, 1024 * 1024)


def verify_block_map(folder):
    """Every file the package's AppxBlockMap.xml lists, block by block (SHA-256 of each 64 KiB block)."""
    root = ET.parse(folder / 'AppxBlockMap.xml').getroot()
    ns = {'b': root.tag.split('}')[0][1:]} if root.tag.startswith('{') else {'b': ''}
    count = 0
    for entry in root.iterfind('b:File', ns):
        path = folder / package_name(entry.attrib['Name'].replace('\\', '/'))
        blocks = entry.findall('b:Block', ns)
        size = int(entry.attrib['Size'])
        with open(path, 'rb') as file:
            for block in blocks:
                data = file.read(65536)
                if base64.b64decode(block.attrib['Hash']) != hashlib.sha256(data).digest():
                    raise RuntimeError('A package file does not match its block map: ' + entry.attrib['Name'][:80])
            if file.read(1) or path.stat().st_size != size:
                raise RuntimeError('A package file has the wrong size: ' + entry.attrib['Name'][:80])
        count += 1
    return count


def identity(folder):
    manifest = next((folder / name for name in ('AppxManifest.xml', 'appxmanifest.xml') if (folder / name).is_file()), None)
    if manifest is None:
        raise RuntimeError('The package has no AppxManifest.xml.')
    node = ET.parse(manifest).getroot().find('{*}Identity')
    if node is None:
        raise RuntimeError('The package manifest has no identity.')
    return node.attrib


def remote_member(url, member):
    """One member of a remote zip, read with HTTP range requests (the end of central directory, then the member)."""
    def ranged(start, end):
        with fetch(url, headers={'Range': 'bytes=%d-%d' % (start, end)}) as response:
            if response.status != 206:
                raise RuntimeError('The framework download does not support partial reads.')
            total = int(response.headers['Content-Range'].rsplit('/', 1)[1])
            return response.read(), total
    tail, total = ranged(0, 0)
    tail, _ = ranged(max(0, total - 65557), total - 1)
    end = tail.rfind(b'PK\x05\x06')
    if end < 0:
        raise RuntimeError('The framework archive has no central directory.')
    entries, size, offset = struct.unpack('<HII', tail[end + 10:end + 20])
    directory, _ = ranged(offset, offset + size - 1)
    position = 0
    for _ in range(entries):
        # central directory header from its version field: method, sizes, name/extra/comment lengths, local offset
        (method, csize, _usize, nlen, xlen, clen, local) = struct.unpack('<6xH8xIIHHH8xI', directory[position + 4:position + 46])
        name = directory[position + 46:position + 46 + nlen].decode()
        position += 46 + nlen + xlen + clen
        if name != member:
            continue
        header, _ = ranged(local, local + 29)
        nlen2, xlen2 = struct.unpack('<HH', header[26:30])
        start = local + 30 + nlen2 + xlen2
        data, _ = ranged(start, start + csize - 1)
        if method == 8:
            data = zlib.decompress(data, -15)
        elif method != 0:
            raise RuntimeError('Unsupported compression in the framework archive.')
        return data
    raise RuntimeError('The framework archive no longer contains ' + member)


def vclibs():
    """Microsoft's x64 VC++ framework package, checked against its pinned SHA-256; fetched once."""
    path = STATE / 'frameworks' / Path(VCLIBS['member']).name
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == VCLIBS['sha256']:
        return path
    print('Fetching Microsoft\'s VC++ runtime framework (Microsoft.VCLibs.140.00, x64)…', flush=True)
    data = remote_member(VCLIBS['archive'], VCLIBS['member'])
    if hashlib.sha256(data).hexdigest() != VCLIBS['sha256']:
        raise RuntimeError('Microsoft\'s VC++ framework package does not match its pinned checksum.')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def add_frameworks(folder):
    """The app's framework DLLs beside its executable, where Windows' package graph would put them in its path."""
    with tempfile.TemporaryDirectory(dir=STATE) as staging:
        unpack(vclibs(), Path(staging))
        for dll in Path(staging).glob('*.dll'):
            if not (folder / dll.name).exists():
                shutil.copy2(dll, folder / dll.name)


def executable(folder):
    """The game's executable, as the package manifest names it: Minecraft.Windows.exe since 1.x, and
    Minecraft.Win10.DX11.exe in the 0.x Windows 10 Edition Beta builds. Only a plain .exe in the build folder."""
    folder = Path(folder)
    try:
        manifest = next((folder / n for n in ('AppxManifest.xml', 'appxmanifest.xml') if (folder / n).is_file()), None)
        applications = ET.parse(manifest).getroot().iterfind('.//{*}Application') if manifest else ()
        names = [a.attrib.get('Executable', '') for a in applications]
    except (OSError, ET.ParseError):
        names = []
    for name in names + ['Minecraft.Windows.exe']:
        if (name and Path(name).name == name and name.lower().endswith('.exe') and not name.startswith('.')
                and (folder / name).is_file()):
            return name
    return None


def record(path):
    path = Path(path)
    try:
        marker = json.loads((path / MARKER).read_text())
        name = executable(path)
        if name is None:
            return None
        return {'path': str(path), 'version': marker['version'], 'packageVersion': marker['packageVersion'],
                'edition': EDITION, 'executable': name}
    except (OSError, ValueError, KeyError):
        return None


def installed():
    return [r for path in sorted(GAMES.glob('build-*')) if (r := record(path))] if GAMES.is_dir() else []


def download(version, xodus, env):
    """Verify ownership, then fetch, verify and unpack one Windows 10 Edition build. Returns its folder."""
    progress('preparing')
    builds = catalogue()
    if version == 'latest' and builds:
        version = builds[0]['version']
    entry = next((e for e in builds if e['version'] == version), None)
    if entry is None:
        raise RuntimeError('Windows 10 Edition ' + version + ' is not in the list of builds Windows Update offers.')
    existing = next((r for r in installed() if r['version'] == version), None)
    if existing:
        print('Already installed:', existing['path'], flush=True)
        return Path(existing['path'])
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    GAMES.mkdir(parents=True, exist_ok=True)
    verify_ownership(xodus, env)
    url, sha1 = resolve(entry['updateId'])
    with tempfile.TemporaryDirectory(prefix='.download-', dir=GAMES) as temporary:
        appx = Path(temporary) / 'package.appx'
        print('Downloading Minecraft for Windows 10 ' + version + ' from Windows Update…', flush=True)
        download_file(url, appx, sha1)
        progress('verifying')
        game = Path(temporary) / 'game'
        unpack(appx, game)
        appx.unlink()
        attributes = identity(game)
        if attributes.get('Name') != PACKAGE_NAME or attributes.get('ProcessorArchitecture', '').lower() != 'x64':
            raise RuntimeError('Windows Update delivered a different package than Minecraft for Windows 10 (x64).')
        files = verify_block_map(game)
        print('Verified', files, 'package files against the package\'s block map.', flush=True)
        add_frameworks(game)
        (game / MARKER).write_text(json.dumps({'version': version, 'packageVersion': attributes.get('Version'),
                                               'updateId': entry['updateId'], 'sha1': sha1.hex()}, indent=2) + '\n')
        destination = GAMES / ('build-' + version)
        game.rename(destination)
    progress('complete')
    print('Downloaded:', destination, flush=True)
    emit(type='installed-build', build=record(destination))
    return destination


# ---------------------------------------------------------------- launch

def gptk_root(backend):
    from launcher_graphics import bundled_gptk
    return bundled_gptk(stable=backend == 'd3dmetal-gptk3')


def runtime_folder(backend):
    """D3DMetal's DLL folder (searched before Wine's own) for this launch: GPTK's files plus the UWP DLLs, as links."""
    gptk = gptk_root(backend)
    overlay = OVERLAY / 'x86_64-windows'
    if not (overlay / 'twinapi.appcore.dll').is_file():
        raise RuntimeError('The UWP DLLs are missing from this build: ' + str(overlay))
    folder = STATE / 'runtime' / backend
    if folder.exists():
        shutil.rmtree(folder)
    for sub in ('x86_64-windows', 'x86_64-unix'):
        (folder / 'wine' / sub).mkdir(parents=True)
        source = gptk / 'wine' / sub
        for item in source.iterdir() if source.is_dir() else ():
            (folder / 'wine' / sub / item.name).symlink_to(item)
    for dll in overlay.glob('*.dll'):
        link = folder / 'wine/x86_64-windows' / dll.name
        if not link.exists():
            link.symlink_to(dll)
    # A builtin found here looks for its Unix library beside it: the runtime's own, built from the same source.
    wine_unix = engine_root(ENGINE) / 'lib/wine/x86_64-unix'
    for dll in overlay.glob('*.dll'):
        unixlib = wine_unix / (dll.stem + '.so')
        link = folder / 'wine/x86_64-unix' / unixlib.name
        if unixlib.is_file() and not link.exists():
            link.symlink_to(unixlib)
    (folder / 'external').symlink_to(gptk / 'external')
    return folder


def launch_environment(backend, prefix):
    import launcher_graphics as graphics
    plan = graphics.runtime_plan(backend)
    if not plan['available']:
        raise RuntimeError('This build\'s D3DMetal is incomplete: ' + ', '.join(plan['missing'][:3]))
    folder = runtime_folder(backend)
    environment = {key: value for key, value in os.environ.items() if not key.startswith(('WINE', 'DYLD_'))}
    environment.update(plan['environment'])
    environment.update(WINEPREFIX=str(prefix), D3DMETAL_RUNTIME_DIR=str(folder),
                       WINEDLLPATH_PREPEND=str(folder / 'wine'),
                       # Minecraft for Windows 10 is native C++: no Wine Mono or Gecko (whose installers would prompt), as for GDK.
                       WINEDLLOVERRIDES=';'.join(plan['overrides'] + ['winemenubuilder.exe=d', 'mscoree,mshtml=d']),
                       WINEDEBUG=os.environ.get('BOM_UWP_WINEDEBUG', '-all,err+twinapi'))
    return environment


def register(wine, environment):
    names = sorted(dll.name for dll in (OVERLAY / 'x86_64-windows').glob('*.dll')
                   if dll.stem.startswith(('twinapi.', 'windows.', 'wintypes', 'cryptowinrt', 'threadpoolwinrt',
                                           'coremessaging', 'msxml', 'wpnapps')))
    subprocess.run([str(wine), 'regsvr32', '/s', *names], env=environment, check=False, timeout=600,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def prefix_for(profile):
    return STATE / 'prefixes' / re.sub(r'[^A-Za-z0-9._-]', '_', profile)


def prefixes():
    """Every Windows 10 Edition prefix, for scrubbing sign-in leftovers (launcher_xbox.sign_out)."""
    folder = STATE / 'prefixes'
    return sorted(path for path in folder.iterdir() if (path / 'system.reg').is_file()) if folder.is_dir() else []


def prepare_prefix(profile, backend=None):
    """The profile's Windows 10 Edition prefix, created or brought up to date with these UWP DLLs."""
    backend = backend if backend in BACKENDS else DEFAULT_BACKEND
    prefix = prefix_for(profile)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    environment = launch_environment(backend, prefix)
    wine = engine_root(ENGINE) / 'bin/wine'
    stamp = prefix / '.blockintosh-uwp-overlay'
    overlay_id = (OVERLAY / 'overlay.json').read_text() if (OVERLAY / 'overlay.json').is_file() else ''
    if not stamp.is_file() or stamp.read_text() != overlay_id:
        print('Preparing the Windows 10 Edition prefix (the first time takes a few minutes)…', flush=True)
        subprocess.run([str(wine), 'wineboot', '-u'], env=environment, check=True, timeout=900,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        register(wine, environment)
        stamp.write_text(overlay_id)
    return prefix


def install_gdk_runtime(prefix):
    """WineGDK's xgameruntime and the Xbox threading delegate, as GDK launches install them. twinapi.appcore signs
    the account in through them (patches/uwp 0003, docs/uwp-account-bridge.md)."""
    from prefix_setup import install_dll
    from threading_runtime import verify_delegate
    system = prefix / 'drive_c/windows/system32'
    install_dll(ROOT / 'artifacts/gdk-build/xgameruntime.dll', system / 'xgameruntime.dll')
    install_dll(verify_delegate(), system / 'xgameruntime.dll.threading')


def launch_licence(xodus, env):
    """Whether Microsoft's licensing service issues the profile's Store account a Minecraft for Windows licence right
    now (verify_ownership). The game is told it is licensed only then; any failure (an offline profile, an account
    that doesn't own the game, no network) leaves it unlicensed, as before, and the launch goes on."""
    try:
        verify_ownership(xodus, env)
        return True
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print('No Store licence for this launch: ' + str(error).split(' (')[0] + '.', flush=True)
        return False


def play(game, profile, backend=None, preauth=None, licensed=False):
    """Run a Windows 10 Edition build. preauth is the Windows-title sign-in (WINEGDK_PREAUTH_DEVICE) that
    launcher_xbox.prepare_launch made for the profile's account; without it the game stays signed out. licensed is
    launch_licence's answer for this launch; the 0.x builds quit without a licence."""
    from launcher_process import run_streamed
    game = Path(game).resolve()
    build = record(game)
    if build is None:
        raise RuntimeError('Select an installed Windows 10 Edition build.')
    if backend not in BACKENDS:
        # FEX's Wine can't load the x86_64 UWP DLLs and Mullion's DLL search doesn't reach them (docs/uwp-feasibility.md)
        if backend:
            print('Windows 10 Edition runs on Rosetta with GPTK 4 or GPTK 3; using GPTK 3 instead of ' + backend + '.',
                  flush=True)
        backend = DEFAULT_BACKEND
    prefix = prepare_prefix(profile, backend)
    environment = launch_environment(backend, prefix)
    wine = engine_root(ENGINE) / 'bin/wine'
    if preauth:
        install_gdk_runtime(prefix)
        environment['WINEGDK_PREAUTH_DEVICE'] = preauth
        environment['WINEDLLOVERRIDES'] += ';xgameruntime=n,b'
    environment.pop('BLOCKINTOSH_STORE_LICENCE', None)
    if licensed:
        environment['BLOCKINTOSH_STORE_LICENCE'] = 'verified'   # read by twinapi.appcore (patches/uwp 0009)
    runner = hosted(wine, environment, profile, game)
    print('Starting Minecraft for Windows 10 ' + build['version'] + ' (' + backend + ', ' +
          ('signed in to Xbox' if preauth else 'offline: no Xbox account for this profile') +
          (', with the Store licence verified for this account' if licensed else ', with no Store licence') + ').',
          flush=True)
    import launcher_quit
    launcher_quit.consume(prefix)   # forget an earlier quit request
    code = run_streamed([str(runner), str(game / build['executable'])], env=environment, cwd=str(game))
    if launcher_quit.consume(prefix):
        print('Minecraft quit with the quit shortcut; its Wine session was stopped.', flush=True)
        return 0
    return code


def hosted(wine, environment, profile, game):
    """The program that runs the game: the native Windows 10 Edition host (its own Dock app with Game Mode, as GDK
    builds have), with Blockintosh's overlay and quit shortcuts (Cmd+Opt+Q, D-Pad Up + Y), or plain Wine when the
    host isn't built (a source checkout without scripts/build-game-host.py)."""
    import launcher_game_host
    import launcher_overlay
    import launcher_video
    try:
        host = launcher_game_host.executable(wine, launcher_game_host.UWP_BUNDLE)
    except RuntimeError as error:
        print('Running under plain Wine: ' + str(error).split('\n')[0], flush=True)
        return wine
    environment['BOM_GAME_HOST_EXEC'] = str(host)
    environment['BOM_WINE_EXEC'] = str(wine)   # the quit shortcut stops the prefix with this Wine's wineserver
    environment['BOM_GAME_DIR'] = str(game)    # libBlockintoshMetal's overlay and quit shortcuts start only for a game
    launcher_game_host.prepare_session(wine, environment)
    launcher_overlay.configure_launch(profile, environment)
    if launcher_video.HELPER.is_file():
        environment['DYLD_INSERT_LIBRARIES'] = str(launcher_video.HELPER)
    print('Native Minecraft for Windows 10 game host: Game Mode support declared; Cmd+Opt+Q quits.', flush=True)
    return host
