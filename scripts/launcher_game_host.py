"""Validate the native Game Mode host against the selected Wine engine."""
import hashlib
from pathlib import Path
import plistlib
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'artifacts/MinecraftGameHost.app'
PREVIEW_BUNDLE = ROOT / 'artifacts/MinecraftPreviewGameHost.app'
FEX_BUNDLE = ROOT / 'artifacts/MinecraftFEXGameHost.app'
FEX_PREVIEW_BUNDLE = ROOT / 'artifacts/MinecraftPreviewFEXGameHost.app'
# Windows 10 Edition on Rosetta, built with the app rather than shipped in the Wine archive
UWP_BUNDLE = ROOT / 'artifacts/MinecraftUWPGameHost.app'
# Windows 10 Edition on FEX: run against the linked runtime copy that holds the ARM64X UWP DLLs (launcher_uwp)
UWP_FEX_BUNDLE = ROOT / 'artifacts/MinecraftUWPFEXGameHost.app'


def prepare_session(wine, env):
    """Start each hosted game after the prefix's raw setup processes have exited."""
    env.pop('BOM_GAME_HOST_CHAIN', None)
    if not env.get('BOM_GAME_HOST_EXEC'):
        return
    server = Path(wine).parent / 'wineserver'
    for flag in ('-k', '-w'):
        result = subprocess.run([str(server), flag], env=env, capture_output=True, timeout=25)
        if result.returncode and not (flag == '-k' and result.returncode == 1):
            raise RuntimeError('The selected Wine session could not stop before entering the Minecraft app host.')
    print('Native Minecraft host: previous prefix helpers stopped; starting a fresh hosted session.', flush=True)


def runtime_architecture(wine):
    core = Path(wine).resolve().parent.parent / 'lib/wine'
    return 'arm64' if (core / 'aarch64-unix/ntdll.so').is_file() else 'x86_64'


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
    architecture = runtime_architecture(wine)
    if bundle is None:
        bundle = bundle_for_game(game) if game is not None else BUNDLE
        if architecture == 'arm64':
            bundle = FEX_PREVIEW_BUNDLE if bundle == PREVIEW_BUNDLE else FEX_BUNDLE
    bundle = Path(bundle)
    binary = bundle / 'Contents/MacOS/MinecraftGameHost'
    stage = 'reading WineRuntime.plist'
    try:
        config = plistlib.loads((bundle / 'Contents/Resources/WineRuntime.plist').read_bytes())
        stage = 'reading Info.plist'
        info = plistlib.loads((bundle / 'Contents/Info.plist').read_bytes())
        stage = 'checking host metadata'
        if not isinstance(config, dict) or not isinstance(info, dict):
            raise ValueError('Host property lists must contain dictionaries.')
        configured_wine = (binary.parent / config['wine']).resolve()
        selected_wine = Path(wine).resolve()
        if configured_wine != selected_wine:
            raise ValueError(f'Configured Wine executable {configured_wine} differs from selected executable {selected_wine}.')
        if not info.get('LSSupportsGameMode') or info.get('LSApplicationCategoryType') != 'public.app-category.games':
            raise ValueError('Host app metadata is missing the Game Mode opt-in or games category.')
        if not binary.is_file():
            raise ValueError(f'Host executable is missing: {binary}')
        runtime = (binary.parent / config['ntdll']).resolve()
        unix_arch = 'aarch64' if architecture == 'arm64' else 'x86_64'
        expected_runtime = selected_wine.parent.parent / ('lib/wine/' + unix_arch + '-unix/ntdll.so')
        if runtime != expected_runtime:
            raise ValueError(f'Configured Wine library {runtime} differs from expected library {expected_runtime}.')
        if config.get('architecture', 'x86_64') != architecture:
            raise ValueError('Host architecture differs from the selected Wine runtime.')
        stage = 'checking Wine runtime SHA-256'
        digest = hashlib.sha256(runtime.read_bytes()).hexdigest()
        if digest != config['sha256']:
            raise ValueError(f'Wine runtime SHA-256 mismatch: expected {config["sha256"]}, found {digest}.')
        stage = 'verifying host code signature'
        subprocess.run(['/usr/bin/codesign', '--verify', '--strict', '--verbose=2', str(bundle)],
                       check=True, capture_output=True, text=True)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, plistlib.InvalidFileException) as error:
        if isinstance(error, subprocess.CalledProcessError):
            detail = (error.stderr or error.stdout or '').strip()
            if isinstance(detail, bytes):
                detail = detail.decode('utf-8', errors='replace')
            detail = f'codesign exited {error.returncode}: {detail or "no diagnostic output"}'
        else:
            detail = str(error)
        packaged = (ROOT / 'bundle.json').is_file() or (ROOT.name == 'backend' and ROOT.parent.name == 'Resources')
        recovery = ('Reinstall a fresh copy of Blockintosh from the release archive and include this full error when reporting the issue.'
                    if packaged else 'Run python3 scripts/build-game-host.py, or launch with --no-game-mode.')
        raise RuntimeError(f'The Minecraft Game Mode host failed validation ({bundle.name}; {stage}): {detail}\n{recovery}') from None
    return binary
