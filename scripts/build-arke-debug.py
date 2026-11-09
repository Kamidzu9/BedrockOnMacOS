#!/usr/bin/env python3
"""Package an Arke bridge derivative of an existing feature-debug app.

The launcher executable and both signed Wine runtimes are inherited unchanged.
Only the Python handoff, import proxy and debug metadata differ from the base.
"""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    with Path(path).open('rb') as source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
        return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-app', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New test delivery directory')
    args = parser.parse_args()
    base, out = args.base_app.resolve(), args.output.resolve()
    if out.exists():
        raise RuntimeError('Choose a fresh output directory.')
    base_info = plistlib.loads((base / 'Contents/Info.plist').read_bytes())
    if base_info.get('BlockintoshFeatureDebugBuild') is not True:
        raise RuntimeError('The base must be a feature-debug build.')
    # Refuse a stale proxy after edits to its source.
    proxy_root = ROOT / 'artifacts/arke-bridge'
    record = json.loads((proxy_root / 'arke-bridge-debug.json').read_text())
    source_pins = {str(p.relative_to(ROOT)): sha(p) for p in (ROOT / 'native/arke_bridge').glob('*') if p.is_file()}
    if record.get('sourceSHA256') != source_pins or record['proxySHA256'] != sha(proxy_root / 'bomarkehk.dll'):
        raise RuntimeError('Rebuild the Arke bridge before packaging.')
    out.mkdir(parents=True)
    app = out / 'Blockintosh-Arke-Debug-build79.1.app'
    shutil.copytree(base, app, symlinks=True,
                    ignore=lambda folder, names: {'.DS_Store', '__pycache__'}.intersection(names))
    print('Copied base debug app.', flush=True)
    contents = app / 'Contents'
    backend = contents / 'Resources/backend'
    for name in ('launcher_arke_bridge.py', 'wine-handoff.py', 'launcher_diagnostics.py'):
        shutil.copy2(ROOT / 'scripts' / name, backend / 'scripts' / name)
    (backend / 'artifacts/arke-bridge').mkdir(exist_ok=True)
    shutil.copy2(proxy_root / 'bomarkehk.dll', backend / 'artifacts/arke-bridge/bomarkehk.dll')
    shutil.copy2(proxy_root / 'arke-bridge-debug.json', backend / 'arke-bridge-debug.json')
    manifest = json.loads((backend / 'bundle.json').read_text())
    manifest.update(build='79.1', arkeBridgeDebug=True, featureDebugBuild=True, localTestCandidate=True)
    (backend / 'bundle.json').write_text(json.dumps(manifest, indent=2) + '\n')
    release = json.loads((backend / 'release.json').read_text())
    release.update(build='79.1', channel='development')
    (backend / 'release.json').write_text(json.dumps(release, indent=2) + '\n')
    info = dict(base_info)
    for key in list(info):
        if key.startswith('SU') or key == 'BlockintoshCanonicalAppName':
            del info[key]
    info.update(CFBundleIdentifier='dev.bedrockonmacos.launcher.arke-debug', CFBundleName='Blockintosh Arke Debug',
                CFBundleDisplayName='Blockintosh Arke Debug', CFBundleVersion='79.1',
                BlockintoshArkeBridgeDebugBuild=True, BlockintoshReleaseChannel='development')
    (contents / 'Info.plist').write_bytes(plistlib.dumps(info))
    shutil.copy2(ROOT / 'docs/arke-arm64ec/client-bridge-debug.md', out / 'README.md')
    tests = out / 'ABI-Probe'
    tests.mkdir()
    probe = ROOT / 'artifacts/arke-arm64ec/session-build'
    probe_record = json.loads((probe / 'build-validation.json').read_text())
    if any(sha(ROOT / name) != digest for name, digest in probe_record['sourceSHA256'].items()):
        raise RuntimeError('Rebuild the ABI probe before packaging.')
    for name in ('arm64ec_hook_probe.exe', 'arm64ec_hook_target.dll', 'build-validation.json'):
        shutil.copy2(probe / name, tests / name)
    shutil.copy2(ROOT / 'scripts/probe-arm64ec-hooks.py', tests / 'probe-arm64ec-hooks.py')
    shutil.copy2(ROOT / 'artifacts/arke-arm64ec/minhook/LICENSE.txt', tests / 'MinHook-LICENSE.txt')
    command = out / 'Run-ABI-Probe.command'
    command.write_text('''#!/bin/zsh
set -u
test_dir="${0:A:h}"
wine_path="$test_dir/Blockintosh-Arke-Debug-build79.1.app/Contents/Resources/backend/runtime/blockintosh-wine-2.0/bin/wine"
/usr/bin/python3 "$test_dir/ABI-Probe/probe-arm64ec-hooks.py" --wine "$wine_path" --binaries "$test_dir/ABI-Probe" --output "$test_dir/ABI-Results"
probe_code=$?
print "Result saved to $test_dir/ABI-Results/summary.json (exit $probe_code)."
read -r "?Press Return to close. "
exit "$probe_code"
''')
    command.chmod(0o755)
    # Retain the base's native-code provenance; describe this derivative rather
    # than implying that the inherited Swift executable was recompiled.
    record.update(parentApp=base.name, parentBuild=base_info['CFBundleVersion'],
                  build='79.1', inheritedLauncherSHA256=sha(contents / 'MacOS/BedrockOnMacOS'),
                  changedScripts={name: sha(backend / 'scripts' / name) for name in
                                  ('launcher_arke_bridge.py', 'wine-handoff.py', 'launcher_diagnostics.py')},
                  rendererBinariesChanged=False, runtimeTestStatus='pending-sandbox-blocked')
    (contents / 'Resources/arke-debug-validation.json').write_text(json.dumps(record, indent=2) + '\n')
    # Full payload verification also proves that renderer modules are identical
    # to the base app's checksum inventory, including its runtime markers.
    old_inventory = json.loads((base / 'Contents/Resources/backend/payload-sha256.json').read_text())
    inventory = {p.relative_to(backend).as_posix(): sha(p) for p in sorted(backend.rglob('*'))
                 if p.is_file() and not p.is_symlink() and p.name != 'payload-sha256.json'}
    for name, digest in old_inventory.items():
        if name.startswith('runtime/') and inventory.get(name) != digest:
            raise RuntimeError('Inherited runtime changed: ' + name)
    for path in backend.rglob('*'):
        if path.is_symlink() and (not path.exists() or not path.resolve().is_relative_to(backend)):
            raise RuntimeError('Invalid backend link: ' + str(path))
    (backend / 'payload-sha256.json').write_text(json.dumps(inventory, indent=2) + '\n')
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(app)], check=True)
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(app)], check=True)
    deep = subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(app)], capture_output=True, text=True)
    record['deepSignatureCheck'] = {'exitCode': deep.returncode, 'detail': deep.stderr.strip()}
    (out / 'validation.json').write_text(json.dumps(record, indent=2) + '\n')
    archive = out.parent / (out.name + '.zip')
    subprocess.run(['/usr/bin/ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', str(out), str(archive)], check=True)
    archive.with_suffix('.zip.sha256').write_text(sha(archive) + '  ' + archive.name + '\n')
    print(archive, flush=True)


if __name__ == '__main__':
    main()
