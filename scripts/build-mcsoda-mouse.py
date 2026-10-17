#!/usr/bin/env python3
"""Rebuild McSoda's patched Mac driver against its unchanged, pinned Wine core.

Use the prepared-mcsoda-source tree in the accompanying beta source archive.
See docs/mcsoda-mouse.md for prerequisites and source provenance.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--bison', required=True, help='GNU Bison 3.x executable')
    parser.add_argument('--jobs', type=int, default=8)
    args = parser.parse_args()
    source, build, runtime = (p.resolve() for p in (args.source, args.build, args.runtime))
    if any(' ' in str(p) for p in (source, build)):
        parser.error('Wine source and build paths must not contain spaces.')
    lock = json.loads((ROOT / 'sources.lock.json').read_text())['runtime_downloads']['mcsoda_11_0_4']
    for relative, expected in lock['mouse_driver']['prepared_source_sha256'].items():
        if hashlib.sha256((source / relative).read_bytes()).hexdigest() != expected:
            raise RuntimeError('Prepared driver source differs: ' + relative)
    for name in ('ntdll', 'win32u'):
        relative = f'lib/wine/x86_64-unix/{name}.so'
        if hashlib.sha256((runtime / relative).read_bytes()).hexdigest() != lock['input_sha256'][relative]:
            raise RuntimeError('McSoda core differs: ' + relative)
    if source == build or source in build.parents or build in source.parents:
        parser.error('Use separate source and build directories.')
    build.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, CC='clang -arch x86_64', CXX='clang++ -arch x86_64',
               OBJC='clang -arch x86_64', CFLAGS='-O2 -g0 -mmacosx-version-min=14.0',
               LDFLAGS='-mmacosx-version-min=14.0 -Wl,-headerpad_max_install_names',
               BISON=args.bison, PKG_CONFIG='/usr/bin/false')
    subprocess.run([str(source / 'configure'), '--build=x86_64-apple-darwin',
                    '--host=x86_64-apple-darwin', '--enable-win64', '--disable-tests',
                    '--without-freetype', '--without-gnutls', '--without-gstreamer',
                    '--without-sdl', '--without-vulkan', '--without-x', '--without-alsa',
                    '--without-pulse', '--without-dbus', '--without-udev', '--without-wayland'],
                   cwd=build, env=env, check=True)
    # The ABI is the exact McSoda core that this component will accompany.
    # Do not rebuild or replace ntdll/win32u with a different Wine configuration.
    for name in ('ntdll', 'win32u'):
        target = build / 'dlls' / name / (name + '.so')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(runtime / 'lib/wine/x86_64-unix' / target.name, target)
    subprocess.run(['make', f'-j{args.jobs}', '-o', 'dlls/ntdll/ntdll.so',
                    '-o', 'dlls/win32u/win32u.so', 'dlls/winemac.drv/winemac.so'],
                   cwd=build, env=env, check=True)
    output = build / 'dlls/winemac.drv/winemac.so'
    print(json.dumps({'output': str(output), 'sha256': hashlib.sha256(output.read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
