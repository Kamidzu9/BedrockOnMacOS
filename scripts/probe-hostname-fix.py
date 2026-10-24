#!/usr/bin/env python3
"""Reproduce numeric-hostname wineboot failure and verify the candidate fix."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-app', type=Path, default=Path('/Applications/Blockintosh.app'))
    parser.add_argument('--test-app', type=Path, default=ROOT / 'artifacts/Blockintosh Hostname Test.app')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/hostname-fix-probe')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    shim = args.output.resolve() / 'numeric-hostname.dylib'
    subprocess.run(['clang', '-arch', 'x86_64', '-dynamiclib',
                    str(ROOT / 'tests/runtime_numeric_hostname.c'), '-o', str(shim)], check=True)
    results = []
    for case, app, numeric in (('base-numeric', args.base_app, True),
                               ('fixed-numeric', args.test_app, True),
                               ('fixed-normal', args.test_app, False)):
        wine = app.resolve() / 'Contents/Resources/backend/runtime/wine/bin/wine'
        with tempfile.TemporaryDirectory(prefix='blockintosh-hostname-test-') as prefix:
            env = {key: os.environ[key] for key in ('HOME', 'TMPDIR', 'USER', 'LOGNAME') if key in os.environ}
            env.update(PATH='/usr/bin:/bin:/usr/sbin:/sbin', WINEPREFIX=prefix, WINEMSYNC='1',
                       WINEDLLOVERRIDES='winemenubuilder.exe,mscoree,mshtml=d',
                       WINEDEBUG='-all,err+all,warn+seh,+winsock,+wineboot')
            if numeric:
                env['DYLD_INSERT_LIBRARIES'] = str(shim)
            print(case, flush=True)
            log = args.output / (case + '.log')
            try:
                with log.open('w') as stream:
                    try:
                        code = subprocess.run([str(wine), 'wineboot', '-u'], env=env,
                                              stdout=stream, stderr=subprocess.STDOUT, timeout=90).returncode
                    except subprocess.TimeoutExpired:
                        code = 'timeout'
            finally:
                for flag in ('-k', '-w'):
                    subprocess.run([str(wine.parent / 'wineserver'), flag], env=env,
                                   capture_output=True, timeout=15)
            text = log.read_text(errors='replace')
            results.append({'case': case, 'status': code,
                            'numericHostnameObserved': 'gethostname <- "192.168.1.13"' in text,
                            'invalidParameter': '_invalid_parameter' in text})
    (args.output / 'summary.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results, indent=2))
    return 0 if (results[0]['status'] == 53 and results[0]['invalidParameter'] and
                 results[0]['numericHostnameObserved'] and results[1]['status'] == 0 and
                 results[1]['numericHostnameObserved'] and not results[1]['invalidParameter'] and
                 results[2]['status'] == 0) else 1


if __name__ == '__main__':
    raise SystemExit(main())
