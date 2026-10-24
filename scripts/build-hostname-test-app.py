#!/usr/bin/env python3
"""Make an explicit local test candidate from build 55 and a rebuilt wineboot.

Only wineboot is rebuilt. Preserve the original app's build provenance and
record this candidate's additional patch and binary hashes separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'patches/mcsoda/0014-wineboot-null-canonical-hostname.patch'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-app', type=Path, default=Path('/Applications/Blockintosh.app'))
    parser.add_argument('--wineboot', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/Blockintosh Hostname Test.app')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new candidate path.')
    original = args.base_app / 'Contents/Resources/backend/runtime/wine/lib/wine/x86_64-windows/wineboot.exe'
    if not args.wineboot.is_file() or not original.is_file():
        parser.error('The base runtime and rebuilt wineboot must exist.')
    if digest(original) == digest(args.wineboot):
        parser.error('The supplied wineboot is unchanged.')
    release = json.loads((args.base_app / 'Contents/Resources/backend/release.json').read_text())
    if str(release['build']) != '55':
        parser.error('This test candidate requires the diagnosed build 55 as its base.')
    subprocess.run(['/usr/bin/ditto', str(args.base_app), str(args.output)], check=True)
    contents = args.output / 'Contents'
    backend = contents / 'Resources/backend'
    target = backend / 'runtime/wine/lib/wine/x86_64-windows/wineboot.exe'
    shutil.copy2(args.wineboot, target)
    provenance = {'baseBuild': '55', 'testBuild': '55.4',
                  'patch': str(PATCH.relative_to(ROOT)), 'patchSHA256': digest(PATCH),
                  'originalWinebootSHA256': digest(original), 'winebootSHA256': digest(target),
                  'scope': 'Only wineboot.exe rebuilt; all other binaries from base app'}
    (backend / 'hostname-fix-test.json').write_text(json.dumps(provenance, indent=2) + '\n')
    shutil.copy2(PATCH, backend / PATCH.name)
    for name in ('release.json', 'bundle.json'):
        path = backend / name
        record = json.loads(path.read_text())
        record.update(build='55.4', runtimeFixTest='wineboot-null-canonical-hostname')
        path.write_text(json.dumps(record, indent=2) + '\n')
    info_path = contents / 'Info.plist'
    info = plistlib.loads(info_path.read_bytes())
    info.update(CFBundleIdentifier='dev.bedrockonmacos.launcher.hostname-test',
                CFBundleName='Blockintosh Hostname Test', CFBundleDisplayName='Blockintosh Hostname Test',
                CFBundleVersion='55.4')
    for key in list(info):
        if key.startswith('SU') or key == 'BlockintoshCanonicalAppName':
            del info[key]
    info_path.write_bytes(plistlib.dumps(info))
    inventory = {path.relative_to(backend).as_posix(): digest(path)
                 for path in sorted(backend.rglob('*'))
                 if path.is_file() and not path.is_symlink() and path.name != 'payload-sha256.json'}
    (backend / 'payload-sha256.json').write_text(json.dumps(inventory, indent=2) + '\n')
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(args.output)], check=True)
    subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(args.output)], check=True)
    print(args.output)


if __name__ == '__main__':
    main()
