#!/usr/bin/env python3
"""Test real native GDK status versus completion delivery, without game/account data."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def check(wine, build, output, disabled=False):
    output.mkdir(parents=True, exist_ok=False)
    shutil.copy2(ROOT / 'artifacts/gdk-runtime/xgameruntime.dll.threading', build / 'xgameruntime.dll.threading')
    with tempfile.TemporaryDirectory(prefix='blockintosh-callback-probe-', dir='/private/tmp') as prefix:
        env = dict(os.environ, WINEPREFIX=prefix, WINEMSYNC='0', WINEDEBUG='-all,err+all,warn+seh,+bomruntime',
                   WINEDLLOVERRIDES='winemenubuilder.exe,mscoree,mshtml=d;xgameruntime=n,b',
                   BOM_GDK_ASYNC_TRACE='1', BOM_DIAGNOSTICS_DIR=str(output), BOM_GAME_HOST_PID='callback-probe',
                   BOM_CALLBACK_PROBE_RELEASE='Z:' + str(output / 'release-callback'))
        snapshot = output / 'callback-probe.gdk.json'
        if disabled:
            env.pop('BOM_GDK_ASYNC_TRACE', None)
        executable = 'gdk_threading_probe.exe' if disabled else 'gdk_async_trace_probe.exe'
        pending = None
        try:
            with (output / 'probe.log').open('w') as log:
                child = subprocess.Popen([str(wine), str(build / executable)], cwd=build,
                                         env=env, stdout=log, stderr=subprocess.STDOUT)
                deadline = time.monotonic() + 180
                while child.poll() is None and time.monotonic() < deadline:
                    try:
                        data = json.loads(snapshot.read_text())
                        candidates = [op for op in data['operations'] if op.get('callback_instrumented') and
                                      op.get('callback_expected') == 1 and op['phase'] in (2, 3) and not op.get('callback_entered')]
                        if candidates:
                            pending = candidates[0]
                            (output / 'release-callback').touch()
                    except (OSError, ValueError):
                        pass
                    time.sleep(0.1)
                if child.poll() is None:
                    raise TimeoutError('Isolated callback probe exceeded 180 seconds')
                assert child.returncode == 0, (output / 'probe.log').read_text()[-4000:]
            if disabled:
                assert not snapshot.exists(), 'Disabled instrumentation emitted a snapshot'
                (output / 'verification.json').write_text(json.dumps({'exit_code': 0, 'native_vtable_preserved': True, 'sidecar_emitted': False}) + '\n')
                print('Diagnostics disabled: native vtable, callback/result and no-sidecar checks passed.')
                return
            final = json.loads(snapshot.read_text())
            assert pending, 'No completed-operation / undelivered-callback snapshot was observed'
            delivered = next(op for op in final['operations'] if op['request_id'] == pending['request_id'])
            assert delivered['callback_entered'] and delivered['callback_returned']
            assert pending['queue'] != '0x0' and pending['queue'] == delivered['queue']
            report = {'pending': pending, 'delivered': delivered, 'exit_code': child.returncode,
                      'callback_identity_restored': True, 'immediate_callback_can_delete_block': True,
                      'input_configuration': final.get('input_configuration')}
            (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
            print(json.dumps(report, indent=2))
        finally:
            # Only the disposable probe prefix; never a player's Wine server.
            for flag in ('-k', '-w'):
                subprocess.run([str(wine.parent / 'wineserver'), flag], env=env, capture_output=True, timeout=30)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wine', type=Path, required=True)
    parser.add_argument('--build', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--disabled', action='store_true')
    args = parser.parse_args()
    check(args.wine.resolve(), args.build.resolve(), args.output.resolve(), args.disabled)
