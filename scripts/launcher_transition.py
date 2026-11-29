"""A restorable snapshot whenever a different Blockintosh opens the player's data.

Every Blockintosh build uses the same data folder (~/Library/Application Support/BedrockOnMacOS), whether it is a
release, a test build or a prototype, ad hoc or Developer ID signed. The first time a build with a different identity
(bundle identifier, version, build, channel or signing authority) runs a command, this keeps a copy of what a newer
launcher may rewrite: the launcher's own state files (account selection, profiles, settings) and every Wine prefix's
registry hives, which a newer Wine upgrades in place. Worlds, packs and games are not copied: launcher updates don't
change them. Credentials are not copied either: they stay in the Keychain, and account folders' secret files stay where
they are.

`transition-list` shows the snapshots, newest first. `transition-restore --snapshot NAME` first snapshots the current
state, then puts the files back. The newest five snapshots are kept.
"""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import time

from launcher_paths import DATA, ROOT, PACKAGED, USER_STORAGE

BACKUPS = DATA / 'transition-backups'
IDENTITY = DATA / 'launcher-identity.json'
KEEP = 5
# The launcher's state files, relative to the data folder. Registry hives are added per prefix.
STATE_GLOBS = ('*.json', 'accounts/*/account.json', 'accounts/*/gamerpic.json', 'profiles/*/*.json',
               'default/*.json', 'runtimes/*/installation.json')
PREFIX_GLOBS = ('default/prefixes/*', 'profiles/*/prefixes/*', 'uwp/prefixes/*')
PREFIX_FILES = ('system.reg', 'user.reg', 'userdef.reg', '.update-timestamp', '.blockintosh-engine.json',
                '.blockintosh-graphics.json')


def _app():
    """The .app this backend runs from, if packaged."""
    # ROOT is <App>.app/Contents/Resources/backend
    return ROOT.parents[2] if PACKAGED and ROOT.name == 'backend' and ROOT.parents[2].suffix == '.app' else None


def _signing_authority(app):
    result = subprocess.run(['/usr/bin/codesign', '-dvv', str(app)], capture_output=True, text=True, timeout=30)
    authority = next((line.split('=', 1)[1] for line in result.stderr.splitlines() if line.startswith('Authority=')), None)
    if authority:
        return authority
    return 'ad hoc' if 'Signature=adhoc' in result.stderr else 'unsigned'


def identity():
    """What tells one Blockintosh build from another, cached by the files it comes from (codesign is slow)."""
    app = _app()
    bundle = ROOT / 'bundle.json'
    sources = [path for path in (bundle, app / 'Contents/Info.plist' if app else None,
                                 app / 'Contents/_CodeSignature/CodeResources' if app else None) if path and path.is_file()]
    key = hashlib.sha256(b''.join(str(p).encode() + p.read_bytes() for p in sources)).hexdigest()
    try:
        cached = json.loads(IDENTITY.read_text())
        if cached.get('key') == key:
            return cached['identity'], key
    except (OSError, ValueError, KeyError):
        pass
    manifest = json.loads(bundle.read_text()) if bundle.is_file() else {}
    info = plistlib.loads((app / 'Contents/Info.plist').read_bytes()) if app else {}
    value = {'bundleIdentifier': info.get('CFBundleIdentifier', 'source checkout'),
             'version': manifest.get('version'), 'build': manifest.get('build'), 'channel': manifest.get('channel'),
             'signing': _signing_authority(app) if app else 'source checkout', 'app': str(app) if app else str(ROOT)}
    return value, key


def _files():
    found = set()
    for pattern in STATE_GLOBS:
        found.update(path for path in DATA.glob(pattern) if path.is_file() and not path.is_symlink())
    for pattern in PREFIX_GLOBS:
        for prefix in DATA.glob(pattern):
            if (prefix / 'system.reg').is_file():
                found.update(prefix / name for name in PREFIX_FILES if (prefix / name).is_file())
    found.discard(IDENTITY)
    return sorted(found)


def snapshot(reason, before=None, after=None):
    """Copy the state files into a new snapshot; returns its folder."""
    BACKUPS.mkdir(parents=True, exist_ok=True, mode=0o700)
    name = time.strftime('%Y%m%d-%H%M%S', time.gmtime()) + '-' + reason
    folder = BACKUPS / name
    suffix = 1
    while folder.exists():
        suffix += 1
        folder = BACKUPS / (name + '-' + str(suffix))
    staging = BACKUPS / ('.' + folder.name)
    staging.mkdir(mode=0o700)
    files = {}
    for path in _files():
        relative = path.relative_to(DATA).as_posix()
        target = staging / 'files' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        files[relative] = hashlib.sha256(target.read_bytes()).hexdigest()
    (staging / 'manifest.json').write_text(json.dumps({'reason': reason, 'created': time.time(), 'from': before,
                                                       'to': after, 'files': files}, indent=2) + '\n')
    staging.rename(folder)
    for old in snapshots()[KEEP:]:
        shutil.rmtree(BACKUPS / old['name'], ignore_errors=True)
    return folder


def snapshots():
    found = []
    for folder in BACKUPS.iterdir() if BACKUPS.is_dir() else ():
        try:
            manifest = json.loads((folder / 'manifest.json').read_text())
        except (OSError, ValueError):
            continue
        found.append({'name': folder.name, 'reason': manifest.get('reason'), 'created': manifest.get('created'),
                      'from': manifest.get('from'), 'to': manifest.get('to'), 'files': len(manifest.get('files', {}))})
    return sorted(found, key=lambda item: item['created'] or 0, reverse=True)


def check():
    """Snapshot before a launcher with a different identity changes anything. Cheap when nothing changed."""
    if not USER_STORAGE or not DATA.is_dir():
        return None
    current, key = identity()
    try:
        recorded = json.loads(IDENTITY.read_text())
    except (OSError, ValueError):
        recorded = None
    previous = recorded.get('identity') if isinstance(recorded, dict) else None
    made = None
    if previous != current and _files():
        made = snapshot('before-' + str(current.get('version')) + '-' + str(current.get('build')), previous, current)
    if previous != current or not isinstance(recorded, dict) or recorded.get('key') != key:
        temporary = IDENTITY.with_name('.launcher-identity.json.tmp')
        temporary.write_text(json.dumps({'key': key, 'identity': current}, indent=2) + '\n')
        temporary.replace(IDENTITY)
    return made


def restore(name):
    """Put a snapshot's files back, after snapshotting the current state. Close Minecraft first."""
    folder = BACKUPS / name
    if Path(name).name != name or not (folder / 'manifest.json').is_file():
        raise RuntimeError('No transition snapshot named ' + name)
    manifest = json.loads((folder / 'manifest.json').read_text())
    for relative, expected in manifest['files'].items():
        source = folder / 'files' / relative
        if Path(relative).is_absolute() or '..' in Path(relative).parts or not source.is_file():
            raise RuntimeError('The snapshot is damaged: ' + relative)
        if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise RuntimeError('The snapshot is damaged: ' + relative)
    current, _ = identity()
    safety = snapshot('before-restore', current, manifest.get('from'))
    for relative in manifest['files']:
        target = DATA / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name('.' + target.name + '.restore')
        shutil.copy2(folder / 'files' / relative, temporary)
        os.replace(temporary, target)
    return safety
