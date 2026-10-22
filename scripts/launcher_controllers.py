"""Expose Sony pads through mcSoda's SDL-to-XInput controller mapping."""
from pathlib import Path
import subprocess

from prefix_setup import configure_registry


WINEBUS = r'System\CurrentControlSet\Services\WineBus'
# Match Wine's is_dualshock4_gamepad / is_dualsense_gamepad device lists.
SONY_PRODUCTS = ('05c4', '09cc', '0ba0', '0ce6', '0df2')


def environment(env):
    # Set before wineboot or any helper starts the shared WineBus service.
    # SDL handles USB/Bluetooth report differences and the physical button layout.
    env['SDL_JOYSTICK_HIDAPI_PS4'] = '1'
    env['SDL_JOYSTICK_HIDAPI_PS5'] = '1'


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
