"""Check the translation layer before starting the x64 game runtime."""
import platform
import subprocess
import json
from launcher_paths import ROOT

ROSETTA_MESSAGE = ('Rosetta 2 is required to run Minecraft on this Apple-silicon Mac. '
                   'Open Terminal and run: softwareupdate --install-rosetta '
                   'Then follow Apple’s prompts and retry in Blockintosh.')


def require_game_macos(backend='d3dmetal'):
    if platform.system() != 'Darwin':
        return
    release = json.loads((ROOT / 'release.json').read_text())
    minimum = release.get('minimumGameMacOSByBackend', {}).get(backend, release['minimumGameMacOS'])
    current = platform.mac_ver()[0]
    if not current or tuple(map(int, current.split('.'))) < tuple(map(int, minimum.split('.'))):
        renderer = 'GPTK 3' if backend == 'd3dmetal-gptk3' else 'GPTK 4'
        fallback = (' Install and select GPTK 3 in Settings → Runtime → Advanced compatibility for macOS 15.4+.'
                    if backend == 'd3dmetal' else '')
        raise RuntimeError(f'Minecraft gameplay requires macOS {minimum} or later with the {renderer} renderer.' + fallback)


def require_rosetta():
    # An Intel Mac, or a Python process already running through Rosetta, can
    # execute x64 code. Native Apple-silicon Python needs an execution probe.
    if platform.system() != 'Darwin' or platform.machine().lower() not in ('arm64', 'aarch64'):
        return
    try:
        result = subprocess.run(['/usr/bin/arch', '-x86_64', '/usr/bin/true'],
                                capture_output=True, timeout=10)
    except subprocess.TimeoutExpired:
        raise RuntimeError('The Rosetta 2 check timed out. Retry the operation in Blockintosh.') from None
    except OSError as error:
        if error.errno == 86:
            raise RuntimeError(ROSETTA_MESSAGE) from None
        raise RuntimeError('Could not check Rosetta 2: ' + str(error)) from None
    if result.returncode:
        raise RuntimeError(ROSETTA_MESSAGE)


def runtime_os_error(error):
    return ROSETTA_MESSAGE if error.errno == 86 else 'Could not start the runtime: ' + str(error)
