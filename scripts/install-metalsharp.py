#!/usr/bin/env python3
"""Install Blockintosh Wine (the FEX runtime) and its matching arm64 game hosts, or verify an installed one.

The runtime comes from its own release (sources.lock.json: blockintosh_wine_release), a zip of the signed
Blockintosh Wine.app and the two FEX game hosts signed for it. Given with --archive, or downloaded with the GitHub
CLI (gh, signed in with access to the release's repository). The zip's SHA-256 must match the pinned one.

The runtime goes in artifacts/runtime/engines/<name> (the app, with bin, lib, share, libexec and its record linked
relative to it) and the hosts in artifacts/, where they find the runtime by a relative path and check its ntdll.so.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import launcher_metalsharp as runtime
from build_runtime import install_runtime_app
from launcher_paths import PACKAGED, ROOT

APP = 'Blockintosh Wine.app'
HOSTS = ('MinecraftFEXGameHost.app', 'MinecraftPreviewFEXGameHost.app')


def release():
    return json.loads((ROOT / 'sources.lock.json').read_text())['blockintosh_wine_release']


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def hosts_ready():
    for name in HOSTS:
        binary = ROOT / 'artifacts' / name / 'Contents/MacOS/MinecraftGameHost'
        if not binary.is_file() or subprocess.run([str(binary), '--verify'], capture_output=True).returncode:
            return False
    return True


def ready():
    try:
        runtime.require_supported()
    except RuntimeError:
        return False
    return PACKAGED or hosts_ready()


def download(pin, folder):
    if not shutil.which('gh'):
        raise RuntimeError('Downloading Blockintosh Wine needs the GitHub CLI (gh), signed in with access to '
                           + pin['repository'] + '. Or download ' + pin['asset'] + ' from ' + pin['url']
                           + ' and run: python3 scripts/install-metalsharp.py --archive <zip>')
    print('Downloading', pin['asset'], 'from', pin['repository'], pin['tag'], flush=True)
    subprocess.run(['gh', 'release', 'download', pin['tag'], '--repo', pin['repository'], '--pattern', pin['asset'],
                    '--dir', str(folder), '--clobber'], check=True)
    return Path(folder) / pin['asset']


def install(archive=None):
    pin = release()
    if PACKAGED:
        if archive is not None:
            raise RuntimeError('A packaged Blockintosh carries its own Blockintosh Wine.')
        runtime.require_supported()
        print('Blockintosh Wine ' + runtime.VERSION + ' is ready:', runtime.installed_root())
        return
    if archive is None and ready():
        print('Blockintosh Wine ' + runtime.VERSION + ' is ready:', runtime.installed_root())
        return
    engines = runtime.installed_root().parent
    engines.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.blockintosh-wine-', dir=engines) as work:
        work = Path(work)
        archive = Path(archive) if archive is not None else download(pin, work)
        if sha256(archive) != pin['sha256']:
            raise RuntimeError(archive.name + ' is not the Blockintosh Wine ' + runtime.VERSION + ' release (its SHA-256 '
                               'differs from sources.lock.json). Download ' + pin['asset'] + ' again.')
        unpacked = work / 'unpacked'
        # ditto keeps the bundles' links, signatures and extended attributes as they were zipped.
        subprocess.run(['/usr/bin/ditto', '-x', '-k', str(archive), str(unpacked)], check=True)
        source = unpacked / pin['folder']
        if not (source / APP).is_dir() or not all((source / name).is_dir() for name in HOSTS):
            raise RuntimeError(archive.name + ' does not hold ' + ', '.join((APP,) + HOSTS) + '.')
        staged = work / 'runtime'
        install_runtime_app(source / APP, staged)
        destination = runtime.installed_root()
        if destination.exists() or destination.is_symlink():
            old = work / 'previous'
            destination.rename(old)
        staged.rename(destination)
        for name in HOSTS:
            target = ROOT / 'artifacts' / name
            if target.exists():
                shutil.rmtree(target)
            subprocess.run(['/bin/cp', '-cR', str(source / name), str(target)], check=True)
    runtime.require_supported()
    if not hosts_ready():
        raise RuntimeError('The installed game hosts do not match Blockintosh Wine ' + runtime.VERSION + '.')
    print('Blockintosh Wine ' + runtime.VERSION + ' is ready:', runtime.installed_root())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help='The release zip, instead of downloading it')
    args = parser.parse_args()
    try:
        install(args.archive)
    except (RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
