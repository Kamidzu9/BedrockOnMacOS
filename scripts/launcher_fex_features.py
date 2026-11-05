"""Per-profile DXR and lane-matched NGX setup for Blockintosh Wine."""
from pathlib import Path

import launcher_graphics as graphics
import launcher_metalsharp as metalsharp

SETTINGS = {'rtx': 'fexRayTracing', 'dlss': 'fexDLSS'}
ENVIRONMENT = {'rtx': 'BOM_FEX_RTX', 'dlss': 'BOM_FEX_DLSS'}


def enabled(identifier, feature):
    value = graphics.read_settings(identifier).get(SETTINGS[feature], False)
    if type(value) is not bool:
        raise ValueError('Invalid FEX graphics preference: ' + feature)
    return value


def save(identifier, feature, value):
    if feature not in SETTINGS or type(value) is not bool:
        raise ValueError('Invalid FEX graphics preference.')
    changes = {SETTINGS[feature]: value}
    if feature == 'dlss' and value:
        changes['fexMetalFXScale'] = 'off'
    graphics.save_settings(identifier, changes)


def configure_launch(identifier, env):
    for feature, name in ENVIRONMENT.items():
        env[name] = '1' if enabled(identifier, feature) else '0'


def prepare(backend, directory, folder, env):
    """Keep overrides and NGX files in this launch's private stage."""
    if backend not in ('fex-mullion', 'fex-vkd3d'):
        return
    rtx = env.get(ENVIRONMENT['rtx'], '0') == '1'
    dlss = env.get(ENVIRONMENT['dlss'], '0') == '1'
    for name in ('MULLION_D3D12_RAYTRACING', 'MULLION_ENABLE_NVEXT', 'WINEMAC_CONFIG_FILE', 'DXVK_CONFIG',
                 'MVK_ENABLE_EXPERIMENTAL_RAY_TRACING', 'MVK_CONFIG_ENABLE_EXPERIMENTAL_RAY_TRACING'):
        env.pop(name, None)
    if backend == 'fex-vkd3d':
        # Experimental: VKD3D follows the profile's RTX toggle (MoltenVK's experimental ray tracing).
        env['MVK_CONFIG_ENABLE_EXPERIMENTAL_RAY_TRACING'] = '1' if rtx else '0'
        if dlss:
            # DLSS's render scale for every mode the game asks for (the lane's NGX core): Minecraft's ray tracing resets
            # its own upscaling option to Quality (2/3). Performance (1/2) traces about 44% fewer rays.
            # BOM_FEX_DLSS_SCALE overrides it: a mode name (ultra_performance ... dlaa) or a scale from 0.25 to 1.
            env['METALSHARP_DLSS_SCALE'] = env.get('BOM_FEX_DLSS_SCALE') or 'performance'
    env['MULLION_D3D12_RAYTRACING'] = '1' if rtx else '0'
    env['MULLION_ENABLE_NVEXT'] = '1' if dlss else '0'
    # The off override also blocks upstream's automatic DLSS discovery, so an
    # inherited NVAPI/NGX core cannot re-enable a disabled profile preference.
    overrides = 'nvngx,_nvngx,nvapi64=' + ('b' if dlss else 'd')
    env['WINEDLLOVERRIDES'] = ';'.join(filter(None, (env.get('WINEDLLOVERRIDES'), overrides)))
    if dlss:
        root = metalsharp.installed_root()
        lane = root / ('lib/vkd3d-proton/x86_64-windows' if backend == 'fex-vkd3d' else 'lib/mullion/aarch64-windows')
        nvapi = lane / 'nvapi64.dll' if backend == 'fex-vkd3d' else root / 'lib/wine/aarch64-windows/nvapi64.dll'
        core = lane / 'nvngx.dll'
        # The game's NGX loader checks the core's Authenticode signature, which the VKD3D lane's builtin stamp,
        # added after signing, breaks: link the signed copy without it (Wine loads the stamped builtin, the same code).
        signed = root / 'lib/vkd3d-proton/ngx-signed/nvngx.dll'
        if backend == 'fex-vkd3d' and signed.is_file():
            core = signed
        sources = {'nvngx.dll': core, '_nvngx.dll': core, 'nvapi64.dll': nvapi}
        existing = {path.name.casefold() for path in Path(directory).iterdir()}
        for name, source in sources.items():
            if not source.is_file():
                raise RuntimeError('Missing matched DLSS-to-MetalFX component: ' + str(source))
            if name in existing:
                raise RuntimeError('The staged game already contains ' + name + '; DLSS bridge was not replaced.')
        for name, source in sources.items():
            (Path(directory) / name).symlink_to(source)
    if dlss or rtx:
        identity = 'dxgi.customVendorId=10de;dxgi.customDeviceId=2704;dxgi.customDeviceDesc="NVIDIA GeForce RTX 4080"'
        config_name = 'DXVK_CONFIG' if backend == 'fex-vkd3d' else 'MULLION_CONFIG'
        env[config_name] = ';'.join(filter(None, (env.get(config_name), identity)))
        config = Path(folder) / 'winemac.conf'
        config.write_text('gpu.vendorId = 10de\ngpu.deviceId = 2704\ngpu.description = "NVIDIA GeForce RTX 4080"\ngpu.driverVersion = 617.14\n')
        env['WINEMAC_CONFIG_FILE'] = str(config.resolve())
    renderer = 'VKD3D' if backend == 'fex-vkd3d' else 'Mullion'
    print('FEX ray tracing: ' + ('on (' + renderer + ')' if rtx else 'off') + '; DLSS via MetalFX: ' +
          ('enabled where the game supplies DLSS' if dlss else 'off') + '.', flush=True)
