#!/usr/bin/env python3
"""Real Wine wait, host PID sampling and export; uses no game, account or saves."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import zipfile

import launcher_hang as hang

ROOT = Path(__file__).resolve().parents[1]


def check(app, output):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    backend = app.resolve() / 'Contents/Resources/backend'
    host = backend / 'artifacts/MinecraftGameHost.app/Contents/MacOS/MinecraftGameHost'
    server = backend / 'runtime/wine/bin/wineserver'
    probe = ROOT / 'artifacts/freeze_sync_probe.exe'
    subprocess.run(['x86_64-w64-mingw32-gcc', str(ROOT / 'tests/freeze_sync_probe.c'), '-o', str(probe)], check=True)
    with tempfile.TemporaryDirectory(prefix='blockintosh-sync-test-', dir='/private/tmp') as prefix:
        log = output / 'logs/launches/launch-real-wait-probe.log'
        log.parent.mkdir(parents=True)
        log.touch(mode=0o600)
        env = dict(os.environ, WINEPREFIX=prefix, WINEMSYNC='0', WINEDEBUG='-all,err+all,warn+seh,+bomruntime',
                   WINEDLLOVERRIDES='winemenubuilder.exe=d;mscoree,mshtml=d',
                   BOM_HANG_TRACE='1', BOM_LAUNCH_LOG=str(log), BOM_LAUNCH_ATTEMPT='real-event-probe')
        hang.ROOT = backend
        env = hang.attempt_environment(hang.prepare(env))
        child = None
        try:
            with log.open('ab', buffering=0) as stream:
                child = subprocess.Popen([str(host), str(probe)], env=env, stdout=stream, stderr=subprocess.STDOUT)
                monitor = hang.Monitor(child, env)
                deadline = time.monotonic() + 150
                snapshot = None
                handle = None
                while time.monotonic() < deadline and child.poll() is None:
                    text = log.read_text(errors='replace')
                    match = re.search(r'SYNC_PROBE_BEGIN event=([0-9a-fA-Fx]+)', text)
                    if match:
                        handle = int(match[1], 16)
                    sync, gpu, gdk = monitor.snapshots()
                    waits = [w for w in sync.get('waits', []) if w.get('elapsed_ms', 0) >= 5000 and
                             any(int(h['handle'], 16) == handle and h['object_type'] == 'Event' for h in w.get('handles', []))]
                    if waits:
                        snapshot = sync
                        assert abs(time.monotonic() - sync['monotonic']) < 3, 'Wine clock mapping does not match host uptime'
                        assert sync.get('modules'), 'Windows module map is missing'
                        assert any(w.get('stack_callers') for w in waits), 'Mapped caller addresses are missing'
                        monitor.capture(sync, gpu, gdk, time.monotonic())
                        break
                    time.sleep(0.1)
                assert snapshot, 'The real event wait was not observed before its completion'
                assert child.wait(timeout=30) == 0, log.read_text(errors='replace')[-4000:]
                assert 'SYNC_PROBE PASS' in log.read_text(errors='replace')
                final, _, _ = monitor.snapshots()
                completed = [e for e in final.get('events', []) if e.get('op') == 7 and
                             int(e['handle'], 16) == handle and e['ntstatus'] == 0 and e['duration_ms'] >= 6000]
                signals = [e for e in final.get('events', []) if e.get('op') == 2 and int(e['handle'], 16) == handle]
                assert completed and signals, 'Missing correlated signal and wait completion'
                sample = next(output.rglob('process-sample.txt')).read_text(errors='replace')
                assert 'Sampling unavailable' not in sample and str(child.pid) in sample, 'Real process sample did not identify the host'
                archive = hang.export(output / 'diagnostics.zip', output)
                with zipfile.ZipFile(archive) as payload:
                    assert payload.testzip() is None
                    for name in payload.namelist():
                        text = payload.read(name).decode()
                        assert str(Path.home()) not in text
                        if name.endswith('.json'):
                            json.loads(text)
                report = {'host_pid': child.pid, 'wait_handle': hex(handle), 'wait_ms': completed[0]['duration_ms'],
                          'signal_thread': signals[0]['thread_id'], 'sample_seconds': 5, 'exit_code': child.returncode,
                          'module_mapping': True, 'clock_mapping': True, 'sample_verified': True, 'export_verified': True}
                (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
                print(json.dumps(report, indent=2))
        finally:
            for flag in ('-k', '-w'):
                subprocess.run([str(server), flag], env=env, capture_output=True, timeout=30)
            if child is not None:
                child.wait(timeout=30)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    check(args.app, args.output)
