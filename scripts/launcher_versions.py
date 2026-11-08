"""Translate Bedrock's Windows package version without changing its manifest.

Modern Windows packages put patch*100 + revision in the third component:
1.26.6005.0 is Minecraft 1.26.60.5. Only call this with package metadata,
not an already-normalized game version (whose patch may itself exceed 100).
"""
import re
import xml.etree.ElementTree as ET
from pathlib import Path


def game_version(package_version):
    if not isinstance(package_version, str) or not re.fullmatch(r'\d+\.\d+\.\d+\.\d+', package_version):
        return package_version
    major, minor, packed, trailing = map(int, package_version.split('.'))
    # Retain legacy/plain versions and unfamiliar layouts instead of guessing.
    if trailing != 0 or packed < 100:
        return package_version
    patch, revision = divmod(packed, 100)
    return f'{major}.{minor}.{patch}.{revision}'


def manifest_version(game):
    for name in ('appxmanifest.xml', 'AppxManifest.xml'):
        path = Path(game) / name
        if path.is_file():
            identity = ET.parse(path).getroot().find('{*}Identity')
            if identity is not None:
                return identity.attrib.get('Version')
    return None


def receipt_matches(receipt, game, version):
    raw = manifest_version(game)
    if receipt.get('packageVersion') is not None:
        return receipt['packageVersion'] == raw
    # Build 74 wrote the raw Windows version to gameVersion. Keep existing
    # overlays valid after this display/compatibility correction.
    return receipt.get('gameVersion') in (version, raw) and receipt.get('gameVersion') is not None
