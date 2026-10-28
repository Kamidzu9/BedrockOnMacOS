#!/usr/bin/env python3
"""Install the optional signed MetalSharp 3.0 app, preserving its bundle layout."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile
import urllib.request

import launcher_metalsharp as runtime


def install(archive=None):
    destination = runtime.installed_root().parent.parent
    if destination.exists():
        runtime.require_supported()
        print('MetalSharp 3.0 is already installed:', destination)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.metalsharp-', dir=destination.parent) as temporary:
        stage = Path(temporary)
        if archive is None:
            archive = stage / runtime.ARCHIVE
            print('Downloading signed MetalSharp 3.0 (about 937 MiB)…', flush=True)
            with urllib.request.urlopen(runtime.URL, timeout=60) as source, archive.open('wb') as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
        digest = hashlib.sha256()
        with Path(archive).open('rb') as source:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
        if digest.hexdigest() != runtime.SHA256:
            raise RuntimeError('MetalSharp 3.0 archive checksum mismatch; nothing was installed.')
        extracted = stage / 'runtime'
        subprocess.run(['/usr/bin/ditto', '-x', '-k', str(archive), str(extracted)], check=True)
        app = extracted / 'MetalSharp-Wine.app'
        subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(app)], check=True)
        extracted.rename(destination)
    runtime.require_supported()
    print('Installed FEX + VKD3D:', destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help='Use a previously downloaded, checksum-verified release ZIP')
    args = parser.parse_args()
    install(args.archive.resolve() if args.archive else None)
