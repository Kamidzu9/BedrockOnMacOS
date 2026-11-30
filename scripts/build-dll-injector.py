#!/usr/bin/env python3
"""Build the x86-64 helper that loads DLLs into Minecraft (Add-ons → Enhancements → DLL injection), and beside it
the GPTK DLSS quality DLL it loads for GPTK's DLSS (native/gptk_dlss_quality, launcher_gptk_dlss.py), and Minecraft
Dungeons' compatibility DLL (native/dungeons_compat, launcher_dungeons.py) and Minecraft Legends' d3d12.dll for GPTK
(native/legends_compat)."""
import argparse
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'native/dll_injector/blockintosh_injector.c'
GPTK_DLSS_SOURCE = ROOT / 'native/gptk_dlss_quality/gptk_dlss_quality.c'
GPTK_DLSS_NAME = 'gptk_dlss_quality.dll'
# Minecraft Dungeons' version.dll stand-in (native/dungeons_compat, launcher_dungeons.py)
DUNGEONS_SOURCE = ROOT / 'native/dungeons_compat/dungeons_version.c'
DUNGEONS_NAME = 'dungeons_version.dll'
# Minecraft Legends' d3d12.dll stand-in on GPTK (native/legends_compat, launcher_dungeons.py)
LEGENDS_SOURCE = ROOT / 'native/legends_compat/legends_d3d12.c'
LEGENDS_NAME = 'legends_d3d12.dll'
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
    hook = args.output.parent / GPTK_DLSS_NAME
    subprocess.run([args.compiler, '-O2', '-Wall', '-Wextra', '-Werror', '-shared', '-static',
                    str(GPTK_DLSS_SOURCE), '-o', str(hook), '-s'], check=True)
    print('Built GPTK DLSS quality DLL:', hook)
    dungeons = args.output.parent / DUNGEONS_NAME
    subprocess.run([args.compiler, '-O2', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-shared', '-static',
                    str(DUNGEONS_SOURCE), str(DUNGEONS_SOURCE.with_suffix('.def')), '-o', str(dungeons), '-s'], check=True)
    print('Built Minecraft Dungeons compatibility DLL:', dungeons)
    legends = args.output.parent / LEGENDS_NAME
    subprocess.run([args.compiler, '-O2', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-shared', '-static',
                    str(LEGENDS_SOURCE), str(LEGENDS_SOURCE.with_suffix('.def')), '-o', str(legends), '-s'], check=True)
    print('Built Minecraft Legends compatibility DLL:', legends)


if __name__ == '__main__':
    main()
