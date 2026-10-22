#!/usr/bin/env python3
"""Verify a real main-thread wait under Wine TID wraparound; no game or accounts."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def check(wine, output, expect_missing, lifecycle=False):
    output.mkdir(parents=True, exist_ok=False)
    probe = output / 'probe.exe'
    subprocess.run(['x86_64-w64-mingw32-gcc', str(ROOT / 'tests/freeze_sync_probe.c'), '-o', str(probe)], check=True)
    server = wine.parent / 'wineserver'
    if not server.exists():
        server = wine.parent.parent / 'server/wineserver'
    with tempfile.TemporaryDirectory(prefix='blockintosh-thread-churn-', dir='/private/tmp') as prefix:
        env = dict(os.environ, WINEPREFIX=prefix, WINEMSYNC='0', WINEDEBUG='-all',
                   WINEDLLOVERRIDES='winemenubuilder.exe,mscoree,mshtml=d',
                   BOM_SYNC_TRACE='1', BOM_DIAGNOSTICS_DIR=str(output))
        env.pop('WINELOADERNOEXEC', None)
        log_path = output / 'probe.log'
        sampled = None
        observed = None
        began = None
        try:
            with log_path.open('w') as log:
                child = subprocess.Popen([str(wine), str(probe), '--lifecycle' if lifecycle else '--churn'], env=env, stdout=log, stderr=subprocess.STDOUT)
                deadline = time.monotonic() + 180
                while child.poll() is None and time.monotonic() < deadline:
                    text = log_path.read_text(errors='replace')
                    match = re.search(r'SYNC_PROBE_THREAD wine_id=(\d+) churn=\d+', text)
                    if match and 'SYNC_PROBE event=' not in text:
                        if began is None:
                            began = time.monotonic()
                        try:
                            data = json.loads((output / f'{child.pid}.sync.json').read_text())
                            main_id = int(match[1])
                            target = [wait for wait in data.get('waits', []) if wait['thread_id'] == main_id and
                                      wait['api'] == 'NtWaitForSingleObject' and wait['elapsed_ms'] >= 4000]
                            if target:
                                observed = target[0]
                                sampled = data
                            elif sampled is None and time.monotonic()-began >= 4:
                                sampled = data
                        except (OSError, ValueError):
                            pass
                    time.sleep(0.05)
                if child.poll() is None:
                    raise TimeoutError('Isolated thread churn probe exceeded 180 seconds')
                assert child.returncode == 0, f'Wine exited {child.returncode}: ' + log_path.read_text(errors='replace')[-4000:]
            assert sampled, 'No synchronization snapshot during the known main-thread wait'
            assert bool(observed) != expect_missing, 'Main-thread visibility differed from the expected regression result'
            if observed:
                assert observed['syscall_name'] == 'NtWaitForSingleObject'
                assert observed['rip'] != '0x0' and observed['rsp'] != '0x0'
                assert observed['handles'][0]['object_type'] == 'Event'
                registry = next(row for row in sampled['threads'] if row['thread_id'] == observed['thread_id'])
                assert registry['native_thread_id'] == observed['native_thread_id']
                assert registry['thread_name'] == 'MINECRAFT MAIN THREAD'
            lifecycle_report = None
            if lifecycle:
                final = json.loads((output / f'{child.pid}.sync.json').read_text())
                original = int(re.search(r'SYNC_PROBE_BEGIN event=(\w+)', log_path.read_text())[1],16)
                alias_match = re.search(r'SYNC_LIFECYCLE alias=(\w+) signal_thread=(\d+)',log_path.read_text())
                alias,signaler = int(alias_match[1],16),int(alias_match[2])
                row = next(h for h in final['object_histories'] if int(h['handle'],16)==original and h['wait_id']==observed['id'])
                events = row['pre_wait_anchors_and_recent_events']+row['events']
                assert any(e['op']==1 for e in events) and any(e['op']==3 for e in events)
                assert any(e['op']==10 and int(e['handle'],16)==alias for e in events)
                assert any(e['op']==2 and int(e['handle'],16)==alias and e['thread_id']==signaler for e in events)
                assert any(e['op']==6 and int(e['handle'],16)==original for e in events)
                assert any(e['op']==7 for e in events)
                assert final['event_overwrites']>32768
                lifecycle_report = {'object_id':row['object_id'],'generation_at_wait':row['generation_at_wait'],
                    'signal_thread':signaler,'alias':hex(alias),'global_event_overwrites':final['event_overwrites'],
                    'dedicated_events':len(events),'history_dropped':final['object_history_dropped'],'coverage':'create/reset/wait/duplicate/cross-thread alias signal/end/close retained'}
                (output / 'final-snapshot.json').write_text(json.dumps(final,indent=2)+'\n')
            report = {'host_pid': child.pid, 'worker_threads': 0 if lifecycle else 128, 'event_lifecycle':lifecycle_report, 'main_wait_observed': bool(observed),
                      'expected_legacy_blind_spot': expect_missing, 'exit_code': child.returncode,
                      'main_wait': observed, 'drop_counters': {key: sampled.get(key) for key in
                          ('dropped', 'begin_contended', 'registration_unavailable', 'nested_waits', 'event_overwrites')}}
            (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
            (output / 'wait-snapshot.json').write_text(json.dumps(sampled, indent=2) + '\n')
            print(json.dumps(report, indent=2))
        finally:
            for flag in ('-k', '-w'):
                subprocess.run([str(server), flag], env=env, capture_output=True, timeout=30)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wine', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--lifecycle', action='store_true')
    parser.add_argument('--expect-missing', action='store_true')
    args = parser.parse_args()
    check(args.wine.resolve(), args.output.resolve(), args.expect_missing, args.lifecycle)
