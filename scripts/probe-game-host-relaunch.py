#!/usr/bin/env python3
"""Verify native app identity and pacing across direct, child and warm FEX launches."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import launcher_game_host as host
import launcher_graphics as graphics
import launcher_metalsharp as metalsharp
import launcher_video as video

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wine', type=Path, default=metalsharp.installed_root() / 'bin/wine')
    parser.add_argument('--host', type=Path)
    parser.add_argument('--prefix', type=Path, required=True, help='Disposable prepared prefix')
    parser.add_argument('--backend', choices=('fex-vkd3d', 'fex-mullion'), action='append')
    parser.add_argument('--count', type=int, default=3)
    parser.add_argument('--mode', choices=('direct', 'child', 'both'), default='both')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/fex-host-relaunch')
    args = parser.parse_args()
    wine, prefix, output = args.wine.resolve(), args.prefix.resolve(), args.output.resolve()
    if not (prefix / 'system.reg').is_file():
        parser.error('--prefix must be an already prepared disposable prefix')
    metalsharp.installed_root = lambda: wine.parent.parent
    executable = args.host.resolve() if args.host else host.executable(wine)
    output.mkdir(parents=True, exist_ok=True)
    child, swapchain = output / 'child.exe', output / 'swapchain.exe'
    subprocess.run(['x86_64-w64-mingw32-gcc', ROOT / 'tests/game_host_child_probe.c', '-Wall', '-Wextra', '-Werror', '-o', child], check=True)
    subprocess.run(['x86_64-w64-mingw32-gcc', ROOT / 'tests/d3d12_frame_pacing_probe.c', '-ldxgi', '-luuid', '-o', swapchain], check=True)
    expected_bundle = 'dev.bedrockonmacos.minecraft.fex'
    results = []
    env = dict(os.environ, WINEPREFIX=str(prefix), WINEMSYNC='1', FEX_TSOENABLED='1',
               PYTHONDONTWRITEBYTECODE='1', BOM_PACING_PROBE_WARMUP_SECONDS='3')
    try:
        for backend in args.backend or ('fex-vkd3d', 'fex-mullion'):
            plan = graphics.apply_environment(backend, env)
            env['WINEDLLOVERRIDES'] = 'winemenubuilder.exe=d;mscoree,mshtml=d;' + ';'.join(plan['overrides'])
            graphics.prepare_session(wine, prefix, env, backend)
            for mode in (('direct', 'child') if args.mode == 'both' else (args.mode,)):
                for attempt in range(1, args.count + 1):
                    name = f'{backend}-{mode}-{attempt}'
                    report, log = output / (name + '.json'), output / (name + '.log')
                    report.unlink(missing_ok=True)
                    video.prepare(prefix, 'release', backend, env)
                    env.update(BOM_METAL_MAX_FPS='30', BOM_METAL_VSYNC='0', BOM_CPU_RUNTIME=metalsharp.ENGINE,
                               BOM_GAME_HOST_EXEC=str(executable))
                    report_arg = 'Z:' + str(report).replace('/', '\\')
                    command = ([executable, child, 'Z:' + str(swapchain).replace('/', '\\'), report_arg]
                               if mode == 'child' else [executable, swapchain, report_arg])
                    with log.open('w') as stream:
                        result = subprocess.run(command, env=video.wine_environment(env), stdout=stream,
                                                stderr=subprocess.STDOUT, timeout=90)
                    text = log.read_text(errors='replace')
                    identity = [line for line in text.splitlines() if line.startswith('BOM_GAME_WINDOW_IDENTITY ')]
                    record = {'backend': backend, 'mode': mode, 'attempt': attempt, 'returncode': result.returncode,
                              'identity': identity, 'rendering': json.loads(report.read_text()) if report.is_file() else None}
                    record['passed'] = (result.returncode == 0 and bool(identity) and
                                        all('bundle=' + expected_bundle + ' ' in line for line in identity) and
                                        record['rendering'] is not None and 28.5 <= record['rendering']['fps'] <= 30.6)
                    results.append(record)
                    print(json.dumps(record), flush=True)
                    (output / 'summary.json').write_text(json.dumps(results, indent=2) + '\n')
    finally:
        for flag in ('-k', '-w'):
            subprocess.run([wine.parent / 'wineserver', flag], env=env, capture_output=True, timeout=25)
    return 0 if all(record['passed'] for record in results) else 1


if __name__ == '__main__':
    sys.exit(main())
