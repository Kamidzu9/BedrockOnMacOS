#!/usr/bin/env python3
"""The prebuilt GDK runtime (xgameruntime.dll) that release CI packages.

build-gdk.py needs Wine's widl, winebuild and Windows headers, which Blockintosh Wine releases leave out, so
CI can't build it. Like the app icon (assets/compiled-icon-cache), it is built on a Mac and committed with
the record build-gdk.py writes. A cache only counts when that record names this checkout's WineGDK commit
and every patch in patches/gdk, byte for byte, and the DLL matches the record.

  check    verify assets/compiled-gdk (pull request CI)
  install  verify it and copy it to artifacts/gdk-build, where production packaging takes it (release CI)
  update   after scripts/build-gdk.py, verify its output and copy it into assets/compiled-gdk to commit
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / 'assets/compiled-gdk'
BUILD = ROOT / 'artifacts/gdk-build'
FILES = ('xgameruntime.dll', 'gdk-build.json')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def problems(folder, root=ROOT):
    """Why the GDK build in folder doesn't match this checkout; empty when it does."""
    folder = Path(folder)
    if not all((folder / name).is_file() and not (folder / name).is_symlink() for name in FILES):
        return ['missing ' + ' or '.join(FILES) + ' in ' + str(folder)]
    record = json.loads((folder / 'gdk-build.json').read_text())
    lock = json.loads((root / 'sources.lock.json').read_text())
    found = []
    if record.get('wineGDK') != lock['WineGDK']['commit']:
        found.append('built from WineGDK ' + str(record.get('wineGDK')) + ', the lock pins ' + lock['WineGDK']['commit'])
    patches = {path.name: digest(path) for path in sorted((root / 'patches/gdk').glob('*.patch'))}
    if patches != lock.get('local_gdk_patches'):
        found.append('patches/gdk does not match local_gdk_patches in sources.lock.json')
    if record.get('localPatches') != patches:
        found.append('built with other patches than patches/gdk')
    if record.get('sha256') != digest(folder / 'xgameruntime.dll'):
        found.append('xgameruntime.dll does not match its record')
    return found


def copy(source, destination):
    found = problems(source)
    if found:
        raise SystemExit('GDK runtime not usable: ' + '; '.join(found) +
                         '. Run scripts/build-gdk.py on a Mac, then scripts/gdk_cache.py update, and commit it.')
    destination.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copy2(source / name, destination / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=('check', 'install', 'update'))
    action = parser.parse_args().action
    if action == 'check':
        found = problems(CACHE)
        if found:
            raise SystemExit('assets/compiled-gdk is stale: ' + '; '.join(found) +
                             '. Run scripts/build-gdk.py on a Mac, then scripts/gdk_cache.py update, and commit it.')
    elif action == 'install':
        copy(CACHE, BUILD)
    else:
        copy(BUILD, CACHE)
    print('GDK runtime matches WineGDK and patches/gdk:', json.loads((CACHE / 'gdk-build.json').read_text())['sha256'])


if __name__ == '__main__':
    main()
