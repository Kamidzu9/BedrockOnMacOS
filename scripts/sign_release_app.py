#!/usr/bin/env python3
"""Developer ID sign a packaged Blockintosh.app for notarization.

Packaging leaves the launcher, Sparkle, the bundled Python, the unified sign-in programs (BlockintoshAuth and
blockintosh-engine), the Rosetta game hosts and the file picker ad-hoc signed. This signs each of them with the Developer ID identity, hardened runtime and a secure
timestamp, inside out, and then the app itself.

Code that is already signed for distribution is kept exactly as it is: Blockintosh Wine (both runtimes) and the
FEX game hosts carry a Developer ID signature with the provisioning profile behind their cross-architecture
entitlement, which re-signing would drop, and Apple's own GPTK files keep Apple's signature. The Windows 10 Edition
host for FEX is built with the app, so it is signed here like those hosts: with the arm64 Blockintosh Wine's own
provisioning profile, its App ID and the cross-architecture entitlement (Wine execs it with 4K pages).

The backend's payload-sha256.json is rewritten for the binaries this changes, so verify-native-beta.py still
passes on the signed app.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # build_signing, under python3 -I

MACHO_MAGIC = {bytes.fromhex(m) for m in ('feedface', 'feedfacf', 'cefaedfe', 'cffaedfe', 'cafebabe', 'bebafeca')}
BUNDLE_SUFFIXES = ('.app', '.framework', '.xpc', '.bundle', '.appex')

# Fixed Keychain identities (identifier + team): changing one makes macOS ask for Keychain access again.
# BlockintoshAuth owns the 0.7.0+ account vault; blockintosh-engine keeps its name, which is also where WebKit
# keeps the sign-in window's data (launcher_profile_lifecycle.SIGN_IN_WEB_DATA).
KEYCHAIN_CLIENTS = {'xodus-cli': 'dev.bedrockonmacos.xodus', 'BedrockCredentials': 'dev.bedrockonmacos.credentials',
                    'BlockintoshAuth': 'dev.blockintosh.auth', 'blockintosh-engine': 'blockintosh-engine'}

# Wine's loader exceptions, as Blockintosh Wine x86_64 carries them: the Rosetta game hosts are Wine preloaders.
WINE = ['com.apple.security.cs.allow-jit', 'com.apple.security.cs.allow-unsigned-executable-memory',
        'com.apple.security.cs.disable-executable-page-protection', 'com.apple.security.cs.disable-library-validation',
        'com.apple.security.cs.allow-dyld-environment-variables']
# ctypes/cffi need writable executable memory; the launcher scripts set DYLD_* for the Wine processes they start.
PYTHON = ['com.apple.security.cs.allow-unsigned-executable-memory', 'com.apple.security.cs.disable-library-validation',
          'com.apple.security.cs.allow-dyld-environment-variables']


FEX_UWP_HOST = re.compile(r'/artifacts/Minecraft(UWP|Dungeons2?|Legends)FEXGameHost\.app$')
CROSS_ARCHITECTURE = 'com.apple.developer.cross-architecture-support'


def entitlements_for(relative):
    """Hardened-runtime exceptions by path inside the app; everything else gets none."""
    if FEX_UWP_HOST.search(relative):
        return [*WINE, CROSS_ARCHITECTURE]
    if re.search(r'/artifacts/Minecraft(Preview|UWP|Dungeons2?|Legends)?GameHost\.app$', relative):
        return WINE
    if re.search(r'/Python\.framework/Versions/[^/]+/(bin/python3[.0-9]*|Resources/Python\.app)$', relative):
        return PYTHON
    return []


def fex_host_identity(app, team):
    """The arm64 Blockintosh Wine's provisioning profile in the app and its App ID, which must be this team's."""
    profiles = sorted((app / 'Contents/Resources/backend/runtime').glob(
        '*/Blockintosh Wine.app/Contents/embedded.provisionprofile'))
    if len(profiles) != 1:
        raise RuntimeError('Expected one arm64 Blockintosh Wine provisioning profile in the app, found ' + str(len(profiles)))
    decoded = plistlib.loads(subprocess.run(['/usr/bin/security', 'cms', '-D', '-i', str(profiles[0])],
                                            check=True, capture_output=True).stdout)
    appid = decoded['Entitlements']['com.apple.application-identifier']
    if not appid.startswith(team + '.') or decoded['Entitlements'].get(CROSS_ARCHITECTURE) is not True:
        raise RuntimeError('The Blockintosh Wine profile is not this team\'s cross-architecture profile: ' + appid)
    return profiles[0], appid


def codesign_info(path):
    result = subprocess.run(['/usr/bin/codesign', '-dvv', str(path)], capture_output=True, text=True)
    return result.returncode, result.stderr


def distribution_signed(path, team):
    """True for this team's Developer ID with hardened runtime and timestamp, or Apple's own signature."""
    status, info = codesign_info(path)
    if status:
        return False
    if 'Authority=Software Signing' in info and 'Authority=Apple Root CA' in info:
        return True
    return (f'TeamIdentifier={team}' in info and 'Authority=Developer ID Application:' in info
            and 'Timestamp=' in info and re.search(r'flags=0x[0-9a-f]*\([^)]*runtime', info) is not None)


def is_macho(path):
    try:
        with open(path, 'rb') as handle:
            return handle.read(4) in MACHO_MAGIC
    except OSError:
        return False


def bundle_executable(bundle):
    """The main executable codesign signs as part of the bundle, if any."""
    for info in (bundle / 'Contents/Info.plist', bundle / 'Resources/Info.plist', bundle / 'Versions/Current/Resources/Info.plist'):
        if info.is_file():
            name = plistlib.loads(info.read_bytes()).get('CFBundleExecutable')
            if name:
                for candidate in (bundle / 'Contents/MacOS' / name, bundle / 'Versions/Current' / name, bundle / name):
                    if candidate.is_file():
                        return candidate.resolve()
    return None


def plan(app, team):
    """(preserved bundles, items to sign deepest first) for the app."""
    bundles = sorted((p for p in app.rglob('*') if p.is_dir() and not p.is_symlink() and p.suffix in BUNDLE_SUFFIXES),
                     key=lambda p: len(p.parts))
    preserved = []
    for bundle in bundles:
        if any(bundle.is_relative_to(kept) for kept in preserved):
            continue
        if distribution_signed(bundle, team):
            preserved.append(bundle)
    inside_preserved = lambda path: any(path.is_relative_to(kept) for kept in preserved)
    to_sign = [b for b in bundles if not inside_preserved(b)]
    mains = {exe for exe in map(bundle_executable, [*to_sign, app]) if exe}
    loose = []
    for path in app.rglob('*'):
        if path.is_symlink() or not path.is_file() or inside_preserved(path) or not is_macho(path):
            continue
        if path.resolve() in mains or distribution_signed(path, team):
            continue
        loose.append(path)
    items = loose + to_sign + [app]
    # Deepest first; at equal depth loose files before bundles, so a bundle seals what it contains.
    items = sorted(set(items), key=lambda p: (-len(p.parts), p.suffix in BUNDLE_SUFFIXES, str(p)))
    return preserved, items


def sign(path, app, identity, keychain, team=None):
    relative = '/' + path.relative_to(app.parent).as_posix()
    command = ['/usr/bin/codesign', '--force', '--sign', identity, '--timestamp', '--options', 'runtime']
    if keychain:
        command += ['--keychain', keychain]
    if path.name in KEYCHAIN_CLIENTS:
        command += ['--identifier', KEYCHAIN_CLIENTS[path.name]]
    elif path.suffix not in BUNDLE_SUFFIXES:
        # Keep a loose file's identifier, without the hash ad-hoc signing appends to it.
        found = re.search(r'^Identifier=(.+)$', codesign_info(path)[1], re.M)
        if found:
            command += ['--identifier', re.sub(r'-[0-9a-f]{40}$', '', found.group(1))]
    entitlements = entitlements_for(relative)
    values = {key: True for key in entitlements}
    if FEX_UWP_HOST.search(relative):
        if not team:
            raise RuntimeError('Signing the FEX Windows 10 Edition host needs the team ID.')
        profile, appid = fex_host_identity(app, team)
        from build_signing import profile_covers
        if not profile_covers(profile, identity, keychain):
            raise RuntimeError('The signing certificate is not one the Blockintosh Wine provisioning profile lists, so '
                               'macOS would kill the FEX Windows 10 Edition host. Sign with a certificate the profile '
                               'covers, or regenerate the profile to include this one.')
        shutil.copy2(profile, path / 'Contents/embedded.provisionprofile')
        # the profile's App ID: the host signs as the Wine's App, like the Wine archive's FEX hosts
        command += ['--identifier', appid.split('.', 1)[1]]
        values.update({'com.apple.application-identifier': appid, 'com.apple.developer.team-identifier': appid.split('.', 1)[0]})
    handle = None
    if values:
        handle = tempfile.NamedTemporaryFile(suffix='.entitlements', delete=False)
        handle.write(plistlib.dumps(values))
        handle.close()
        command += ['--entitlements', handle.name]
    try:
        for attempt in range(3):  # Apple's timestamp service occasionally times out.
            result = subprocess.run([*command, str(path)], capture_output=True, text=True)
            if result.returncode == 0:
                break
        else:
            raise RuntimeError(f'codesign failed for {relative}: {result.stderr.strip()}')
    finally:
        if handle:
            os.unlink(handle.name)
    return relative, entitlements


def rewrite_inventory(app, changed):
    """Refresh payload-sha256.json for files signing changed; any other difference is an error."""
    backend = app / 'Contents/Resources/backend'
    record = backend / 'payload-sha256.json'
    if not record.is_file():
        return 0
    inventory = json.loads(record.read_text())
    updated = 0
    for name, expected in inventory.items():
        path = backend / name
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            if path.resolve() not in changed:
                raise RuntimeError(f'{name} does not match payload-sha256.json and was not re-signed.')
            inventory[name] = actual
            updated += 1
    record.write_text(json.dumps(inventory, indent=2) + '\n')
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('app', type=Path)
    parser.add_argument('--identity', required=True, help='Developer ID Application identity (name or SHA-1)')
    parser.add_argument('--team', required=True, help='Team ID the identity and the kept signatures belong to')
    parser.add_argument('--keychain', help='Keychain holding the identity')
    parser.add_argument('--dry-run', action='store_true', help='Print what would be signed and kept')
    args = parser.parse_args()
    app = args.app.resolve()
    preserved, items = plan(app, args.team)
    for kept in preserved:
        print('keep  ', kept.relative_to(app.parent))
    if args.dry_run:
        for item in items:
            relative = '/' + item.relative_to(app.parent).as_posix()
            print('sign  ', relative.lstrip('/'), ' '.join(e.rsplit('.', 1)[1] for e in entitlements_for(relative)))
        return
    # Re-signing the inventoried backend binaries first, then the inventory, then the bundles that seal it.
    backend = app / 'Contents/Resources/backend'
    changed = set()
    inventory_done = False
    for item in items:
        if not inventory_done and backend.is_relative_to(item):
            print(f'payload-sha256.json: {rewrite_inventory(app, changed)} entries refreshed', flush=True)
            inventory_done = True
        relative, entitlements = sign(item, app, args.identity, args.keychain, args.team)
        if item.is_file():
            changed.add(item.resolve())
        elif item.suffix in BUNDLE_SUFFIXES:
            changed.update(p.resolve() for p in item.rglob('*') if p.is_file() and not p.is_symlink())
        print('signed', relative.lstrip('/'), ' '.join(e.rsplit('.', 1)[1] for e in entitlements), flush=True)
    subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', '--verbose=2', str(app)], check=True)
    # Nothing ad-hoc or unsigned may remain anywhere in the app.
    leftovers = [p for p in app.rglob('*') if not p.is_symlink() and p.is_file() and is_macho(p)
                 and not distribution_signed(p, args.team)]
    if leftovers:
        raise RuntimeError('Not signed for distribution:\n' + '\n'.join(str(p.relative_to(app.parent)) for p in leftovers))
    print(f'{app.name}: {len(items)} items signed, {len(preserved)} bundles kept, every Mach-O signed for distribution')


if __name__ == '__main__':
    main()
