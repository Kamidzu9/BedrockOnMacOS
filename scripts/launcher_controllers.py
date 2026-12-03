"""Configure SDL controller discovery and Sony mapping for Blockintosh's Wine sessions."""
import hashlib
import os
from pathlib import Path
import subprocess

from launcher_paths import DATA
from launcher_wine_paths import wine_prefix
from prefix_setup import configure_registry


WINEBUS = r'System\CurrentControlSet\Services\WineBus'
PENDING_RESTART = '.blockintosh-controllers-pending'
# Match Wine's is_dualshock4_gamepad / is_dualsense_gamepad device lists.
SONY_PRODUCTS = ('05c4', '09cc', '0ba0', '0ce6', '0df2')
SDL_LIBRARY = 'libSDL2-2.0.0.dylib'
DYLD_DEFAULT_FALLBACK = [str(Path.home() / 'lib'), '/usr/local/lib', '/usr/lib']


def environment(env, wine=None):
    # Set before wineboot or any helper starts the shared WineBus service.
    # SDL handles USB/Bluetooth report differences and the physical button layout.
    env['SDL_JOYSTICK_HIDAPI_PS4'] = '1'
    env['SDL_JOYSTICK_HIDAPI_PS5'] = '1'
    # On macOS, GameController can report a generic HID gamepad as supported
    # (supportsHIDDevice: returns true) without exposing a usable GCController.
    # SDL 2.32's MFi backend then adds nothing, and its IOKit driver returns
    # early because IOS_SupportedHIDDevice() reports the pad as handled. Let
    # WineBus use IOKit; DualShock/DualSense still use HIDAPI above, and an
    # explicit SDL_JOYSTICK_MFI=1 keeps the GameController path for MFi pads.
    # Reported on macOS 15 as well as 27; see libsdl-org/SDL#16473.
    env.setdefault('SDL_JOYSTICK_MFI', '0')
    if wine is not None:
        sdl_search_path(env, wine)


def _sdl_library(wine):
    return Path(wine).resolve().parent.parent / 'lib' / SDL_LIBRARY


def sdl_search_path(env, wine):
    """Let WineBus find the engine's own SDL2.

    winebus.so loads SDL by its bare name (dlopen of libSDL2-2.0.0.dylib), which macOS resolves only through
    winebus.so's LC_RPATHs and the dyld search paths. Blockintosh Wine 6.0's x86_64 winebus.so searches only its own
    folder (lib/wine/x86_64-unix), not lib/ where the engine keeps SDL, so its SDL bus never starts and, with raw Sony
    HID turned off below, no controller reaches the game. A launcher-owned folder holding only a link to the engine's
    SDL goes first on DYLD_FALLBACK_LIBRARY_PATH (Wine's binaries are entitled to read it), so no other library the
    engine loads by bare name (FreeType, Vulkan, GnuTLS) is found anywhere new. The arm64 engine already finds SDL
    through its rpath; the link is the same file, so both runtimes behave alike.
    """
    library = _sdl_library(wine)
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
    prefix = wine_prefix(prefix)
    pending = prefix / PENDING_RESTART
    entries = {WINEBUS: {'Enable SDL': 1, 'Map Controllers': 1}}
    # Wine otherwise prefers raw Sony HID reports over its mapped SDL device.
    # Only turn raw HID off when SDL can actually provide the mapped device;
    # otherwise restore Wine's raw-HID fallback.
    sdl = env.get('SDL_JOYSTICK_HIDAPI', '1') != '0' and _sdl_library(wine).is_file()
    for product in SONY_PRODUCTS:
        entries[WINEBUS + r'\Devices\054c/' + product] = {'Hidraw': 0 if sdl else 1}
    changed = configure_registry(wine, prefix, env, entries)
    if changed:
        pending.touch()
    if changed or pending.is_file():
        # WineBus caches its device policy at service startup. Flush the import
        # and restart only this profile, including when upgrading an old prefix.
        # Keep the marker until the restart succeeds, so a failed attempt is
        # retried on the next launch even though the registry already matches.
        server = Path(wine).parent / 'wineserver'
        for flag in ('-k', '-w'):
            try:
                result = subprocess.run([str(server), flag], env=env, capture_output=True, timeout=25)
            except subprocess.TimeoutExpired as error:
                raise RuntimeError('The selected Wine session could not restart for its controller settings.') from error
            if result.returncode and not (flag == '-k' and result.returncode == 1):
                raise RuntimeError('The selected Wine session could not restart for its controller settings.')
        pending.unlink(missing_ok=True)
    if sdl:
        print('Controllers: SDL Xbox-compatible mapping enabled for DualShock 4 and DualSense.', flush=True)
    else:
        print('Controllers: SDL mapping unavailable; Sony pads keep raw HID.', flush=True)
    return changed
