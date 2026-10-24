#!/usr/bin/env python3
"""Package a locally built, pinned mcSoda recipe and emit its runtime lock record."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

from launcher_paths import ROOT
from launcher_gptk import native_minimum_versions


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(folder, *args):
    return subprocess.check_output(['git', '-C', str(folder), *args], text=True).strip()


def source_sha256(folder):
    """Include new patch-created files that an unstaged git diff omits."""
    digest = hashlib.sha256()
    for path in sorted(folder.rglob('*')):
        relative = path.relative_to(folder)
        if any(part in ('.git', 'autom4te.cache', '__pycache__') for part in relative.parts):
            continue
        if path.is_file():
            digest.update(relative.as_posix().encode() + b'\0' + bytes.fromhex(sha256(path)))
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='Recipe checkout after stages 0–4')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts')
    parser.add_argument('--diagnostic', action='store_true')
    parser.add_argument('--hostname-fix', action='store_true', help='Package the verified null canonical hostname fix')
    parser.add_argument('--runtime-base', type=Path, help='Use an installed, production-pinned runtime for the hostname-only update')
    args = parser.parse_args()
    if args.diagnostic and args.hostname_fix:
        parser.error('Choose one runtime flavor.')
    if args.runtime_base and not args.hostname_fix:
        parser.error('--runtime-base requires --hostname-fix')
    source = args.source.resolve()
    lock = json.loads((ROOT / 'sources.lock.json').read_text())['mcsoda']
    if git(source, 'rev-parse', 'HEAD') != lock['commit'] or git(source, 'status', '--porcelain'):
        raise RuntimeError('mcSoda recipe must be clean and match sources.lock.json.')
    wine = source / 'work/wine'
    if git(wine, 'rev-parse', 'HEAD') != lock['wine_base_commit']:
        raise RuntimeError('Wine base must match sources.lock.json.')
    if not args.diagnostic and (wine / 'dlls/ntdll/unix/bom_sync_trace.h').exists():
        raise RuntimeError('Diagnostic source requires --diagnostic; the production runtime pin is unchanged.')
    engine = 'mcsoda-' + lock['commit'][:12] + ('-freeze3' if args.diagnostic else '-hostname1' if args.hostname_fix else '')
    if args.hostname_fix:
        subprocess.run(['git', 'apply', '--reverse', '--check', str(ROOT / 'patches/mcsoda/0014-wineboot-null-canonical-hostname.patch')], cwd=wine, check=True)
        built = source / 'work/build/programs/wineboot/x86_64-windows/wineboot.exe'
        installed = source / 'work/dist/usr/local/opt/mcsoda/lib/wine/x86_64-windows/wineboot.exe'
        if sha256(built) != sha256(installed):
            raise RuntimeError('Install the rebuilt wineboot into the staged runtime before packaging.')
    if args.diagnostic:
        subprocess.run(['git', 'apply', '--reverse', '--check', str(ROOT / 'patches/mcsoda/0013-bounded-sync-diagnostics.patch')], cwd=wine, check=True)
    args.output.mkdir(parents=True, exist_ok=True)
    archive = args.output / (engine + '.tar.xz')
    record_path = args.output / (engine + '.runtime.json')
    if archive.exists() or record_path.exists():
        raise RuntimeError('Output already exists; use a new --output directory.')
    packaging = module('mcsoda_packaging', 'package-native-backend.py')
    installer = module('mcsoda_installer', 'setup-mcsoda.py')
    target = lock['minimumMacOS']
    target_version = tuple(map(int, target.split('.')))
    target_version += (0,) * (3 - len(target_version))
    with tempfile.TemporaryDirectory(prefix='.mcsoda-package-', dir=args.output) as temporary:
        runtime = Path(temporary) / 'wine'
        base = args.runtime_base or source / 'work/dist/usr/local/opt/mcsoda'
        if args.runtime_base:
            previous = json.loads((ROOT / 'sources.lock.json').read_text())['runtime_downloads']['mcsoda_community']
            for name, expected in previous['input_sha256'].items():
                if sha256(base / name) != expected:
                    raise RuntimeError('Runtime base component does not match production: ' + name)
            # A packaged app has relocated paths/signatures and a different
            # tree digest. Verify its full published payload inventory too.
            backend = base.parent.parent
            inventory = json.loads((backend / 'payload-sha256.json').read_text())
            for path in base.rglob('*'):
                if path.is_file() and not path.is_symlink():
                    name = path.relative_to(backend).as_posix()
                    if inventory.get(name) != sha256(path):
                        raise RuntimeError('Runtime base payload mismatch: ' + name)
        shutil.copytree(base, runtime, symlinks=True)
        if args.hostname_fix:
            shutil.copy2(built, runtime / 'lib/wine/x86_64-windows/wineboot.exe')
        packaging.validate_links(runtime)
        for path in runtime.rglob('*'):
            if not packaging.is_macho(path):
                continue
            for minimum in native_minimum_versions(path.read_bytes()):
                if minimum > target_version:
                    raise RuntimeError(str(path) + ' exceeds macOS ' + target + '; rebuild it.')
        # Relocate and sign; the check above forbids lowering deployment metadata.
        installer.prepare_runtime(runtime, target)
        components = ('bin/wine', 'bin/wineserver', 'lib/wine/x86_64-unix/ntdll.so',
                      'lib/wine/x86_64-unix/win32u.so', 'lib/wine/x86_64-unix/winemac.so',
                      'lib/wine/x86_64-windows/ntdll.dll', 'lib/wine/x86_64-windows/kernel32.dll',
                      'lib/wine/x86_64-windows/winemac.drv',
                      'lib/wine/x86_64-windows/wineboot.exe')
        staged_archive = Path(temporary) / archive.name
        with tarfile.open(staged_archive, 'w:xz', preset=3) as payload:
            payload.add(runtime, arcname='wine')
        patches = [line.strip() for line in (source / 'patches/series').read_text().splitlines()
                   if line.strip() and not line.lstrip().startswith('#')]
        diff = subprocess.check_output(['git', '-C', str(wine), 'diff', '--binary'])
        record = {'archive': archive.name, 'bytes': staged_archive.stat().st_size, 'sha256': sha256(staged_archive),
                  'engine': engine, 'version': 'wine-11.0', 'source_commit': lock['commit'],
                  'wine_base_commit': lock['wine_base_commit'], 'minimumMacOS': target,
                  'input_sha256': {name: sha256(runtime / name) for name in components},
                  'tree_sha256': packaging.runtime_tree_sha256(runtime),
                  'upstream_patches': {name: sha256(source / 'patches' / name) for name in patches},
                  'wine_source_tree_sha256': source_sha256(wine),
                  'wine_source_diff_sha256': hashlib.sha256(diff).hexdigest(),
                  'publication_status': 'local source build; no published release asset'}
        if args.diagnostic:
            record['diagnosticBuild'] = True
            record['local_patches'] = {'patches/mcsoda/0013-bounded-sync-diagnostics.patch': sha256(ROOT / 'patches/mcsoda/0013-bounded-sync-diagnostics.patch')}
        if args.hostname_fix:
            record['local_patches'] = {'patches/mcsoda/0014-wineboot-null-canonical-hostname.patch': sha256(ROOT / 'patches/mcsoda/0014-wineboot-null-canonical-hostname.patch')}
            if args.runtime_base:
                record['base_runtime_sha256'] = packaging.runtime_tree_sha256(base)
                record['base_input_sha256'] = previous['input_sha256']
        staged_archive.rename(archive)
        record_path.write_text(json.dumps(record, indent=2) + '\n')
    print(record_path)


if __name__ == '__main__':
    main()
