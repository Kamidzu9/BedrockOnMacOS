"""Validate the native Game Mode host against the selected Wine engine."""
import hashlib
from pathlib import Path
import plistlib
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'artifacts/MinecraftGameHost.app'
PREVIEW_BUNDLE = ROOT / 'artifacts/MinecraftPreviewGameHost.app'


def bundle_for_game(game):
    """Use the installed package identity, rather than its folder name."""
    game = Path(game)
    try:
        manifest = next(path for path in (game / 'appxmanifest.xml', game / 'AppxManifest.xml') if path.is_file())
        identity = ET.parse(manifest).getroot().find('{*}Identity')
        if identity is None or not identity.get('Name'):
            raise ValueError
        return PREVIEW_BUNDLE if 'beta' in identity.get('Name').lower() else BUNDLE
    except (OSError, StopIteration, ET.ParseError, ValueError):
        raise RuntimeError('Could not identify the Minecraft edition from its app manifest.') from None


def executable(wine, bundle=None, *, game=None):
    bundle = Path(bundle) if bundle is not None else (bundle_for_game(game) if game is not None else BUNDLE)
    binary = bundle / 'Contents/MacOS/MinecraftGameHost'
    try:
        config = plistlib.loads((bundle / 'Contents/Resources/WineRuntime.plist').read_bytes())
        info = plistlib.loads((bundle / 'Contents/Info.plist').read_bytes())
        configured_wine = (binary.parent / config['wine']).resolve()
        if (configured_wine != Path(wine).resolve()
                or not info.get('LSSupportsGameMode')
                or info.get('LSApplicationCategoryType') != 'public.app-category.games'
                or not binary.is_file()):
            raise ValueError
        runtime = (binary.parent / config['ntdll']).resolve()
        if runtime.resolve() != Path(wine).resolve().parent.parent / 'lib/wine/x86_64-unix/ntdll.so':
            raise ValueError
        if hashlib.sha256(runtime.read_bytes()).hexdigest() != config['sha256']:
            raise ValueError
        subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(bundle)],
                       check=True, capture_output=True)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, plistlib.InvalidFileException):
        raise RuntimeError('The Minecraft Game Mode host is missing or does not match this runtime. Run python3 scripts/build-game-host.py, or launch with --no-game-mode.') from None
    return binary
