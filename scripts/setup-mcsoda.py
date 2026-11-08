#!/usr/bin/env python3
"""Install the pinned community mcSoda release without touching player data."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import os
import re
import subprocess
import tarfile
import tempfile
import urllib.request

from launcher_paths import ROOT, ENGINE_LOCK
# This historical recipe must never overwrite the current Blockintosh Wine runner.
ENGINE_VERSION = json.loads((ROOT / 'sources.lock.json').read_text())['runtime_downloads'][ENGINE_LOCK]['engine']

MACHO = {b'\xcf\xfa\xed\xfe', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xcf',
         b'\xfe\xed\xfa\xce', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'}


def prepare_runtime(engine, target):
    """Adjust deployment declarations and remove maintainer build-tree loads."""
    aliases = {'libnettle.8.dylib': 'libnettle.8.9.dylib',
               'libhogweed.6.dylib': 'libhogweed.6.9.dylib'}
    count = 0
    for path in sorted(engine.rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open('rb') as stream:
            if stream.read(4) not in MACHO:
                continue
        loads = subprocess.check_output(['/usr/bin/otool', '-L', str(path)], text=True)
        changes = []
        identities = subprocess.check_output(['/usr/bin/otool', '-D', str(path)], text=True).splitlines()[1:]
        if any(line.startswith('/') and not line.endswith(':') for line in identities):
            changes += ['-id', '@loader_path/' + path.name]
        for line in loads.splitlines()[1:]:
            if ' (compatibility version' not in line:
                continue  # Universal binaries include a header per architecture.
            dependency = line.strip().split(' (compatibility version', 1)[0]
            if not dependency.startswith('/') or dependency.startswith(('/usr/lib/', '/System/Library/')):
                continue
            name = aliases.get(Path(dependency).name, Path(dependency).name)
            candidate = next((p for p in (path.parent / name, engine / 'lib' / name,
                              engine / 'lib/wine/x86_64-unix' / name) if p.is_file()), None)
            if candidate is None:
                raise RuntimeError('Unresolved mcSoda native dependency: ' + dependency)
            changes += ['-change', dependency, '@loader_path/' + os.path.relpath(candidate, path.parent)]
        if changes:
            subprocess.run(['/usr/bin/install_name_tool', *changes, str(path)], check=True, capture_output=True)
        build = subprocess.check_output(['/usr/bin/xcrun', 'vtool', '-show-build', str(path)], text=True)
        minimum, sdk = re.search(r'\bminos ([\d.]+)', build), re.search(r'\bsdk ([\d.]+)', build)
        if minimum and tuple(map(int, minimum[1].split('.'))) > tuple(map(int, target.split('.'))):
            subprocess.run(['/usr/bin/xcrun', 'vtool', '-set-build-version', 'macos', target,
                            sdk[1], '-replace', '-output', str(path), str(path)],
                           check=True, capture_output=True)
            count += 1
        subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(path)], check=True, capture_output=True)
    print(f'Adjusted {count} Wine deployment declarations to macOS {target}.')


def install(archive, destination, record):
    archive, destination = Path(archive), Path(destination)
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if archive.stat().st_size != record['bytes'] or digest != record['sha256']:
        raise RuntimeError('Community mcSoda archive checksum or size mismatch.')
    if destination.exists():
        raise RuntimeError('Runtime destination already exists: ' + str(destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.mcsoda-', dir=destination.parent) as folder:
        staging = Path(folder)
        with tarfile.open(archive) as payload:
            members = [member for member in payload.getmembers()
                       if not Path(member.name).name.startswith('._')]
            for member in members:
                if member.name != 'wine' and not member.name.startswith('wine/'):
                    raise RuntimeError('Unexpected mcSoda archive member: ' + member.name)
            payload.extractall(staging, members=members, filter='data')
        engine = staging / 'wine'
        # No links to the maintainer's build tree or a player prefix may ship.
        for path in engine.rglob('*'):
            if path.is_symlink() and (not path.exists() or not path.resolve().is_relative_to(engine)):
                raise RuntimeError('External or broken runtime link: ' + str(path))
        for name, digest in record.get('release_input_sha256', record['input_sha256']).items():
            if hashlib.sha256((engine / name).read_bytes()).hexdigest() != digest:
                raise RuntimeError('Community mcSoda component mismatch: ' + name)
        if record.get('deploymentTarget'):
            prepare_runtime(engine, record['deploymentTarget'])
            for name, digest in record['input_sha256'].items():
                if hashlib.sha256((engine / name).read_bytes()).hexdigest() != digest:
                    raise RuntimeError('Prepared mcSoda component mismatch: ' + name)
        engine.rename(destination)


def archive_path(record, explicit=None):
    """Local source builds have no release URL until an archive is published."""
    if explicit is not None:
        return Path(explicit)
    if record.get('archive'):
        return ROOT / 'artifacts' / record['archive']
    return ROOT / 'artifacts' / record['url'].rsplit('/', 1)[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help='Use an already downloaded release archive')
    parser.add_argument('--runtime-root', type=Path, default=ROOT / 'artifacts/runtime')
    args = parser.parse_args()
    record = json.loads((ROOT / 'sources.lock.json').read_text())['runtime_downloads'][ENGINE_LOCK]
    archive = archive_path(record, args.archive)
    if not archive.exists():
        if not record.get('url'):
            raise SystemExit('This mcSoda source build has no published download. Build the pinned recipe in '
                             'docs/mcsoda.md, or pass --archive /path/to/' + archive.name)
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.mcsoda-download-', dir=archive.parent) as folder:
            download = Path(folder) / 'runtime.tar.xz'
            with urllib.request.urlopen(record['url'], timeout=60) as response, download.open('wb') as stream:
                shutil.copyfileobj(response, stream)
            with download.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if download.stat().st_size != record['bytes'] or digest != record['sha256']:
                raise RuntimeError('Community mcSoda download checksum or size mismatch.')
            download.replace(archive)
    destination = args.runtime_root / 'engines' / ENGINE_VERSION
    install(archive, destination, record)
    print(destination)


if __name__ == '__main__':
    main()
