#!/usr/bin/env python3
"""Build a production beta with fresh release Swift products and pinned signed Wine bundles."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from build_provenance import inputs

ROOT = Path(__file__).resolve().parents[1]
UNIFIED_AUTH = ROOT / 'artifacts/unified-auth'
UNIFIED_AUTH_PRODUCTS = ('BlockintoshAuth', 'blockintosh-engine', 'blockintosh-core')


def unified_auth_products():
    """Unified Microsoft sign-in ships in production from 0.7.0. Accept only
    binaries build-unified-auth.py recorded, built from the current overlay at
    the launcher's minimum macOS."""
    record_path = UNIFIED_AUTH / 'unified-auth-build.json'
    source = UNIFIED_AUTH / 'source/blockintosh-source.json'
    if not record_path.is_file() or not source.is_file():
        raise SystemExit('Build unified sign-in first: scripts/build-unified-auth.py --stage-only, then --build-staged.')
    record = json.loads(record_path.read_text())
    if record.get('minimumMacOS') != json.loads((ROOT / 'release.json').read_text())['minimumMacOS']:
        raise SystemExit('Unified sign-in was built for another macOS minimum; rebuild it.')
    if hashlib.sha256(source.read_bytes()).hexdigest() != record.get('sourceManifestSHA256'):
        raise SystemExit('Unified sign-in source changed since it was built; rebuild it.')
    staged = json.loads(source.read_text())
    for name, expected in {**staged['patches'], **staged['overlay']}.items():
        path = ROOT / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit('Unified sign-in overlay changed (' + name + '); restage and rebuild it.')
    for name in UNIFIED_AUTH_PRODUCTS:
        if hashlib.sha256((UNIFIED_AUTH / name).read_bytes()).hexdigest() != record['products'].get(name):
            raise SystemExit('Unified sign-in product changed after its build: ' + name)
    return record


def clean_build_rpaths(binary):
    """Fresh Swift tools must not search this Mac's developer installation."""
    commands = subprocess.check_output(['/usr/bin/otool', '-l', str(binary)], text=True)
    paths = re.findall(r'cmd LC_RPATH\s+cmdsize \d+\s+path (.*?) \(offset', commands)
    for path in dict.fromkeys(paths):
        if path.startswith('/') and not path.startswith(('/usr/lib/', '/System/Library/')):
            subprocess.run(['/usr/bin/install_name_tool', '-delete_rpath', path, str(binary)], check=True)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(binary)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-app', type=Path, required=True, help='Reuse only packaged Python and dependencies')
    parser.add_argument('--archive-directory', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--scratch', type=Path, required=True)
    parser.add_argument('--sdk', default='macosx26.5')
    parser.add_argument('--icon-cache', type=Path, default=ROOT / 'artifacts/release-066/compiled-icon-cache')
    parser.add_argument('--compile-icons', action='store_true', help='Compile the app icon with actool instead of a cache')
    args = parser.parse_args()
    if args.output.name != 'Blockintosh.app':
        parser.error('The production app must be named Blockintosh.app')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    snapshot = inputs(ROOT)
    auth = unified_auth_products()
    sdk = subprocess.check_output(['xcrun', '--sdk', args.sdk, '--show-sdk-path'], text=True).strip()
    env = dict(os.environ, SDKROOT=sdk, PYTHONDONTWRITEBYTECODE='1')
    scratch = args.scratch.resolve()
    command = ['xcrun', 'swift', 'build', '--package-path', str(ROOT / 'native/BedrockOnMacOS'),
               '--scratch-path', str(scratch), '--sdk', sdk, '--build-system', 'native', '-c', 'release']
    subprocess.run(command, env=env, check=True)
    reported = Path(subprocess.check_output(command + ['--show-bin-path'], env=env, text=True).strip())
    candidates = [p for p in (reported, scratch / 'out/Products/Release') if (p / 'BedrockOnMacOS').is_file()]
    products = max(candidates, key=lambda p: (p / 'BedrockOnMacOS').stat().st_mtime_ns)
    delivery = scratch / 'production-products'
    delivery.mkdir(exist_ok=True)
    for name in ('BedrockOnMacOS', 'BedrockCredentials', 'BlockintoshFilePicker'):
        shutil.copy2(products / name, delivery / name)
    subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/build-metal-frame-pacing.py'),
                    '--output', str(delivery / 'libBlockintoshMetal.dylib')], env=env, check=True)
    subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/build-dll-injector.py'),
                    '--output', str(delivery / 'blockintosh-injector.exe')], env=env, check=True)
    for name in ('BedrockOnMacOS', 'BedrockCredentials', 'BlockintoshFilePicker', 'libBlockintoshMetal.dylib'):
        clean_build_rpaths(delivery / name)
    for name in UNIFIED_AUTH_PRODUCTS:
        # Copied as built: the vault keeps its dev.blockintosh.auth signing identifier.
        shutil.copy2(UNIFIED_AUTH / name, delivery / name)
    if inputs(ROOT) != snapshot:
        raise RuntimeError('Build inputs changed during compilation; rebuild the candidate.')
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in delivery.iterdir() if p.is_file() and p.name != 'production-build.json'}
    (delivery / 'production-build.json').write_text(json.dumps({'configuration': 'release', 'inputs': snapshot, 'products': hashes,
        'unifiedAuth': {'sourceManifestSHA256': auth['sourceManifestSHA256'], 'adHoc': auth['adHoc']}}, indent=2) + '\n')
    spec = importlib.util.spec_from_file_location('feature_builder', ROOT / 'scripts/build-feature-debug.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    builder.assemble(args.base_app.resolve(), delivery, args.archive_directory.resolve(), args.output.resolve(),
                     None if args.compile_icons else args.icon_cache.resolve(), production=True)


if __name__ == '__main__':
    main()
