#!/usr/bin/env python3
"""Copy the beta's runtime inputs into a relocatable, private app backend.

External runtime paths are build inputs only. Never copy player prefixes,
Minecraft downloads, tokens, Keychain entries, logs, or launcher caches.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MACHO = {b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xcf',
         b'\xfe\xed\xfa\xce', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'}


def run(command, **kwargs):
    return subprocess.run(list(map(str, command)), check=True, **kwargs)


def is_macho(path):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open('rb') as stream:
        return stream.read(4) in MACHO


def validate_links(folder):
    folder = Path(folder).resolve()
    for path in folder.rglob('*'):
        if path.is_symlink() and (not path.exists() or not path.resolve().is_relative_to(folder)):
            raise RuntimeError('Runtime link escapes the bundle or is broken: ' + str(path))


def relocate_libraries(folder, mappings, minimum_os=None):
    """Vendor absolute non-system dependencies and rewrite only copied Mach-O files."""
    queue = [path for path in folder.rglob('*') if is_macho(path)]
    vendored = {}
    processed = set()
    while queue:
        binary = queue.pop()
        if binary in processed:
            continue
        processed.add(binary)
        dependencies = run(['/usr/bin/otool', '-L', binary], capture_output=True, text=True).stdout.splitlines()[1:]
        changes = []
        for line in dependencies:
            dependency = line.strip().split(' (compatibility version', 1)[0]
            if not dependency.startswith('/') or dependency.startswith(('/usr/lib/', '/System/Library/')):
                continue
            source = Path(dependency).resolve()
            destination = next((target / source.relative_to(origin)
                                for origin, target in mappings if source.is_relative_to(origin)), None)
            if destination is None:
                if source not in vendored:
                    if not source.is_file():
                        raise RuntimeError('Missing native dependency: ' + str(source))
                    destination = folder / 'python/lib' / (hashlib.sha256(str(source).encode()).hexdigest()[:12] + '-' + source.name)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, destination)
                    vendored[source] = destination
                    queue.append(destination)
                destination = vendored[source]
            if not destination.is_file():
                raise RuntimeError('Missing copied native dependency: ' + str(destination))
            replacement = '@loader_path/' + os.path.relpath(destination, binary.parent)
            changes += ['-change', dependency, replacement]
        # Remove absolute dylib identities as well as absolute load commands.
        identity = run(['/usr/bin/otool', '-D', binary], capture_output=True, text=True).stdout.splitlines()[1:]
        if identity and identity[0].startswith('/'):
            changes += ['-id', '@loader_path/' + binary.name]
        commands = run(['/usr/bin/otool', '-l', binary], capture_output=True, text=True).stdout.splitlines()
        if minimum_os:
            required = re.findall(r'^\s*minos (\d+(?:\.\d+)*)', '\n'.join(commands), re.M)
            for value in required:
                if tuple(map(int, value.split('.'))) > tuple(map(int, minimum_os.split('.'))):
                    raise RuntimeError(str(binary) + ' requires macOS ' + value + '; revise release.json or use a compatible runtime.')
        for index, line in enumerate(commands):
            if line.strip() == 'cmd LC_RPATH':
                value = commands[index + 2].strip().removeprefix('path ').split(' (offset', 1)[0]
                if value.startswith('/') and not value.startswith(('/usr/lib/', '/System/Library/')):
                    changes += ['-delete_rpath', value]
        if changes:
            run(['/usr/bin/install_name_tool', *changes, binary], capture_output=True)
        run(['/usr/bin/codesign', '--force', '--sign', '-', binary], capture_output=True)
    return processed


def verify_runtime_inputs(runtime_source, lock=None):
    """Reject changed or mixed runtime inputs before relocation/signing."""
    lock = lock or json.loads((ROOT / 'sources.lock.json').read_text())['runtime_downloads']
    driver = lock['mcsoda_11_0_4'].get('mouse_driver')
    if driver and hashlib.sha256((ROOT / driver['patch']).read_bytes()).hexdigest() != driver['patch_sha256']:
        raise RuntimeError('Pinned McSoda mouse driver patch has changed.')
    for name, digest in (driver or {}).get('additional_patches', {}).items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise RuntimeError('Pinned McSoda driver patch has changed: ' + name)
    for relative, hashes in (
            ('engines/mcsoda-11.0-4', lock['mcsoda_11_0_4']['input_sha256']),
            ('downloads/gptk-4.0-3', lock['gptk_4_beta_3']['sha256'])):
        for name, digest in hashes.items():
            source = Path(runtime_source) / relative / name
            if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != digest:
                raise RuntimeError('Pinned runtime input is missing or changed: ' + str(source))


def package(destination, runtime_source, python_source):
    verify_runtime_inputs(runtime_source)
    destination = destination.resolve()
    if destination.exists():
        raise RuntimeError('Backend destination already exists; build into a new staging app.')
    destination.mkdir(parents=True)
    # An explicit list prevents accidental inclusion of account caches or experiments.
    scripts = destination / 'scripts'
    scripts.mkdir()
    for path in ROOT.joinpath('scripts').glob('*.py'):
        if path.name.startswith('launcher_') or path.name in (
                'launch-experiment.py', 'wine-handoff.py', 'prefix_setup.py',
                'threading_runtime.py', 'offline_registry.py', 'xbox_preauth.py'):
            shutil.copy2(path, scripts / path.name)
    for name in ('sources.lock.json', 'release.json', 'THIRD_PARTY_NOTICES.md'):
        shutil.copy2(ROOT / name, destination / name)
    shutil.copytree(ROOT / 'licenses', destination / 'licenses')
    shutil.copytree(ROOT / 'news', destination / 'news')
    (destination / 'docs').mkdir()
    shutil.copy2(ROOT / 'docs/beta-release.md', destination / 'docs/beta-release.md')
    shutil.copy2(ROOT / 'docs/mcsoda-mouse.md', destination / 'docs/mcsoda-mouse.md')
    shutil.copy2(ROOT / 'docs/discord-presence.md', destination / 'docs/discord-presence.md')
    shutil.copytree(ROOT / 'patches', destination / 'patches')
    for origin, relative in (
            (ROOT / 'upstream/xodus/target/release/xodus-cli', 'upstream/xodus/target/release/xodus-cli'),
            (ROOT / 'artifacts/gdk-build/xgameruntime.dll', 'artifacts/gdk-build/xgameruntime.dll'),
            (ROOT / 'artifacts/gdk-runtime/xgameruntime.dll.threading', 'artifacts/gdk-runtime/xgameruntime.dll.threading'),
            *((ROOT / 'artifacts/winrt-build' / (name + '.dll'), 'artifacts/winrt-build/' + name + '.dll')
              for name in ('twinapi.appcore', 'wintypes', 'windows.ui.core.textinput', 'windows.web', 'blockintosh.pickers'))):
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origin, target)
    shutil.copytree(ROOT / 'artifacts/BlockintoshFilePicker.app', destination / 'artifacts/BlockintoshFilePicker.app', symlinks=True)
    for project in ('xodus', 'WineGDK'):
        for name in ('LICENSE', 'COPYING.LIB', 'COPYING'):
            source = ROOT / 'upstream' / project / name
            if source.is_file():
                shutil.copy2(source, destination / 'licenses' / (project + '-' + name))

    source_engine = runtime_source / 'engines/mcsoda-11.0-4'
    # Keep Wine's built-in Windows module paths below MAX_PATH even when macOS
    # launches the app from a deep App Translocation directory.
    engine = destination / 'runtime/wine'
    shutil.copytree(source_engine, engine, symlinks=True,
                    ignore=shutil.ignore_patterns('prefix', '.DS_Store'))
    source_graphics = runtime_source / 'downloads/gptk-4.0-3'
    graphics = destination / 'runtime/downloads/gptk-4.0-3'
    shutil.copytree(source_graphics, graphics, symlinks=True)

    details = json.loads(run([python_source, '-c',
        'import json,sys,sysconfig,ssl; print(json.dumps({"prefix":sys.base_prefix,"version":sysconfig.get_python_version(),"sites":sysconfig.get_path("purelib"),"cert":ssl.get_default_verify_paths().cafile}))'],
        capture_output=True, text=True).stdout)
    framework_source = Path(details['prefix']).resolve().parents[1]
    if framework_source.name != 'Python.framework':
        raise RuntimeError('Packaging requires a macOS Python.framework interpreter.')
    framework = destination / 'python/Python.framework'
    shutil.copytree(framework_source, framework, symlinks=True,
                    ignore=shutil.ignore_patterns('site-packages', '__pycache__', 'test', 'tests',
                                                 '_test*', '_tkinter*', 'idlelib', 'tkinter'))
    site = framework / 'Versions' / details['version'] / 'lib' / ('python' + details['version']) / 'site-packages'
    shutil.copytree(details['sites'], site, symlinks=True,
                    ignore=shutil.ignore_patterns('__pycache__', 'pip', 'pip-*', 'setuptools', 'setuptools-*'))
    # Keep the CA store local; OpenSSL's compiled Homebrew path is machine-specific.
    certificates = Path(details['cert'] or '/etc/ssl/cert.pem')
    shutil.copy2(certificates, destination / 'python/cert.pem')
    # Preserve available dependency notices from Homebrew's source installations.
    for source in (framework_source.parents[1], Path('/opt/homebrew/opt/openssl@3').resolve(),
                   Path('/opt/homebrew/opt/libffi').resolve(), Path('/opt/homebrew/opt/xz').resolve()):
        for path in source.glob('*'):
            if path.is_file() and any(word in path.name.upper() for word in ('LICENSE', 'COPYING', 'NOTICE')):
                shutil.copy2(path, destination / 'licenses' / (source.parent.name + '-' + path.name))
    mappings = [(source_engine.resolve(), engine), (source_graphics.resolve(), graphics),
                (framework_source.resolve(), framework)]
    release = json.loads((ROOT / 'release.json').read_text())
    relocate_libraries(destination, mappings, release['minimumMacOS'])
    validate_links(destination)
    nested_bundles = [path for path in destination.rglob('*')
                      if path.is_dir() and not path.is_symlink() and path.suffix in ('.app', '.framework')]
    for nested in sorted(nested_bundles, key=lambda path: len(path.parts), reverse=True):
        run(['/usr/bin/codesign', '--force', '--sign', '-', nested], capture_output=True)
    # Hosts pin the final ntdll digest and resolve it relative to their own executable.
    run([sys.executable, ROOT / 'scripts/build-game-host.py', '--engine-root', engine,
         '--output-root', destination / 'artifacts', '--relative-runtime'])
    (destination / 'bundle.json').write_text(json.dumps({**release, 'engine': 'mcsoda-11.0-4', 'graphics': 'gptk-4.0-3',
        'pythonVersion': details['version'], 'signingStatus': 'ad-hoc; Developer ID and notarization pending',
        'redistributionStatus': 'see THIRD_PARTY_NOTICES.md and docs/beta-release.md'}, indent=2) + '\n')
    interpreter = framework / 'Versions/Current/bin/python3'
    environment = dict(os.environ, PYTHONHOME=str(framework / 'Versions/Current'), PYTHONNOUSERSITE='1',
                       SSL_CERT_FILE=str(destination / 'python/cert.pem'), PYTHONDONTWRITEBYTECODE='1')
    environment.pop('PYTHONPATH', None)
    run([interpreter, '-B', '-c', 'import ssl,ctypes,sqlite3,lzma,cryptography,cffi,websocket,olefile; print("Bundled Python dependencies verified")'], env=environment)
    # Record final payload hashes, including code signatures, for local auditing.
    inventory = {path.relative_to(destination).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in sorted(destination.rglob('*')) if path.is_file() and not path.is_symlink()}
    (destination / 'payload-sha256.json').write_text(json.dumps(inventory, indent=2) + '\n')
    print('Self-contained backend:', destination, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--runtime-source', type=Path, default=ROOT / 'artifacts/runtime')
    parser.add_argument('--python-source', type=Path, default=ROOT / 'artifacts/launcher-python/bin/python3')
    args = parser.parse_args()
    package(args.destination, args.runtime_source, args.python_source)
