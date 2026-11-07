"""Measure native Metal pacing in a disposable prefix with a real swapchain."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import launcher_graphics as graphics
from launcher_paths import ENGINE as ENGINE_ID, engine_root
import launcher_video as video

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--backend', choices=graphics.BACKENDS, default='d3dmetal')
parser.add_argument('--api', choices=('d3d11', 'd3d12'), default='d3d11')
parser.add_argument('--metal4', action='store_true', help='Exercise the GPTK 4 Metal 4 presentation path')
parser.add_argument('--host', type=Path, help='Exercise a native Game Mode host instead of the Wine loader')
parser.add_argument('--fullscreen', action='store_true', help='Use borderless fullscreen in the D3D12 diagnostic')
parser.add_argument('--wine', type=Path, help='Use an isolated runner when testing a rebuilt Mac driver')
parser.add_argument('--vsync', action='store_true')
parser.add_argument('--fps', type=int, action='append')
parser.add_argument('--minimum-ratio', type=float, default=0.95, help='Minimum measured/requested ratio; reduce only for tests near this Mac’s rendering throughput')
parser.add_argument('--output', type=Path, default=root / 'artifacts/frame-pacing-probe')
args = parser.parse_args()
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=True)
binary = output / 'frame-pacing-probe.exe'
source = root / 'tests' / ('d3d12_frame_pacing_probe.c' if args.api == 'd3d12' else 'frame_pacing_probe.c')
subprocess.run(['x86_64-w64-mingw32-gcc', source, '-o', binary,
                '-Wall', '-Wextra', '-ld3d11', '-ldxgi', '-luuid', '-lgdi32'], check=True)
wine = args.wine.resolve() if args.wine else engine_root(ENGINE_ID) / 'bin/wine'
reports = []
with tempfile.TemporaryDirectory(prefix='prefix-', dir=output) as temporary:
    prefix = Path(temporary)
    options = prefix / 'drive_c/users/crossover/AppData/Roaming/Minecraft Bedrock/Users/Shared/games/com.mojang/minecraftpe/options.txt'
    options.parent.mkdir(parents=True)
    options.write_text('gfx_vsync:1\ngfx_max_framerate:60\ngfx_max_framerate_advanced:0\n')
    env = dict(os.environ, WINEPREFIX=str(prefix), WINEDEBUG='-all')
    if args.fullscreen:
        if args.api != 'd3d12':
            parser.error('--fullscreen requires --api d3d12')
        env['BOM_PACING_PROBE_FULLSCREEN'] = '1'
    plan = graphics.apply_environment(args.backend, env, metal4=args.metal4)
    env['WINEDLLOVERRIDES'] = 'winemenubuilder.exe=d;mscoree,mshtml=d;' + ';'.join(plan['overrides'])
    # Match the launcher: initialize the prefix without the game-only helper.
    with (output / 'prefix-setup.log').open('w') as log:
        subprocess.run([wine, 'wineboot', '-u'], env=env, stdout=log, stderr=subprocess.STDOUT, timeout=90, check=True)
        subprocess.run([wine.parent / 'wineserver', '-w'], env=env, stdout=log, stderr=subprocess.STDOUT, timeout=30, check=True)
    try:
        for fps in args.fps or (30, 60, 120, 144, 0):
            env[video.ENVIRONMENT] = json.dumps({'release': {'vsync': args.vsync, 'fps': fps}})
            video.prepare(prefix, 'release', args.backend, env)
            report = output / (str(fps) + '.json')
            report.unlink(missing_ok=True)
            with (output / (str(fps) + '-wine.log')).open('w') as log:
                subprocess.run([args.host.resolve() if args.host else wine, binary, 'Z:' + str(report).replace('/', '\\')],
                               env=video.wine_environment(env), stdout=log, stderr=subprocess.STDOUT, timeout=75, check=True)
            result = {**json.loads(report.read_text()), 'requestedFPS': fps,
                      'nativeCap': env.get('BOM_METAL_MAX_FPS'), 'vsync': env.get('BOM_METAL_VSYNC'), 'backend': args.backend,
                      'api': args.api, 'metal4': args.metal4, 'fullscreen': args.fullscreen,
                      'host': str(args.host) if args.host else None}
            reports.append(result)
            print(json.dumps(result), flush=True)
            if not args.vsync and fps and not args.minimum_ratio * fps <= result['fps'] <= 1.02 * fps:
                raise RuntimeError('Renderer presentation rate did not follow the requested cap: ' + str(result))
            if not args.vsync and not fps and result['fps'] <= 60:
                raise RuntimeError('Unlimited presentation did not exceed 60 FPS.')
    finally:
        subprocess.run([wine.parent / 'wineserver', '-k'], env=env, capture_output=True, timeout=25)
        subprocess.run([wine.parent / 'wineserver', '-w'], env=env, capture_output=True, timeout=25)
        (output / 'summary.json').write_text(json.dumps(reports, indent=2) + '\n')
