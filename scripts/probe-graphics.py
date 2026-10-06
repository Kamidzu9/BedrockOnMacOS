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


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=graphics.BACKENDS, action='append')
    parser.add_argument('--api', choices=('d3d11', 'd3d12'), action='append')
    parser.add_argument('--without-native-staging', action='store_true', help='Reproduce the old WINEDLLPATH-only launch')
    parser.add_argument('--d3d11-only', action='store_true', help='Exclude VKD3D and disable D3D12 for a D3D11-only experiment')
    parser.add_argument('--wine-dxgi', action='store_true', help='Test native VKD3D with the engine DXGI instead of bundled DXVK DXGI')
    parser.add_argument('--moltenvk', choices=('1.4.2', '1.4.1', '1.2.1'), default='1.4.2')
    parser.add_argument('--vulkan-library', type=Path, help='Compare an independently installed macOS Vulkan library')
    parser.add_argument('--vkd3d-dir', type=Path, help='Use independently verified native d3d12.dll and d3d12core.dll')
    parser.add_argument('--wine', type=Path, help='Compare an independently installed x64 Wine executable')
    parser.add_argument('--builtin-dllpath', type=Path, help='Compare a dedicated Wine builtin graphics overlay')
    parser.add_argument('--dxmt-d3d12-metal', action='store_true', help='Diagnostic: combine DXMT DXGI/D3D11 with only the D3DMetal D3D12 DLL')
    parser.add_argument('--allow-no-transform-feedback', action='store_true', help='Opt into the local VKD3D experiment; does not implement missing stream-output support')
    parser.add_argument('--output', type=Path, default=root / 'artifacts/graphics-investigation')
    args = parser.parse_args()
    if args.dxmt_d3d12_metal and (args.backend != ['dxmt'] or args.d3d11_only or args.wine_dxgi or args.vkd3d_dir or args.builtin_dllpath):
        parser.error('--dxmt-d3d12-metal requires --backend dxmt and cannot be combined with other DLL overlays')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    engine = graphics.RUNTIME_ROOT / 'containers/wine_installations/10000073'
    wine, server = engine / 'bin/wine', engine / 'bin/wineserver'
    if args.wine:
        wine = args.wine.resolve()
        server = wine.parent / 'wineserver'
    compiler = shutil.which('x86_64-w64-mingw32-gcc')
    if not compiler or not wine.is_file() or not server.is_file():
        raise SystemExit('Install the diagnostic compiler and GameHub x64 runtime first.')
    binary = output / 'graphics_probe.exe'
    subprocess.run([compiler, str(root / 'tests/graphics_probe.c'), '-o', str(binary),
                    '-Wall', '-Wextra', '-Wno-cast-function-type', '-luuid'], check=True)
    prefix = Path(tempfile.mkdtemp(prefix='device-probe-prefix-', dir=output))
    records = []
    env = dict(os.environ)
    env['WINEPREFIX'] = str(prefix)
    env['WINEDEBUG'] = '+loaddll,+seh,+dxvk,+d3d11'
    env['DXVK_LOG_LEVEL'] = 'info'
    env['DXVK_LOG_PATH'] = str(output)
    env.pop('BOM_VKD3D_ALLOW_NO_TRANSFORM_FEEDBACK', None)
    try:
        for backend in args.backend or graphics.BACKENDS:
            plan = graphics.apply_environment(backend, env, d3d11_only=args.d3d11_only)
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
            builtin_overlay_files = []
            if args.dxmt_d3d12_metal:
                gptk = graphics.RUNTIME_ROOT / 'downloads/gptk-4.0-2'
                d3d12 = gptk / 'wine/x86_64-windows/d3d12.dll'
                unix_d3d12 = gptk / 'wine/x86_64-unix/d3d12.so'
                shared = gptk / 'external/libd3dshared.dylib'
                if not all(path.is_file() for path in (d3d12, unix_d3d12, shared)):
                    raise SystemExit('Missing installed D3DMetal D3D12 components.')
                overlay = Path(tempfile.mkdtemp(prefix='dxmt-d3d12-overlay-', dir=output))
                windows = overlay / 'x86_64-windows'
                windows.mkdir()
                (windows / 'd3d12.dll').symlink_to(d3d12)
                unix = overlay / 'x86_64-unix'
                unix.mkdir()
                (unix / 'd3d12.so').symlink_to(unix_d3d12)
                env['WINEDLLPATH'] = str(overlay) + ':' + env['WINEDLLPATH']
                env['WINE_GPTK_LIBD3DSHARED_PATH'] = str(shared)
                builtin_overlay_files = [d3d12, unix_d3d12, shared]
            if args.builtin_dllpath:
                env['WINEDLLPATH'] = str(args.builtin_dllpath.resolve())
                plan['native'] = {}
                plan['overrides'] = ['dxgi=b', 'd3d12,d3d12core,libvkd3d-1,libvkd3d-utils-1,libvkd3d-shader-1=b']
            if backend != 'd3dmetal':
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
            env['VKD3D_DEBUG'] = 'info'
            env['WINEDLLOVERRIDES'] = ';'.join(['winemenubuilder.exe=d', *plan['overrides']])
            component_files = [wine, *map(Path, plan['native'].values()), *builtin_overlay_files]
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
                            'Z:' + str(log).replace('/', '\\')], env=env,
                            stdout=diagnostics, stderr=subprocess.STDOUT, timeout=60)
                        code = result.returncode
                    except subprocess.TimeoutExpired:
                        code = 'timeout'
                report = log.read_text(errors='replace') if log.exists() else 'Probe did not start.'
                record = {'backend': backend, 'api': api, 'exitCode': code,
                          'overrides': env['WINEDLLOVERRIDES'], 'report': report,
                          'wineDllPath': env['WINEDLLPATH'], 'components': provenance,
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
