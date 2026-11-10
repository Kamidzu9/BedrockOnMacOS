"""Expose Sony pads through mcSoda's SDL-to-XInput controller mapping."""
import hashlib
import os
from pathlib import Path
import subprocess

from launcher_paths import DATA
from prefix_setup import configure_registry


WINEBUS = r'System\CurrentControlSet\Services\WineBus'
# Match Wine's is_dualshock4_gamepad / is_dualsense_gamepad device lists.
SONY_PRODUCTS = ('05c4', '09cc', '0ba0', '0ce6', '0df2')
SDL_LIBRARY = 'libSDL2-2.0.0.dylib'
DYLD_DEFAULT_FALLBACK = [str(Path.home() / 'lib'), '/usr/local/lib', '/usr/lib']


def environment(env, wine=None):
    # Set before wineboot or any helper starts the shared WineBus service.
    # SDL handles USB/Bluetooth report differences and the physical button layout.
    env['SDL_JOYSTICK_HIDAPI_PS4'] = '1'
    env['SDL_JOYSTICK_HIDAPI_PS5'] = '1'
    if wine is not None:
        sdl_search_path(env, wine)


def sdl_search_path(env, wine):
    """Let WineBus find the engine's own SDL2.

    winebus.so loads SDL by its bare name (dlopen of libSDL2-2.0.0.dylib), which macOS resolves only through
    winebus.so's LC_RPATHs and the dyld search paths. Blockintosh Wine 3.0's x86_64 winebus.so searches only its own
    folder (lib/wine/x86_64-unix), not lib/ where the engine keeps SDL, so its SDL bus never starts and, with raw Sony
    HID turned off below, no controller reaches the game. A launcher-owned folder holding only a link to the engine's
    SDL goes first on DYLD_FALLBACK_LIBRARY_PATH (Wine's binaries are entitled to read it), so no other library the
    engine loads by bare name (FreeType, Vulkan, GnuTLS) is found anywhere new. The arm64 engine already finds SDL
    through its rpath; the link is the same file, so both runtimes behave alike.
    """
    library = Path(wine).resolve().parent.parent / 'lib' / SDL_LIBRARY
    if not library.is_file():
        return None
    folder = DATA / 'controller-sdl' / hashlib.sha256(str(library).encode()).hexdigest()[:16]
    link = folder / SDL_LIBRARY
    if not (link.is_symlink() and os.readlink(link) == str(library)):
        folder.mkdir(parents=True, exist_ok=True)
        staged = folder / ('.' + SDL_LIBRARY + '.' + str(os.getpid()))
        staged.unlink(missing_ok=True)
        staged.symlink_to(library)
        os.replace(staged, link)
    current = [part for part in env.get('DYLD_FALLBACK_LIBRARY_PATH', '').split(':') if part and part != str(folder)]
    # dyld's own defaults apply only while the variable is unset, so keep them once it is.
    env['DYLD_FALLBACK_LIBRARY_PATH'] = ':'.join([str(folder)] + (current or DYLD_DEFAULT_FALLBACK))
    return folder


def apply(wine, prefix, env):
    entries = {WINEBUS: {'Enable SDL': 1, 'Map Controllers': 1}}
    # Wine otherwise prefers raw Sony HID reports over its mapped SDL device.
    # Limit the override to these pads; other HID devices keep their defaults.
    for product in SONY_PRODUCTS:
        entries[WINEBUS + r'\Devices\054c/' + product] = {'Hidraw': 0}
    changed = configure_registry(wine, prefix, env, entries)
    if changed:
        # WineBus caches its device policy at service startup. Flush the import
        # and restart only this profile, including when upgrading an old prefix.
        server = Path(wine).parent / 'wineserver'
        for flag in ('-k', '-w'):
            result = subprocess.run([str(server), flag], env=env, capture_output=True, timeout=25)
            if result.returncode and not (flag == '-k' and result.returncode == 1):
                raise RuntimeError('The selected Wine session could not restart for its controller settings.')
    print('Controllers: SDL Xbox-compatible mapping enabled for DualShock 4 and DualSense.', flush=True)
    return changed
