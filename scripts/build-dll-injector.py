#!/usr/bin/env python3
"""Build the x86-64 helper that loads player-chosen DLLs into Minecraft (Add-ons → Enhancements → DLL injection)."""
import argparse
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'native/dll_injector/blockintosh_injector.c'
OUTPUT = ROOT / 'artifacts/dll-injector/blockintosh-injector.exe'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', default=shutil.which('x86_64-w64-mingw32-gcc'))
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    if not args.compiler:
        raise SystemExit('The x86_64 MinGW compiler is required (brew install mingw-w64).')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([args.compiler, '-O2', '-Wall', '-Wextra', '-Werror', '-municode', '-static',
                    str(SOURCE), '-o', str(args.output), '-s'], check=True)
    print('Built DLL injector:', args.output)


if __name__ == '__main__':
    main()
