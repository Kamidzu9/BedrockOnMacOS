#!/usr/bin/env python3
"""The prebuilt Windows 10 Edition (UWP) DLLs that release CI packages.

scripts/build-uwp-overlay.py builds them from Blockintosh Wine 6.0's x86_64 Wine source, wine-uwp and patches/uwp. CI
has neither that source tree nor Wine's tools, so, like the GDK runtime (assets/compiled-gdk), they are built on a Mac
and committed: assets/compiled-uwp holds them as one deterministic uwp-build.tar.xz with the record the build writes.
The cache only counts when the record names every patch in patches/uwp byte for byte and every DLL matches it.

  check    verify assets/compiled-uwp (pull request CI)
  install  verify it and unpack it to artifacts/uwp-build, where packaging takes it (release CI)
  update   after scripts/build-uwp-overlay.py, verify artifacts/uwp-build and store it in assets/compiled-uwp to commit
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / 'assets/compiled-uwp'
BUILD = ROOT / 'artifacts/uwp-build'
ARCHIVE = 'uwp-build.tar.xz'
RECORD = 'overlay.json'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def patches(root=ROOT):
    return {path.name: digest(path.read_bytes()) for path in sorted((root / 'patches/uwp').glob('*.patch'))}


def build_problems(folder, root=ROOT):
    """Why an unpacked build (x86_64-windows/ and overlay.json) doesn't match this checkout; empty when it does."""
    folder = Path(folder)
    record_path = folder / RECORD
    if not record_path.is_file():
        return ['missing ' + str(record_path)]
    record = json.loads(record_path.read_text())
    found = []
    if record.get('blockintoshPatches') != patches(root):
        found.append('built with other patches than patches/uwp')
    files = record.get('files') or {}
    present = {path.name for path in (folder / 'x86_64-windows').glob('*.dll')}
    if not files or present != set(files):
        found.append('the DLLs present do not match the record')
    for name, expected in files.items():
        path = folder / 'x86_64-windows' / name
        if path.is_file() and digest(path.read_bytes()) != expected:
            found.append(name + ' does not match its record')
    return found


def unpack(archive, destination):
    with tarfile.open(archive, 'r:xz') as tar:
        for member in tar.getmembers():
            if not member.isfile() or member.name.startswith('/') or '..' in Path(member.name).parts:
                raise SystemExit('Unexpected entry in ' + ARCHIVE + ': ' + member.name)
        # every member was checked above; Python 3.12+ also applies its own data filter
        if hasattr(tarfile, 'data_filter'):
            tar.extractall(destination, filter='data')
        else:
            tar.extractall(destination)


def cache_problems(root=ROOT):
    archive = root / 'assets/compiled-uwp' / ARCHIVE
    if not archive.is_file():
        return ['missing ' + str(archive)]
    with tempfile.TemporaryDirectory() as folder:
        unpack(archive, folder)
        return build_problems(folder, root)


def pack(source, archive):
    """A byte-for-byte reproducible archive: sorted names, no owners or times."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w', format=tarfile.PAX_FORMAT) as tar:
        for path in [source / RECORD] + sorted((source / 'x86_64-windows').glob('*.dll')):
            info = tarfile.TarInfo(path.relative_to(source).as_posix())
            data = path.read_bytes()
            info.size, info.mode, info.mtime, info.uid, info.gid, info.uname, info.gname = len(data), 0o644, 0, 0, 0, '', ''
            tar.addfile(info, io.BytesIO(data))
    import lzma
    archive.write_bytes(lzma.compress(buffer.getvalue(), format=lzma.FORMAT_XZ, preset=9 | lzma.PRESET_EXTREME))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=('check', 'install', 'update'))
    action = parser.parse_args().action
    advice = '. Run scripts/build-uwp-overlay.py on a Mac, then scripts/uwp_cache.py update, and commit it.'
    if action == 'update':
        found = build_problems(BUILD)
        if found:
            raise SystemExit('artifacts/uwp-build is not usable: ' + '; '.join(found) + advice)
        CACHE.mkdir(parents=True, exist_ok=True)
        pack(BUILD, CACHE / ARCHIVE)
    found = cache_problems()
    if found:
        raise SystemExit('assets/compiled-uwp is stale: ' + '; '.join(found) + advice)
    if action == 'install':
        if BUILD.exists():
            shutil.rmtree(BUILD)
        BUILD.mkdir(parents=True)
        unpack(CACHE / ARCHIVE, BUILD)
    print('UWP DLLs match patches/uwp:', digest((CACHE / ARCHIVE).read_bytes()))


if __name__ == '__main__':
    main()
