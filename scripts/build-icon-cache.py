#!/usr/bin/env python3
"""Compile the app icon and the game host icon into assets/compiled-icon-cache, the source-matched cache release CI
packages. The Windows 10 Edition game host is built while the app is assembled and uses bedrockcontainer.

blockintosh.icon uses Icon Composer features (refractivity) that need Xcode 27's actool, which GitHub's hosted
runners do not have yet. Run this on a Mac with Xcode 27 or later whenever the icon source changes, and commit the
result; packaging refuses a cache whose recorded source digest does not match the icon.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from build_icons import source_hash

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'native/BedrockOnMacOS/Sources/BedrockOnMacOS/Resources/blockintosh.icon'
ICONS = {'blockintosh': SOURCE, 'bedrockcontainer': ROOT / 'native/MinecraftGameHost/Resources/bedrockcontainer.icon',
         'dungeonscontainer': ROOT / 'native/MinecraftGameHost/Resources/dungeonscontainer.icon',
         'dungeons2container': ROOT / 'native/MinecraftGameHost/Resources/dungeons2container.icon',
         'legendscontainer': ROOT / 'native/MinecraftGameHost/Resources/legendscontainer.icon'}
CACHE = ROOT / 'assets/compiled-icon-cache'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--cache', type=Path, default=CACHE)
    parser.add_argument('--icon', choices=sorted(ICONS), action='append',
                        help='only these icons (default: all of them)')
    args = parser.parse_args()
    for name in args.icon or sorted(ICONS):
        compile_one(name, ICONS[name], args.cache)


def compile_one(name, source, cache):
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        subprocess.run(['xcrun', 'actool', str(source), '--compile', str(work), '--platform', 'macosx',
                        '--minimum-deployment-target', '14.0', '--app-icon', name,
                        '--output-partial-info-plist', str(work / 'app-icon-info.plist')], check=True,
                       stdout=subprocess.DEVNULL)
        files = (name + '.icns', 'Assets.car', 'app-icon-info.plist')
        target = cache / name
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        for relative in files:
            shutil.copy2(work / relative, target / relative)
    xcode = subprocess.run(['xcodebuild', '-version'], check=True, capture_output=True, text=True).stdout.split('\n')[0]
    record = {'sourceSHA256': source_hash(source), 'compiledWith': xcode,
              'sha256': {relative: hashlib.sha256((target / relative).read_bytes()).hexdigest() for relative in files}}
    (target / 'manifest.json').write_text(json.dumps(record, indent=2) + '\n')
    print(target, xcode)


if __name__ == '__main__':
    main()
