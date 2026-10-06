"""Profile graphics selection, separate from runtime and saved game options."""
import json
from pathlib import Path

import launcher_profiles as profiles

BACKENDS = ('d3dmetal', 'dxvk', 'dxmt')
DEFAULT = 'd3dmetal'


def settings_path(identifier):
    record = profiles.find_profile(identifier)
    folder = profiles.DATA / 'profiles' / identifier if record['managed'] else profiles.DATA / 'default'
    return folder / 'launch-settings.json'


def read_backend(identifier):
    path = settings_path(identifier)
    if not path.exists():
        return DEFAULT
    if path.is_symlink() or path.stat().st_size > 16_384:
        raise RuntimeError('The profile launch settings are not a valid local file.')
    value = json.loads(path.read_text())
    backend = value.get('graphicsBackend') if isinstance(value, dict) else None
    if backend not in BACKENDS:
        raise RuntimeError('The profile has an unknown graphics backend. Select D3DMetal in Settings.')
    return backend


def require_supported(backend):
    if backend not in BACKENDS:
        raise RuntimeError('Unknown graphics backend.')
    if backend != DEFAULT:
        raise RuntimeError(backend.upper() + ' is not validated for Minecraft. Use D3DMetal; the installed alternative has no D3D12 implementation.')
    return backend


def save_backend(identifier, backend):
    require_supported(backend)
    path = settings_path(identifier)
    if path.is_symlink() or path.parent.is_symlink():
        raise RuntimeError('Profile launch settings must not be symbolic links.')
    # Keep unknown settings so adding a graphics choice cannot erase future
    # profile preferences. Never alter profile.json, prefixes, or options.txt.
    value = {}
    if path.exists():
        if path.stat().st_size > 16_384:
            raise RuntimeError('The profile launch settings are too large.')
        value = json.loads(path.read_text())
        if not isinstance(value, dict):
            raise RuntimeError('The profile launch settings are invalid.')
    profiles.atomic_json(path, {**value, 'graphicsBackend': backend})
