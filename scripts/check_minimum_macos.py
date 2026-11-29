#!/usr/bin/env python3
"""Fail if any binary in the app needs a newer macOS than release.json allows for it.

Everything must load on release.json's minimumMacOS, except Apple's GPTK files, which load only when that backend
is chosen: GPTK 3 on minimumGameMacOSByBackend["d3dmetal-gptk3"], GPTK 4 on minimumGameMacOS.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parent.parent
MACHO_MAGIC = {bytes.fromhex(m) for m in ('feedface', 'feedfacf', 'cefaedfe', 'cffaedfe', 'cafebabe', 'bebafeca')}


def version(text):
    return tuple(int(part) for part in text.split('.'))


def minimum_os(path):
    """The newest macOS minimum among the binary's architectures, or None for a binary without one."""
    output = subprocess.run(['xcrun', 'vtool', '-show-build', str(path)], capture_output=True, text=True).stdout
    found = re.findall(r'^\s*minos ([0-9.]+)', output, re.M)
    if not found:
        load = subprocess.run(['otool', '-l', str(path)], capture_output=True, text=True).stdout
        found = re.findall(r'cmd LC_VERSION_MIN_MACOSX\s+cmdsize \d+\s+version ([0-9.]+)', load)
    return max(found, key=version) if found else None


def allowed(relative, release):
    if '/d3dmetal-gptk3/' in relative:
        return release['minimumGameMacOSByBackend']['d3dmetal-gptk3']
    if '/d3dmetal-gptk4' in relative:
        return release['minimumGameMacOS']
    return release['minimumMacOS']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    args = parser.parse_args()
    release = json.loads((ROOT / 'release.json').read_text())
    problems, counts = [], {}
    for path in sorted(args.app.rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        with open(path, 'rb') as handle:
            if handle.read(4) not in MACHO_MAGIC:
                continue
        relative = path.relative_to(args.app).as_posix()
        found, limit = minimum_os(path), allowed('/' + relative, release)
        counts[found] = counts.get(found, 0) + 1
        if found and version(found) > version(limit):
            problems.append(f'{relative} needs macOS {found}; this part of the app must load on {limit}')
    print('Minimum macOS per binary:', ', '.join(f'{k or "none"} x{v}' for k, v in
                                               sorted(counts.items(), key=lambda kv: version(kv[0] or '0'))))
    if problems:
        raise SystemExit('\n'.join(problems))
    print(f"Every binary loads on macOS {release['minimumMacOS']} except GPTK, which has its own backend minimum.")


if __name__ == '__main__':
    main()
