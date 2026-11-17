"""DLL injection: player-chosen 64-bit DLLs loaded into Minecraft after it starts.

Add-ons → Enhancements → DLL injection. Separate from LeviLamina: nothing is
patched or staged, and the licensed image is not touched. Each DLL is copied
into the profile's enhancement store for the selected build (the same scope as
LeviLamina's mods), so a DLL that is moved or deleted in Finder keeps working.

At launch, wine-handoff starts the native helper (native/dll_injector) with the
game's own Wine and prefix. It waits for Minecraft.Windows.exe, waits the chosen
delay, then loads each enabled DLL in order with LoadLibraryW on a remote
thread. The helper reports one line per DLL; nothing else is recorded.
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import threading
import time

import launcher_enhancements as enhancements
from launcher_paths import ROOT
from launcher_profiles import atomic_json

ID = 'dll-injection'
HELPER = ROOT / 'artifacts/dll-injector/blockintosh-injector.exe'
SETTINGS = 'settings.json'
DELAYS = (0, 5, 10, 20, 30, 60)
DEFAULT_DELAY = 10
MAX_BYTES = 256 * 1024 * 1024
# how long the helper waits for the game process itself (FEX's first start is slow)
GAME_TIMEOUT = 240
# the game host routing a Blockintosh Wine process into the native game host; the helper is an ordinary program
HOST_KEYS = ('BOM_GAME_HOST_EXEC', 'BOM_GAME_HOST_CHAIN', 'BOM_GAME_HOST_TARGET', 'WINELOADERNOEXEC',
             'DYLD_INSERT_LIBRARIES')


def root(prefix, game):
    return enhancements.local(enhancements.base(prefix, game), ID)


def _settings(folder):
    try:
        data = json.loads((folder / SETTINGS).read_text())
    except (OSError, ValueError):
        data = {}
    dlls = [d for d in data.get('dlls', []) if isinstance(d, dict) and isinstance(d.get('file'), str)
            and (folder / 'dlls' / d['file']).is_file()]
    delay = data.get('delaySeconds')
    return {'enabled': data.get('enabled') is True,
            'delaySeconds': delay if delay in DELAYS else DEFAULT_DELAY,
            'dlls': [{'file': d['file'], 'enabled': d.get('enabled', True) is not False,
                      'size': d.get('size', 0), 'sha256': d.get('sha256', '')} for d in dlls]}


def _save(folder, settings):
    folder.mkdir(parents=True, exist_ok=True)
    atomic_json(folder / SETTINGS, settings)


def status(prefix, game):
    folder = root(prefix, game)
    settings = _settings(folder)
    return {**settings, 'helperAvailable': HELPER.is_file(),
            'folder': str(folder / 'dlls') if (folder / 'dlls').is_dir() else None}


def check_dll(data):
    """A 64-bit (x86-64) Windows DLL, the only kind Minecraft for Windows can load."""
    if len(data) < 0x40 or data[:2] != b'MZ':
        raise RuntimeError('This is not a Windows DLL.')
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    if pe + 24 > len(data) or data[pe:pe + 4] != b'PE\0\0':
        raise RuntimeError('This is not a Windows DLL.')
    machine, = struct.unpack_from('<H', data, pe + 4)
    characteristics, = struct.unpack_from('<H', data, pe + 22)
    if not characteristics & 0x2000:
        raise RuntimeError('This is a Windows program, not a DLL.')
    if machine == 0x014c:
        raise RuntimeError('This DLL is 32-bit. Minecraft is 64-bit and can only load 64-bit (x64) DLLs.')
    if machine == 0xaa64:
        raise RuntimeError('This DLL is for Windows on ARM. Minecraft runs as x64; choose the x64 build of this DLL.')
    if machine != 0x8664:
        raise RuntimeError('This DLL is not built for x64 Windows.')


def _safe_name(name):
    stem = re.sub(r'[^A-Za-z0-9._ -]+', '_', Path(name).stem).strip(' .') or 'mod'
    return stem[:80] + '.dll'


def add(prefix, game, source):
    source = Path(source)
    if source.suffix.casefold() != '.dll' or not source.is_file() or source.is_symlink():
        raise RuntimeError('Choose a .dll file.')
    if source.stat().st_size > MAX_BYTES:
        raise RuntimeError('This DLL is larger than 256 MB.')
    data = source.read_bytes()
    check_dll(data)
    folder = root(prefix, game)
    settings = _settings(folder)
    name = _safe_name(source.name)
    target = enhancements.local(folder, 'dlls/' + name)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name('.' + name + '.partial')
    temporary.write_bytes(data)
    temporary.replace(target)
    record = {'file': name, 'enabled': True, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    replaced = any(d['file'] == name for d in settings['dlls'])
    settings['dlls'] = [record if d['file'] == name else d for d in settings['dlls']] if replaced else settings['dlls'] + [record]
    # the first DLL turns injection on; later ones keep the player's choice
    if not replaced and len(settings['dlls']) == 1:
        settings['enabled'] = True
    _save(folder, settings)
    print(('Replaced ' if replaced else 'Added ') + name + ' for DLL injection. Loads into Minecraft on its next launch.',
          flush=True)
    return status(prefix, game)


def remove(prefix, game, name):
    folder = root(prefix, game)
    settings = _settings(folder)
    if not any(d['file'] == name for d in settings['dlls']):
        raise RuntimeError('That DLL is no longer in the list.')
    enhancements.local(folder, 'dlls/' + name).unlink(missing_ok=True)
    settings['dlls'] = [d for d in settings['dlls'] if d['file'] != name]
    _save(folder, settings)
    print('Removed ' + name + ' from DLL injection.', flush=True)
    return status(prefix, game)


def configure(prefix, game, enabled=None, delay=None, dll=None, dll_enabled=None):
    folder = root(prefix, game)
    settings = _settings(folder)
    if enabled is not None:
        settings['enabled'] = enabled
    if delay is not None:
        if delay not in DELAYS:
            raise RuntimeError('Choose a delay of ' + ', '.join(map(str, DELAYS)) + ' seconds.')
        settings['delaySeconds'] = delay
    if dll is not None:
        if not any(d['file'] == dll for d in settings['dlls']):
            raise RuntimeError('That DLL is no longer in the list.')
        for d in settings['dlls']:
            if d['file'] == dll:
                d['enabled'] = dll_enabled is not False
    _save(folder, settings)
    return status(prefix, game)


def plan(prefix, game):
    """The DLLs to load at this launch, in order, and the delay; None when injection is off or empty."""
    folder = root(prefix, game)
    settings = _settings(folder)
    dlls = [folder / 'dlls' / d['file'] for d in settings['dlls'] if d['enabled']]
    if not settings['enabled'] or not dlls:
        return None
    return dlls, settings['delaySeconds']


def windows_path(path):
    return 'Z:' + str(Path(path)).replace('/', '\\')


def start(prefix, game, wine, env, emit=print):
    """Start the helper beside the game; returns its process (or None). Never stops the game from launching."""
    try:
        launch = plan(prefix, game)
    except (OSError, RuntimeError) as error:
        emit('DLL injection skipped: ' + str(error))
        return None
    if launch is None:
        return None
    dlls, delay = launch
    if not HELPER.is_file():
        emit('DLL injection skipped: the injector helper is missing from this Blockintosh build.')
        return None
    helper_env = {key: value for key, value in env.items() if key not in HOST_KEYS}
    helper_env['WINEDEBUG'] = '-all'
    command = [str(wine), str(HELPER), 'inject', str(GAME_TIMEOUT), str(delay * 1000)] + [windows_path(d) for d in dlls]
    emit('DLL injection: loading ' + str(len(dlls)) + ' DLL' + ('s' if len(dlls) != 1 else '') +
         ' after Minecraft starts' + (' (+' + str(delay) + ' s)' if delay else '') + '.')
    try:
        process = subprocess.Popen(command, env=helper_env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   stdin=subprocess.DEVNULL, text=True, errors='replace')
    except OSError as error:
        emit('DLL injection could not start: ' + str(error))
        return None
    names = {windows_path(d): d.name for d in dlls}

    def report():
        for line in process.stdout:
            line = line.strip()
            for path, name in names.items():
                line = line.replace(path, name)
            if line.startswith('ok '):
                emit('DLL injection: loaded ' + line[3:] + '.')
            elif line:
                emit('DLL injection: ' + line.removeprefix('fail ') + '.')
    threading.Thread(target=report, daemon=True).start()
    return process


def stop(process, timeout=2):
    """The game ended: the helper has nothing left to do."""
    if process is None or process.poll() is not None:
        return
    process.terminate()
    deadline = time.monotonic() + timeout
    while process.poll() is None and time.monotonic() < deadline:
        time.sleep(0.05)
    if process.poll() is None:
        process.kill()
