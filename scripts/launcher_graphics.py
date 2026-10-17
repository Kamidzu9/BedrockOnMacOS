"""Profile graphics selection, separate from runtime and saved game options."""
import json
from pathlib import Path

import launcher_profiles as profiles
from launcher_paths import RUNTIME_ROOT

# Retired IDs are accepted only when reading preferences/old shortcuts.
RETIRED_BACKENDS = ('dxvk', 'dxmt', 'd3dmetal-gptk4b3')
BACKENDS = ('d3dmetal',)
DEFAULT = 'd3dmetal'


def experimental_d3d12_plan(directory):
    """Explicit diagnostic bundle; never added to player backend selection."""
    directory = Path(directory).resolve()
    native = {name: str(directory / name) for name in ('dxgi.dll', 'd3d12.dll', 'd3d12core.dll')}
    library = directory / 'libMoltenVK.dylib'
    for source in (*native.values(), str(library)):
        if not Path(source).is_file():
            raise RuntimeError('Missing experimental D3D12 component: ' + source)
    return {'native': native, 'environment': {'WINE_SONAME_LIBVULKAN': str(library)},
            'overrides': ['d3d12,d3d12core,dxgi=n,b'], 'components': [],
            'description': 'External VKD3D + MoltenVK diagnostic'}


def canonical_backend(backend):
    return DEFAULT if backend in RETIRED_BACKENDS else backend


def runtime_plan(backend, root=None, *, d3d11_only=False):
    """Use the pinned GPTK 4 beta 3 stack without changing player prefixes."""
    require_supported(backend)
    gptk = Path(root or RUNTIME_ROOT) / 'downloads/gptk-4.0-3'
    required = [gptk / 'wine/x86_64-windows' / name
                for name in ('d3d11.dll', 'd3d12.dll', 'd3d12core.dll', 'dxgi.dll')]
    required += [gptk / 'external/libd3dshared.dylib',
                 gptk / 'external/D3DMetal.framework/Versions/A/D3DMetal']
    overrides = ['d3d11,dxgi=b', 'd3d12,d3d12core=d'] if d3d11_only else ['d3d11,d3d12,d3d12core,dxgi=b']
    return {'id': backend, 'available': all(path.is_file() for path in required),
            'experimental': False, 'description': 'D3DMetal · GPTK 4 beta 3 · D3D11/12',
            'components': [str(gptk / 'wine')],
            'environment': {'CX_ACTIVE_GRAPHICS_BACKEND': 'd3dmetal',
                            'WINEDLLPATH_PREPEND': str(gptk / 'wine'),
                            'CX_APPLEGPTK_LIBD3DSHARED_PATH': str(gptk / 'external/libd3dshared.dylib')},
            'overrides': overrides, 'native': {},
            'missing': [str(path) for path in required if not path.is_file()]}


def stage_native(plan, directory):
    """Expose native graphics DLLs for this launch, without changing the prefix."""
    directory = Path(directory)
    # Check every destination before creating links so collisions never partially
    # replace the game's own DLLs. The handoff owns this temporary RAM directory.
    existing = {path.name.casefold() for path in directory.iterdir()}
    for name, source in plan['native'].items():
        if name.casefold() in existing:
            raise RuntimeError('The staged game already contains ' + name + '; graphics DLL was not replaced.')
        if not Path(source).is_file():
            raise RuntimeError('Missing native graphics DLL: ' + source)
    for name, source in plan['native'].items():
        (directory / name).symlink_to(source)


def available_backends():
    return [{**{key: plan[key] for key in ('id', 'experimental', 'description')},
             'available': plan['available']}
            for backend in BACKENDS
            for plan in [runtime_plan(backend)]]


def apply_environment(backend, env, root=None, *, d3d11_only=False):
    plan = runtime_plan(backend, root, d3d11_only=d3d11_only)
    if plan['missing']:
        raise RuntimeError('Missing ' + backend.upper() + ' component: ' + plan['missing'][0])
    # Clear inherited overrides before selecting the pinned renderer.
    for key in ('CX_ACTIVE_GRAPHICS_BACKEND', 'CX_APPLEGPTK_LIBD3DSHARED_PATH', 'WINEDLLPATH_PREPEND', 'WINE_GPTK_LIBD3DSHARED_PATH', 'WINE_SONAME_LIBVULKAN', 'WINEDLLPATH',
                'DXVK_CONFIG_FILE', 'DXMT_CONFIG_FILE', 'VK_ICD_FILENAMES', 'VK_DRIVER_FILES',
                'BOM_VKD3D_ALLOW_NO_TRANSFORM_FEEDBACK', 'BOM_EXPERIMENTAL_VKD3D_RUNTIME',
                'BOM_METAL_COMPATIBILITY_LIBRARY'):
        env.pop(key, None)
    env.update(plan['environment'])
    env['WINEDLLPATH'] = ':'.join(plan['components'])
    return plan


def settings_path(identifier):
    record = profiles.find_profile(identifier)
    folder = profiles.DATA / 'profiles' / identifier if record['managed'] else profiles.DATA / 'default'
    return folder / 'launch-settings.json'


def read_settings(identifier):
    path = settings_path(identifier)
    if path.is_symlink() or path.parent.is_symlink():
        raise RuntimeError('Profile launch settings must not be symbolic links.')
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_size > 16_384:
        raise RuntimeError('The profile launch settings are not a valid local file.')
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise RuntimeError('The profile launch settings are invalid.')
    return value


def read_backend(identifier):
    backend = canonical_backend(read_settings(identifier).get('graphicsBackend', DEFAULT))
    if backend not in BACKENDS:
        raise RuntimeError('The profile has an unknown graphics backend. Select D3DMetal in Settings.')
    return backend


def require_supported(backend):
    if backend not in BACKENDS:
        raise RuntimeError('Unknown graphics backend. Select D3DMetal in Settings.')
    return backend


def save_settings(identifier, changes):
    path = settings_path(identifier)
    value = read_settings(identifier)
    profiles.atomic_json(path, {**value, **changes})


def save_backend(identifier, backend):
    require_supported(backend)
    save_settings(identifier, {'graphicsBackend': backend})
