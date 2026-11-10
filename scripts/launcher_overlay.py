"""What the in-game launch overlay shows: the Blockintosh icon, the player's gamertag and gamerpic, and a sound.

libBlockintoshMetal (native/game_overlay.m) slides the overlay in when the game's window first appears and reads
these from the game's environment.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEYS = ('BOM_OVERLAY', 'BOM_OVERLAY_GAMERTAG', 'BOM_OVERLAY_GAMERPIC', 'BOM_OVERLAY_ICON', 'BOM_OVERLAY_DPAD',
        'BOM_OVERLAY_BUTTONS')
# the quit hint's D-pad and face buttons, D-Pad Up and the top button lit (a drawn controller without them)
CONTROLS = {'BOM_OVERLAY_DPAD': 'overlay-dpad.png', 'BOM_OVERLAY_BUTTONS': 'overlay-buttons.png'}


FOLDERS = (ROOT.parent, ROOT / 'artifacts/BedrockOnMacOS.app/Contents/Resources',
           ROOT / 'native/BedrockOnMacOS/Sources/BedrockOnMacOS/Resources')


def resources():
    """The launcher app's Resources folder: the packaged app around this backend, or the development build."""
    for folder in FOLDERS:
        if (folder / 'blockintosh.icns').is_file() or (folder / 'app-logo.png').is_file():
            return folder
    return None


def resource(name):
    """A launcher resource by name, from the first folder that has it."""
    return next((folder / name for folder in FOLDERS if (folder / name).is_file()), None)


def configure_launch(profile, env):
    for key in KEYS:
        env.pop(key, None)
    env['BOM_OVERLAY'] = '1'
    folder = resources()
    if folder is not None:
        icon = next((folder / name for name in ('blockintosh.icns', 'app-logo.png') if (folder / name).is_file()), None)
        if icon is not None:
            env['BOM_OVERLAY_ICON'] = str(icon)
    for key, name in CONTROLS.items():
        path = resource(name)
        if path is not None:
            env[key] = str(path)
    try:
        import launcher_accounts as accounts
        identifier = accounts.resolve(profile)
        details = accounts.metadata(identifier) if identifier else {}
    except (OSError, RuntimeError, ValueError):
        details = {}
    if details.get('gamertag'):
        env['BOM_OVERLAY_GAMERTAG'] = details['gamertag']
    if details.get('avatarPath') and Path(details['avatarPath']).is_file():
        env['BOM_OVERLAY_GAMERPIC'] = str(details['avatarPath'])
