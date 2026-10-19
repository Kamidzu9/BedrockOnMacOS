"""Compare installed graphics stacks in a dedicated prefix, without game/account data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import launcher_graphics as graphics
from launcher_paths import engine_root


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=graphics.BACKENDS, action='append')
    parser.add_argument('--gptk4-metal4', action='store_true', help='Diagnostic: opt back into GPTK 4 Metal 4 instead of the macOS 27 compatibility backend')
    parser.add_argument('--api', choices=('d3d11', 'd3d12'), action='append')
    parser.add_argument('--execute-indirect', action='store_true', help='Verify root-CBV changes with direct and indirect draws and GPU pixel readback (D3D12 only)')
    parser.add_argument('--indirect-feature-level', choices=('12_1','11_1','11_0'), default='12_1', help='Feature level for the diagnostic pixel test; Bedrock still requires 12_1')
    parser.add_argument('--msaa-pixel-shader', type=Path, help='Local diagnostic DXIL sprite shader using cb1, t0, s0; requires --msaa-pixels')
    parser.add_argument('--msaa-pixels', action='store_true', help='Check MSAA sample masks, alpha blending and resolve through pixel readback (requires --execute-indirect)')
    parser.add_argument('--rov-pixels', action='store_true', help='Verify rasterizer-ordered texture writes at one and four samples through D3D12')
    parser.add_argument('--vkd3d-debug', choices=('none', 'err', 'warn', 'fixme', 'info', 'trace'), default='info')
    parser.add_argument('--without-native-staging', action='store_true', help='Reproduce the old WINEDLLPATH-only launch')
    parser.add_argument('--d3d11-only', action='store_true', help='Exclude VKD3D and disable D3D12 for a D3D11-only experiment')
    parser.add_argument('--wine-dxgi', action='store_true', help='Test native VKD3D with the engine DXGI instead of bundled DXVK DXGI')
    parser.add_argument('--moltenvk', choices=('1.4.2', '1.4.1', '1.2.1'), default='1.4.2')
    parser.add_argument('--vulkan-library', type=Path, help='Compare an independently installed macOS Vulkan library')
    parser.add_argument('--vulkan-icd', type=Path, help='Select one Vulkan driver manifest through the external Vulkan loader')
    parser.add_argument('--vkd3d-dir', type=Path, help='Use independently verified native d3d12.dll and d3d12core.dll')
    parser.add_argument('--dxgi-dll', type=Path, help='Stage the DXGI provider matched to an external D3D12 runtime')
    parser.add_argument('--wine', type=Path, help='Compare an independently installed Wine executable')
    parser.add_argument('--fex', action='store_true', help='Use the installed ARM64EC Wine/FEX engine in the new diagnostic prefix')
    parser.add_argument('--builtin-dllpath', type=Path, help='Compare a dedicated Wine builtin graphics overlay')
    parser.add_argument('--allow-no-transform-feedback', action='store_true', help='Opt into the local VKD3D experiment; does not implement missing stream-output support')
    parser.add_argument('--output', type=Path, default=root / 'artifacts/graphics-investigation')
    args = parser.parse_args()
    if args.gptk4_metal4 and args.backend != ['d3dmetal']:
        parser.error('--gptk4-metal4 requires --backend d3dmetal')
    if args.execute_indirect and args.api != ['d3d12']:
        parser.error('--execute-indirect requires --api d3d12')
    if args.indirect_feature_level != '12_1' and not args.execute_indirect:
        parser.error('--indirect-feature-level requires --execute-indirect')
    if args.msaa_pixel_shader and (not args.msaa_pixels or not args.msaa_pixel_shader.is_file()):
        parser.error('--msaa-pixel-shader requires --msaa-pixels and an existing local file')
    if args.msaa_pixels and not args.execute_indirect:
        parser.error('--msaa-pixels requires --execute-indirect')
    if args.rov_pixels and not args.execute_indirect:
        parser.error('--rov-pixels requires --execute-indirect')
    if args.dxgi_dll and (args.wine_dxgi or args.builtin_dllpath):
        parser.error('--dxgi-dll cannot be combined with --wine-dxgi or --builtin-dllpath')
    driver_files = []
    if args.vulkan_icd:
        if not args.vulkan_library:
            parser.error('--vulkan-icd requires --vulkan-library pointing to the Vulkan loader')
        manifest = args.vulkan_icd.resolve()
        if not manifest.is_file():
            parser.error('Missing Vulkan driver manifest: ' + str(manifest))
        driver = Path(json.loads(manifest.read_text())['ICD']['library_path'])
        if not driver.is_absolute():
            driver = manifest.parent / driver
        driver = driver.resolve()
        if not driver.is_file():
            parser.error('Missing Vulkan driver library: ' + str(driver))
        driver_files = [manifest, driver]
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    engine = engine_root('gamehub-fex' if args.fex else 'gamehub-x64')
    wine, server = engine / 'bin/wine', engine / 'bin/wineserver'
    if args.wine:
        wine = args.wine.resolve()
        server = wine.parent / 'wineserver'
    compiler = shutil.which('x86_64-w64-mingw32-gcc')
    if not compiler or not wine.is_file() or not server.is_file():
        raise SystemExit('Install the diagnostic compiler and community mcSoda x64 runtime first.')
    binary = output / 'graphics_probe.exe'
    subprocess.run([compiler, str(root / 'tests/graphics_probe.c'), '-o', str(binary),
                    '-DINDIRECT_TEST_FEATURE_LEVEL=D3D_FEATURE_LEVEL_' + args.indirect_feature_level,
                    *(['-DTEST_ROV_PIXELS=1'] if args.rov_pixels else []),
                    *(['-DTEST_MSAA_PIXELS=1'] if args.msaa_pixels else []),
                    '-Wall', '-Wextra', '-Wno-cast-function-type', '-luuid'], check=True)
    prefix = Path(tempfile.mkdtemp(prefix='device-probe-prefix-', dir=output))
    records = []
    env = dict(os.environ)
    env['WINEPREFIX'] = str(prefix)
    env.pop('BOM_MSAA_PIXEL_SHADER', None)
    if args.msaa_pixel_shader:
        env['BOM_MSAA_PIXEL_SHADER'] = 'Z:' + str(args.msaa_pixel_shader.resolve()).replace('/', '\\')
    env['WINEDEBUG'] = '+loaddll,+seh,+dxvk,+d3d11'
    env['DXVK_LOG_LEVEL'] = 'info'
    env['DXVK_LOG_PATH'] = str(output)
    env['VKD3D_SHADER_CACHE_PATH'] = str(output)
    env.pop('BOM_VKD3D_ALLOW_NO_TRANSFORM_FEEDBACK', None)
    fex_initialized = False
    try:
        for backend in args.backend or graphics.BACKENDS:
            plan = graphics.apply_environment(backend, env, d3d11_only=args.d3d11_only, metal4=args.gptk4_metal4)
            if args.allow_no_transform_feedback:
                env['BOM_VKD3D_ALLOW_NO_TRANSFORM_FEEDBACK'] = '1'
            if args.wine_dxgi:
                plan['native'].pop('dxgi.dll', None)
                env['WINEDLLPATH'] = ':'.join(path for path in plan['components'] if 'vkd3d-proton' not in path)
                plan['overrides'] = [*plan['overrides'], 'dxgi=b']
            if args.vkd3d_dir:
                for name in ('d3d12.dll', 'd3d12core.dll'):
                    source = args.vkd3d_dir.resolve() / name
                    if not source.is_file():
                        raise SystemExit('Missing external VKD3D DLL: ' + str(source))
                    plan['native'][name] = str(source)
                plan['overrides'].append('d3d12,d3d12core=n,b')
            if args.dxgi_dll:
                source = args.dxgi_dll.resolve()
                if not source.is_file():
                    raise SystemExit('Missing external DXGI DLL: ' + str(source))
                plan['native']['dxgi.dll'] = str(source)
                plan['overrides'].append('dxgi=n,b')
            if args.builtin_dllpath:
                env['WINEDLLPATH'] = str(args.builtin_dllpath.resolve())
                plan['native'] = {}
                plan['overrides'] = ['dxgi=b', 'd3d12,d3d12core,libvkd3d-1,libvkd3d-utils-1,libvkd3d-shader-1=b']
            if plan['environment'].get('CX_ACTIVE_GRAPHICS_BACKEND') != 'd3dmetal':
                version = {'1.4.2': 'MoltenVK-1.4.2-USE_METAL_PRIVATE_API',
                           '1.4.1': 'MoltenVK-v1.4.1', '1.2.1': 'MoltenVK-v1.2.1'}[args.moltenvk]
                molten = graphics.RUNTIME_ROOT / 'downloads' / version / 'external/libMoltenVK.dylib'
                if not molten.is_file():
                    raise SystemExit('Missing installed MoltenVK: ' + str(molten))
                env['WINE_SONAME_LIBVULKAN'] = str(molten)
            if args.vulkan_library:
                if not args.vulkan_library.is_file():
                    raise SystemExit('Missing Vulkan library: ' + str(args.vulkan_library))
                env['WINE_SONAME_LIBVULKAN'] = str(args.vulkan_library.resolve())
            if args.vulkan_icd:
                env['VK_DRIVER_FILES'] = str(args.vulkan_icd.resolve())
                env['VK_LOADER_DEBUG'] = 'error,warn,driver'
            env['VKD3D_DEBUG'] = args.vkd3d_debug
            env['WINEDLLOVERRIDES'] = ';'.join(['winemenubuilder.exe=d', *plan['overrides']])
            if args.fex:
                fex = graphics.RUNTIME_ROOT / 'downloads/FEX-0826/wine'
                if not fex.is_dir():
                    raise SystemExit('Missing installed FEX component: ' + str(fex))
                env['WINEDLLPATH'] = str(fex) + ':' + env['WINEDLLPATH']
                env['WINEDLLOVERRIDES'] += ';libarm64ecfex=n,b;libwow64fex=n,b'
                if not fex_initialized:
                    with (output / 'fex-initialize.log').open('w') as diagnostics:
                        for architecture, dll in (('amd64', 'libarm64ecfex.dll'), ('x86', 'libwow64fex.dll')):
                            subprocess.run([str(wine), 'reg', 'add',
                                'HKLM\\Software\\Microsoft\\Wow64\\' + architecture,
                                '/ve', '/d', dll, '/f'], env=env, check=True,
                                stdout=diagnostics, stderr=subprocess.STDOUT, timeout=60)
                    fex_initialized = True
            component_files = [wine, binary, *map(Path, plan['native'].values()), *driver_files]
            if env.get('WINE_SONAME_LIBVULKAN'):
                component_files.append(Path(env['WINE_SONAME_LIBVULKAN']))
            provenance = []
            for component in component_files:
                with component.open('rb') as stream:
                    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                provenance.append({'path': str(component), 'sha256': digest})
            stage = Path(tempfile.mkdtemp(prefix=backend + '-stage-', dir=output))
            staged_binary = stage / binary.name
            shutil.copy2(binary, staged_binary)
            if not args.without_native_staging:
                graphics.stage_native(plan, stage)
            for api in args.api or ('d3d11', 'd3d12'):
                label = backend + '-' + api
                log = output / (label + '.log')
                with (output / (label + '-wine.log')).open('w') as diagnostics:
                    try:
                        result = subprocess.run([str(wine), str(staged_binary), api,
                            'Z:' + str(log).replace('/', '\\')] + (['indirect'] if args.execute_indirect else []), env=env,
                            stdout=diagnostics, stderr=subprocess.STDOUT, timeout=60)
                        code = result.returncode
                    except subprocess.TimeoutExpired:
                        code = 'timeout'
                report = log.read_text(errors='replace') if log.exists() else 'Probe did not start.'
                record = {'backend': backend, 'api': api, 'exitCode': code,
                          'overrides': env['WINEDLLOVERRIDES'], 'report': report,
                          'wineDllPath': env['WINEDLLPATH'], 'components': provenance,
                          'vulkanDriverManifest': env.get('VK_DRIVER_FILES'),
                          'fex': args.fex,
                          'probeSourceSha256': {str(source): hashlib.sha256(source.read_bytes()).hexdigest() for source in (root / 'tests/graphics_probe.c', root / 'tests/graphics_indirect_probe.h', root / 'tests/graphics_msaa_probe.h', root / 'tests/graphics_rov_probe.h', root / 'tests/graphics_rov_shaders.h', root / 'tests/graphics_rov_shaders.LICENSE')},
                          'runnerSha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                          'executeIndirectPixelTest': args.execute_indirect,
                          'rovPixelTest': args.rov_pixels,
                          'msaaPixelTest': args.msaa_pixels,
                          'msaaPixelShader': ({'path':str(args.msaa_pixel_shader.resolve()), 'sha256':hashlib.sha256(args.msaa_pixel_shader.read_bytes()).hexdigest()} if args.msaa_pixel_shader else None),
                          'experimentalKosmicKrisp': env.get('MESA_KK_EXPERIMENTAL'),
                          'metalValidation': env.get('MTL_DEBUG_LAYER'),
                          'gptkMetal4': env.get('D3DM_MTL4'),
                          'indirectTestFeatureLevel': args.indirect_feature_level,
                          'vkd3dConfig': env.get('VKD3D_CONFIG'),
                          'metalPresentMode': env.get('MVK_PRESENT_MODE'),
                          'experimentalTexelAlignment': env.get('VKMT_ALLOW_NON_SINGLE_TEXEL_ALIGNMENT'),
                          'nativeStaging': not args.without_native_staging,
                          'experimentalNoTransformFeedback': args.allow_no_transform_feedback}
                records.append(record)
                print(label + ': ' + str(code) + '\n' + report, flush=True)
                # Only this newly created diagnostic prefix, never the player's prefix.
                subprocess.run([str(server), '-k'], env=env, timeout=10, check=False)
    finally:
        subprocess.run([str(server), '-k'], env=env, timeout=10, check=False)
        (output / 'summary.json').write_text(json.dumps({'prefix': str(prefix), 'results': records}, indent=2) + '\n')


if __name__ == '__main__':
    main()
