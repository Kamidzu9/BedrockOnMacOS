#!/usr/bin/env python3
"""Create an isolated, self-contained authentication test app from an existing app."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
from launcher_paths import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]


def unsigned_digest(path):
    # Signing the outer app changes the main executable's signature resource
    # slot. Compare the code after removing signatures from disposable copies.
    with tempfile.TemporaryDirectory(prefix='blockintosh-auth-code-') as folder:
        copied = Path(folder) / 'launcher'
        shutil.copy2(path, copied)
        subprocess.run(['/usr/bin/codesign', '--remove-signature', str(copied)], check=True, capture_output=True)
        return hashlib.sha256(copied.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-app', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/Blockintosh Unified Auth.app')
    args = parser.parse_args()
    base = args.base_app.resolve(); output = args.output.resolve()
    if output.exists() or output == base or output.suffix != '.app':
        parser.error('Choose a new .app path; an existing application will not be replaced.')
    source = ROOT / 'artifacts/unified-auth'
    required = ['BlockintoshAuth', 'blockintosh-engine', 'blockintosh-core']
    if not all((source / name).is_file() for name in required):
        parser.error('Build the unified auth vault and core first.')
    launcher = source / 'BedrockOnMacOS'
    record_path = source / 'launcher-build.json'
    if not launcher.is_file() or not record_path.is_file():
        parser.error('Build the unified-auth launcher UI first with build-unified-auth-launcher.py.')
    launcher_build = json.loads(record_path.read_text())
    if (hashlib.sha256(launcher.read_bytes()).hexdigest() != launcher_build['sha256'] or
        any(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest
            for name, digest in launcher_build['inputs'].items())):
        parser.error('The experimental launcher source changed; rebuild it before packaging.')
    backend_base = base / 'Contents/Resources/backend'
    if not (backend_base / 'bundle.json').is_file(): parser.error('Use a self-contained base application.')
    base_manifest = json.loads((backend_base / 'bundle.json').read_text())
    if base_manifest.get('engine') != ENGINE_VERSION:
        parser.error('Use a base application with the current pinned Wine runtime: ' + ENGINE_VERSION)
    subprocess.run(['/bin/cp', '-cR', str(base), str(output)], check=True)
    contents = output / 'Contents'; backend = contents / 'Resources/backend'
    shutil.copy2(launcher, contents / 'MacOS/BedrockOnMacOS')
    for file in (ROOT / 'scripts').glob('*.py'):
        if file.name.startswith('launcher_') or (backend / 'scripts' / file.name).is_file():
            shutil.copy2(file, backend / 'scripts' / file.name)
    destination = backend / 'artifacts/unified-auth'; destination.mkdir(parents=True, exist_ok=True)
    for name in required: shutil.copy2(source / name, destination / name)
    # An accidentally disabled feature flag must not leave an old auth binary
    # available as an unnoticed fallback inside this candidate.
    (backend / 'upstream/xodus/target/release/xodus-cli').unlink(missing_ok=True)
    manifest = json.loads((backend / 'bundle.json').read_text())
    manifest.update(unifiedAuth=True, unifiedAuthProtocol=1, minimumMacOS='15.4')
    (backend / 'bundle.json').write_text(json.dumps(manifest, indent=2) + '\n')
    info = plistlib.loads((contents / 'Info.plist').read_bytes())
    for key in list(info):
        if key.startswith('SU') or key in ('BlockintoshCanonicalAppName', 'CFBundleURLTypes',
            'CFBundleDocumentTypes', 'UTExportedTypeDeclarations', 'UTImportedTypeDeclarations'):
            del info[key]
    info.update(CFBundleIdentifier='dev.blockintosh.unified-auth-test', CFBundleName='Blockintosh Unified Auth',
                CFBundleDisplayName='Blockintosh Unified Auth', BlockintoshReleaseChannel='development',
                BlockintoshLocalTestCandidate=True, BlockintoshUnifiedAuth=True,
                LSMinimumSystemVersion='15.4',
                # The engine finds a phone for passkey sign-in over Bluetooth; macOS
                # attributes that access to this app and requires a usage string.
                NSBluetoothAlwaysUsageDescription='Blockintosh uses Bluetooth to find your phone when you sign in to Microsoft with a passkey saved on it.',
                LSEnvironment={**info.get('LSEnvironment', {}), 'BOM_UNIFIED_AUTH': '1'})
    (contents / 'Info.plist').write_bytes(plistlib.dumps(info))
    # Ship the complete corresponding engine source without toolchain/cache data.
    corresponding = backend / 'sources/blockintosh-core'; corresponding.mkdir(parents=True, exist_ok=True)
    for path in (source / 'source').iterdir():
        if path.name in ('target', '.git'): continue
        if path.is_dir(): shutil.copytree(path, corresponding / path.name, dirs_exist_ok=True)
        else: shutil.copy2(path, corresponding / path.name)
    shutil.copy2(ROOT / 'THIRD_PARTY_NOTICES.md', backend / 'THIRD_PARTY_NOTICES.md')
    shutil.copy2(ROOT / 'LICENSE', backend / 'LICENSE')
    shutil.copy2(ROOT / 'docs/unified-auth-handoff.md', destination / 'HANDOFF.md')
    shutil.copy2(ROOT / 'docs/unified-auth.md', destination / 'README.md')
    record = {'baseApplication': str(base), 'unifiedAuth': True,
              'launcherBuildSHA256': launcher_build['sha256'],
              'launcherUnsignedSHA256': unsigned_digest(launcher),
              'dataDirectory': '~/Library/Application Support/Blockintosh-UnifiedAuth-Test',
              'liveAccountValidated': False,
              'credentialContinuityValidated': False,
              'binaries': {name: hashlib.sha256((destination / name).read_bytes()).hexdigest() for name in required}}
    (destination / 'candidate.json').write_text(json.dumps(record, indent=2) + '\n')
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(output)], check=True)
    subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(output)], check=True)
    if unsigned_digest(contents / 'MacOS/BedrockOnMacOS') != record['launcherUnsignedSHA256']:
        raise RuntimeError('The packaged launcher differs from the freshly built UI.')
    print('Isolated authentication candidate: ' + str(output))


if __name__ == '__main__': main()
