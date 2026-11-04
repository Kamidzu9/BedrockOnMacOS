#!/usr/bin/env python3
"""Exercise the actual FEX renderer, NGX GPU output and Mullion DXR in a disposable prefix."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import launcher_fex_metalfx as metalfx
import launcher_game_host as game_host
import launcher_graphics as graphics
import launcher_metalsharp as metalsharp

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', type=Path, required=True, help='Already prepared disposable FEX prefix; never use a player prefix')
    parser.add_argument('--wine', type=Path, default=metalsharp.installed_root() / 'bin/wine')
    parser.add_argument('--host', type=Path, required=True, help='Matching MinecraftFEXGameHost.app bundle')
    parser.add_argument('--backend', choices=('fex-mullion', 'fex-vkd3d'), action='append')
    parser.add_argument('--temporal', action='store_true', help='Submit synthetic inputs through NGX and verify GPU pixel readback')
    parser.add_argument('--indirect', action='store_true', help='Check direct/indirect root-CBV draw pixels as used by Bedrock')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    wine, prefix, output = (value.resolve() for value in (args.wine, args.prefix, args.output))
    if not (prefix / 'system.reg').is_file():
        parser.error('--prefix must be an already prepared disposable prefix')
    metalsharp.installed_root = lambda: wine.parent.parent
    executable = game_host.executable(wine, args.host.resolve())
    output.mkdir(parents=True, exist_ok=True)
    binary = output / 'graphics_probe.exe'
    subprocess.run(['x86_64-w64-mingw32-gcc', str(ROOT / 'tests/graphics_probe.c'), '-o', str(binary),
                    '-Wall', '-Wextra', '-Wno-cast-function-type', '-luuid'], check=True)
    results = []
    for backend in args.backend or ('fex-mullion', 'fex-vkd3d'):
        env = dict(os.environ, WINEPREFIX=str(prefix), WINEMSYNC='1', FEX_TSOENABLED='1')
        plan = graphics.apply_environment(backend, env)
        env['WINEDLLOVERRIDES'] = 'winemenubuilder.exe=d;mscoree,mshtml=d;' + ';'.join(plan['overrides'])
        env.update(BOM_FEX_RTX='1', BOM_FEX_DLSS='1', BOM_FEX_METALFX_SCALE='off',
                   BOM_PROBE_METALFX='1', BOM_PROBE_METALSHARP='1', BOM_PROBE_NVIDIA_IDENTITY='1')
        env.pop('BOM_PROBE_NGX_FEATURE', None)
        env.pop('BOM_PROBE_DXR_BUILD', None)
        if args.temporal:
            env['BOM_PROBE_NGX_FEATURE'] = '1'
        if backend == 'fex-mullion':
            env['BOM_PROBE_DXR_BUILD'] = '1'
        stage = Path(tempfile.mkdtemp(prefix=backend + '-', dir=output))
        graphics.stage_native(plan, stage)
        metalfx.prepare(backend, stage, env)
        graphics.prepare_session(wine, prefix, env, backend)
        shutil.copy2(binary, stage / binary.name)
        report, log = output / (backend + '.txt'), output / (backend + '-wine.log')
        report.unlink(missing_ok=True)
        command = [str(executable), str(stage / binary.name), 'd3d12', 'Z:' + str(report).replace('/', '\\')]
        if args.indirect:
            command.append('indirect')
        try:
            with log.open('w') as stream:
                try:
                    code = subprocess.run(command, cwd=stage, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=90).returncode
                except subprocess.TimeoutExpired:
                    code = 'timeout'
            text = report.read_text(errors='replace') if report.exists() else ''
            required = ['METALFX_BRIDGE loaded', 'NGX_ALIAS status=loaded', 'NVIDIA_IDENTITY passed',
                        'NGX_INIT result=0x00000001', 'BEDROCK_D3D12_12_1 supported']
            if backend == 'fex-mullion':
                required.append('DXR_BUILD passed')
            if args.temporal:
                required.extend(('NGX_FEATURE readback_grid=9/9', 'NGX_FEATURE readback='))
            passed = code == 0 and all(item in text for item in required)
            if args.temporal:
                passed = passed and any(line.startswith('NGX_FEATURE readback=') and line.endswith(' passed') for line in text.splitlines())
            results.append({'backend': backend, 'exitCode': code, 'passed': passed, 'report': text,
                            'temporalGPUReadback': args.temporal, 'indirectPixels': args.indirect,
                            'probeSHA256': hashlib.sha256(binary.read_bytes()).hexdigest(),
                            'runtime': json.loads((wine.parent.parent / '.blockintosh-runtime.json').read_text())['integration']})
            print(json.dumps(results[-1]), flush=True)
        finally:
            for flag in ('-k', '-w'):
                subprocess.run([str(wine.parent / 'wineserver'), flag], env=env, capture_output=True, timeout=25)
            (output / 'summary.json').write_text(json.dumps(results, indent=2) + '\n')
    return 0 if results and all(result['passed'] for result in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
