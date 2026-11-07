#!/usr/bin/env python3
"""Repeated 3-vs-2 drawable trials in disposable Wine prefixes, without game data.

Synthetic window messages measure queue-to-Present-return, bypassing real input.
Metal timestamps measure drawable-acquisition-to-presentation separately. Neither
is a hardware input-to-photon measurement. Trial-level results remain separate.
"""
import argparse
import hashlib
import itertools
import json
import os
import platform
from pathlib import Path
import re
import statistics
import subprocess
import tempfile

import launcher_graphics as graphics
import launcher_video as video

ROOT = Path(__file__).resolve().parents[1]


def distribution(values):
    values = sorted(values)
    if not values:
        return {'count': 0}
    return {'count': len(values), 'mean': statistics.mean(values),
            **{key: values[round((len(values)-1)*fraction)]
               for key, fraction in [('p50', .5), ('p95', .95), ('p99', .99)]},
            'max': max(values)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-root', type=Path, required=True,
                        help='Packaged runtime directory containing wine/ and downloads/')
    parser.add_argument('--backend', action='append', choices=['d3dmetal', 'd3dmetal-gptk3', 'dxmt'])
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--output', type=Path, default=ROOT/'artifacts/input-latency-automated')
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    runtime = args.runtime_root.resolve()
    wine = runtime/'wine/bin/wine'
    # This runner explicitly targets the layout of a packaged runtime.
    graphics.PACKAGED = True
    binary = output/'input-latency-probe.exe'
    subprocess.run(['x86_64-w64-mingw32-gcc', '-O2', '-Wall', '-Wextra', '-Werror',
                    str(ROOT/'tests/input_latency_probe.c'), '-o', str(binary),
                    '-ld3d11', '-ldxgi', '-luuid'], check=True)
    (output/'metadata.json').write_text(json.dumps({
        'macOS': platform.mac_ver()[0], 'architecture': platform.machine(),
        'runtimeRoot': str(runtime), 'repeats': args.repeats,
        'sourceSHA256': {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in [ROOT/'tests/input_latency_probe.c', ROOT/'native/metal_frame_pacing.m']},
        'helperSHA256': hashlib.sha256(video.HELPER.read_bytes()).hexdigest(),
        'limitations': ['D3D11 clear-only workload; not Minecraft or GPU-heavy gameplay.',
                        'Synthetic messages bypass hardware, AppKit and GameInput.',
                        'Presented timestamps are system reports, not optical measurements.',
                        'Presentation samples include warmup except an initial sample-count trim.',
                        'Uncontrolled desktop/thermal activity can affect results.']}, indent=2)+'\n')
    results = []
    for backend in args.backend or ['d3dmetal', 'd3dmetal-gptk3', 'dxmt']:
        with tempfile.TemporaryDirectory(prefix='prefix-', dir=output) as temporary:
            prefix = Path(temporary)
            env = dict(os.environ, WINEPREFIX=str(prefix), WINEDEBUG='-all')
            for key in ('DYLD_INSERT_LIBRARIES', 'BOM_METAL_FRAME_PACING_LIBRARY',
                        'BOM_VIDEO_SETTINGS', 'BOM_METAL_MAX_FPS', 'D3DM_MAX_FPS'):
                env.pop(key, None)
            plan = graphics.apply_environment(backend, env, root=runtime, metal4=backend=='d3dmetal')
            env['WINEDLLOVERRIDES'] = 'winemenubuilder.exe=d;mscoree,mshtml=d;'+';'.join(plan['overrides'])
            try:
                with (output/f'{backend}-setup.log').open('w') as log:
                    subprocess.run([wine, 'wineboot', '-u'], env=env, stdout=log,
                                   stderr=subprocess.STDOUT, check=True, timeout=90)
                    subprocess.run([wine.parent/'wineserver', '-w'], env=env, stdout=log,
                                   stderr=subprocess.STDOUT, check=True, timeout=30)
                for repeat in range(args.repeats):
                    # Counterbalance order to reduce warmup/thermal/order bias.
                    counts = [3, 2] if repeat % 2 == 0 else [2, 3]
                    syncs = [False, True] if repeat % 2 == 0 else [True, False]
                    for vsync, count in itertools.product(syncs, counts):
                        name = f'{backend}-r{repeat+1}-vsync{int(vsync)}-buffers{count}'
                        trial = dict(env, BOM_INPUT_LATENCY_TRACE='1', BOM_METAL_PRESENT_TRACE='1',
                                     BOM_METAL_DRAWABLE_COUNT=str(count))
                        trial[video.ENVIRONMENT] = json.dumps({'release': {'vsync': vsync, 'fps': 0}})
                        video.prepare(prefix, 'release', backend, trial)
                        report = output/(name+'.json')
                        with (output/(name+'.log')).open('w') as log:
                            subprocess.run([wine, binary, 'Z:'+str(report).replace('/', '\\')],
                                           env=video.wine_environment(trial), stdout=log,
                                           stderr=subprocess.STDOUT, check=True, timeout=75)
                        data = json.loads(report.read_text())
                        log = (output/(name+'.log')).read_text(errors='replace')
                        states = re.findall(r'BOM_INPUT_FRAMES [^\n]*vsync=(\d+) drawableCount=(\d+)', log)
                        if not states or any(state != (str(int(vsync)), str(count)) for state in states):
                            raise RuntimeError(f'{name}: requested presentation settings not observed')
                        presented = [float(v) for v in re.findall(r'BOM_INPUT_PRESENT acquireToPresentMs=([\d.]+)', log)]
                        # Omit early startup samples; preserve the full raw log.
                        presented = presented[min(60, len(presented)//4):]
                        result = {'trial': name, 'backend': backend, 'repeat': repeat+1,
                                  'vsync': vsync, 'drawables': count, 'fps': data['fps'],
                                  'frameIntervalMs': distribution(data['frameIntervalsMs']),
                                  'syntheticQueueMs': distribution([r['queueMs'] for r in data['syntheticQueueSamples']]),
                                  'syntheticQueueToPresentReturnMs': distribution([r['queueToPresentReturnMs'] for r in data['syntheticQueueSamples']]),
                                  'acquireToPresentationMs': distribution(presented)}
                        results.append(result)
                        (output/'summary.json').write_text(json.dumps(results, indent=2)+'\n')
                        print(json.dumps(result), flush=True)
            finally:
                subprocess.run([wine.parent/'wineserver', '-k'], env=env, capture_output=True, timeout=25)
                subprocess.run([wine.parent/'wineserver', '-w'], env=env, capture_output=True, timeout=25)
    print(f'Completed {len(results)} trials: {output}/summary.json', flush=True)


if __name__ == '__main__':
    main()
