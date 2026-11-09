#!/usr/bin/env python3
"""Test x64 hooks against ARM64EC entries without Minecraft or player data.

Run the prebuilt Windows probe and fixture in a new, disposable prefix.
This tests generic x64 hooking (MinHook), not Arke's own hook implementation.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wine', type=Path, required=True)
    parser.add_argument('--binaries', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--reproduce-native-crash', action='store_true',
                        help='Also attempt an x64 hook on the ordinary native fixture entry; may crash the test process')
    args = parser.parse_args()
    wine, binaries, output = (p.resolve() for p in (args.wine, args.binaries, args.output))
    exe, dll = binaries / 'arm64ec_hook_probe.exe', binaries / 'arm64ec_hook_target.dll'
    if not all(p.is_file() for p in (wine, exe, dll)):
        parser.error('Wine, the AMD64 probe and the ARM64X fixture must all exist.')
    output.mkdir(parents=True, exist_ok=True)
    # Never accept an existing player prefix, and never clone player data.
    prefix = Path(tempfile.mkdtemp(prefix='hook-probe-prefix-', dir=output))
    env = dict(os.environ, WINEPREFIX=str(prefix), WINEDEBUG='-all', WINEMSYNC='0', FEX_TSOENABLED='1')
    result = {'status': 'incomplete', 'prefix': str(prefix), 'tests': [],
              'scope': 'Generic x64 hook/ARM64EC ABI fixture; no Arke or Minecraft is launched.'}
    modes = ['plain', 'patchable', 'bridge'] + (['plain-force'] if args.reproduce_native_crash else [])
    try:
        for mode in modes:
            log = output / (mode + '.log')
            with log.open('w') as stream:
                try:
                    run = subprocess.run([str(wine), str(exe), 'Z:' + str(dll).replace('/', '\\'), mode], env=env,
                                         cwd=binaries, stdout=stream, stderr=subprocess.STDOUT, timeout=60)
                    code = run.returncode
                except subprocess.TimeoutExpired:
                    code = 'timeout'
            text = log.read_text(errors='replace')
            blocked = 'wineserver: bind: Operation not permitted' in text
            expected = ('NATIVE_ENTRY_NOT_X64_HOOKABLE' in text if mode == 'plain' else
                        all(s in text for s in ('CREATE_HOOK status=MH_OK', 'ENABLE_HOOK status=MH_OK',
                                                'AFTER result=1021', 'RESTORED result=21',
                                                'NATIVE_CALLER result=1021', 'NATIVE_RESTORED result=21')))
            result['tests'].append({'mode': mode, 'exitCode': code, 'passed': code == 0 and expected,
                                    'log': str(log)})
            print(mode + ': ' + ('blocked by sandbox' if blocked else 'passed' if code == 0 and expected else 'failed'), flush=True)
            if blocked:
                result.update(status='blocked', reason='The sandbox denied the Wine server socket. Run this probe from a normal Terminal session.')
                break
        else:
            checked = result['tests'][:3]
            result['status'] = 'passed' if len(checked) == 3 and all(t['passed'] for t in checked) else 'failed'
    finally:
        server = wine.parent / 'wineserver'
        if server.is_file():
            try:
                subprocess.run([str(server), '-k'], env=env, capture_output=True, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                pass
        (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return 0 if result['status'] == 'passed' else 2


if __name__ == '__main__':
    raise SystemExit(main())
