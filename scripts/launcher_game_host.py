"""Validate the native Game Mode host against the selected Wine engine."""
import hashlib
from pathlib import Path
import plistlib
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'artifacts/MinecraftGameHost.app'


def executable(wine, bundle=BUNDLE):
    bundle = Path(bundle)
    binary = bundle / 'Contents/MacOS/MinecraftGameHost'
    try:
        config = plistlib.loads((bundle / 'Contents/Resources/WineRuntime.plist').read_bytes())
        info = plistlib.loads((bundle / 'Contents/Info.plist').read_bytes())
        if (Path(config['wine']).resolve() != Path(wine).resolve()
                or not info.get('LSSupportsGameMode')
                or info.get('LSApplicationCategoryType') != 'public.app-category.games'
                or not binary.is_file()):
            raise ValueError
        runtime = Path(config['ntdll'])
        if runtime.resolve() != Path(wine).resolve().parent.parent / 'lib/wine/x86_64-unix/ntdll.so':
            raise ValueError
        if hashlib.sha256(runtime.read_bytes()).hexdigest() != config['sha256']:
            raise ValueError
        subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(bundle)],
                       check=True, capture_output=True)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, plistlib.InvalidFileException):
        raise RuntimeError('The Minecraft Game Mode host is missing or does not match this runtime. Run python3 scripts/build-game-host.py, or launch with --no-game-mode.') from None
    return binary
