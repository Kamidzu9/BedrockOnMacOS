"""Profile graphics selection, separate from runtime and saved game options."""
import json
from pathlib import Path

import launcher_profiles as profiles

BACKENDS = ('d3dmetal', 'dxvk', 'dxmt')
ENABLED_BACKENDS = ('d3dmetal', 'dxmt')
DEFAULT = 'd3dmetal'
RUNTIME_ROOT = Path.home() / 'Library/Application Support/com.gamemac.www/wine-engine'


def runtime_plan(backend, root=None, *, d3d11_only=False):
    """Describe the selected stack without modifying any Wine prefix.

    DXVK needs VKD3D for D3D12. DXMT implements D3D11 only, so its test path
    explicitly uses the engine's built-in D3D12, never an inherited GPTK path.
    Wine builtin DLLs use WINEDLLPATH. Native PE components must also be
    exposed beside the staged executable; Wine ignores them in WINEDLLPATH.
    Never copy graphics DLLs into a player's system32.
    """
    if backend not in BACKENDS:
        raise RuntimeError('Unknown graphics backend.')
    downloads = Path(root or RUNTIME_ROOT) / 'downloads'
    native = {}
    if backend == 'd3dmetal':
        gptk = downloads / 'gptk-4.0-2'
        components = [gptk / 'wine']
        environment = {'WINE_GPTK_LIBD3DSHARED_PATH': str(gptk / 'external/libd3dshared.dylib')}
        required = [gptk / 'wine/x86_64-windows/d3d12.dll', gptk / 'external/libd3dshared.dylib']
        overrides = ['d3d11,d3d12,dxgi=n,b']
        description = 'D3DMetal · D3D11/12 · Verified baseline'
    elif backend == 'dxvk':
        dxvk = downloads / 'dxvk-1.10.3'
        vkd3d = downloads / 'vkd3d-proton-3.0.1'
        molten = downloads / 'MoltenVK-1.4.2-USE_METAL_PRIVATE_API/external/libMoltenVK.dylib'
        components = [vkd3d / 'wine', dxvk / 'wine']
        environment = {'WINE_SONAME_LIBVULKAN': str(molten)}
        required = [dxvk / 'wine/x86_64-windows/d3d11.dll', vkd3d / 'wine/x86_64-windows/d3d12.dll',
                    vkd3d / 'wine/x86_64-windows/d3d12core.dll', vkd3d / 'wine/x86_64-windows/dxgi.dll', molten]
        overrides = ['d3d11,d3d12,d3d12core,dxgi=n,b']
        native = {name: str(vkd3d / 'wine/x86_64-windows' / name)
                  for name in ('dxgi.dll', 'd3d12.dll', 'd3d12core.dll')}
        description = 'DXVK + VKD3D · Disabled pending DX12 support'
    else:
        dxmt = downloads / 'dxmt-v0.80'
        molten = downloads / 'MoltenVK-1.4.2-USE_METAL_PRIVATE_API/external/libMoltenVK.dylib'
        components = [dxmt / 'wine']
        environment = {'WINE_SONAME_LIBVULKAN': str(molten)}
        required = [dxmt / 'wine/x86_64-windows/d3d11.dll', dxmt / 'wine/x86_64-windows/dxgi.dll',
                    dxmt / 'wine/x86_64-unix/winemetal.so', molten]
        # Wine's AGS helper assumes a Wine DXGI adapter. DXMT returns its own
        # adapter; AGS crashes before Minecraft can try the D3D11 fallback.
        overrides = ['d3d11,dxgi=n,b', 'd3d12,d3d12core=b', 'amd_ags_x64=d']
        description = 'DXMT · D3D11 · Experimental'
    if d3d11_only:
        native = {}
        if backend == 'dxvk':
            components = [dxvk / 'wine']
            required = [dxvk / 'wine/x86_64-windows/d3d11.dll', molten]
            overrides = ['d3d11=n,b', 'dxgi=b']
        else:
            overrides = [value for value in overrides if 'd3d12' not in value]
            if 'd3d11,dxgi=n,b' not in overrides:
                overrides.append('d3d11,dxgi=n,b')
        overrides.append('d3d12,d3d12core=d')
    missing = [str(path) for path in required if not path.is_file()]
    return {'id': backend, 'available': not missing, 'experimental': backend != DEFAULT,
            'description': description, 'components': list(map(str, components)),
            'environment': environment, 'overrides': overrides, 'native': native, 'missing': missing}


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
             'available': backend in ENABLED_BACKENDS and plan['available']}
            for backend in BACKENDS for plan in [runtime_plan(backend)]]


def apply_environment(backend, env, root=None, *, d3d11_only=False):
    plan = runtime_plan(backend, root, d3d11_only=d3d11_only)
    if plan['missing']:
        raise RuntimeError('Missing ' + backend.upper() + ' component: ' + plan['missing'][0])
    # Clear graphics inheritance so choosing an experiment cannot silently
    # retain D3DMetal or a Vulkan override from a prior launch/shell.
    for key in ('WINE_GPTK_LIBD3DSHARED_PATH', 'WINE_SONAME_LIBVULKAN', 'WINEDLLPATH',
                'DXVK_CONFIG_FILE', 'DXMT_CONFIG_FILE', 'VK_ICD_FILENAMES', 'VK_DRIVER_FILES',
                'BOM_VKD3D_ALLOW_NO_TRANSFORM_FEEDBACK'):
        env.pop(key, None)
    env.update(plan['environment'])
    env['WINEDLLPATH'] = ':'.join(plan['components'])
    return plan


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
    if backend not in ENABLED_BACKENDS:
        raise RuntimeError('DXVK is disabled pending DX12 support. Select DXMT or D3DMetal in Settings.')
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
