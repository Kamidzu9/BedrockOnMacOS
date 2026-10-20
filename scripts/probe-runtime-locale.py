#!/usr/bin/env python3
"""Read Win32 locale/zone APIs in disposable mcSoda prefixes, without game data."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from launcher_paths import ENGINE as ENGINE_ID, ROOT, engine_root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/runtime-locale-probe')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    compiler = shutil.which('x86_64-w64-mingw32-gcc')
    wine = engine_root(ENGINE_ID) / 'bin/wine'
    if not compiler or not wine.is_file():
        parser.error('Install the MinGW compiler and pinned mcSoda runtime first.')
    binary = output / 'runtime_locale_probe.exe'
    subprocess.run([compiler, str(ROOT / 'tests/runtime_locale_probe.c'), '-o', str(binary),
                    '-Wall', '-Wextra', '-luser32'], check=True)
    # These cases override only the disposable child, never macOS or a player prefix.
    cases = (
        ('inherited', {}),
        ('english-us', {'LC_ALL': 'en_US.UTF-8', 'LANG': 'en_US.UTF-8'}),
        ('german', {'LC_ALL': 'de_DE.UTF-8', 'LANG': 'de_DE.UTF-8', 'TZ': 'Europe/Berlin'}),
        ('mixed', {'LANG': 'de_DE.UTF-8', 'LC_CTYPE': 'de_DE.UTF-8',
                   'LC_MESSAGES': 'en_US.UTF-8', 'LC_NUMERIC': 'de_DE.UTF-8',
                   'LC_TIME': 'de_DE.UTF-8', 'TZ': 'Europe/Berlin'}),
    )
    records = []
    for name, overrides in cases:
        with tempfile.TemporaryDirectory(prefix='blockintosh-locale-') as temporary:
            env = dict(os.environ)
            if name != 'inherited':
                for key in list(env):
                    if key.startswith('LC_') or key in ('LANG', 'LANGUAGE'):
                        env.pop(key)
            env.update(overrides)
            env.update(WINEPREFIX=temporary, WINEDEBUG='-all',
                       WINEDLLOVERRIDES='winemenubuilder.exe,mscoree,mshtml=d')
            # Use only this engine; renderer overrides are irrelevant to NLS.
            for key in ('WINEDLLPATH', 'WINEDLLPATH_PREPEND', 'DYLD_INSERT_LIBRARIES'):
                env.pop(key, None)
            report = output / (name + '.txt')
            report.unlink(missing_ok=True)
            try:
                with (output / (name + '-wine.log')).open('w') as log:
                    result = subprocess.run([str(wine), str(binary),
                        'Z:' + str(report).replace('/', '\\')], env=env,
                        stdout=log, stderr=subprocess.STDOUT, timeout=60)
                code = result.returncode
            except subprocess.TimeoutExpired:
                code = 'timeout'
            finally:
                for flag in ('-k', '-w'):
                    subprocess.run([str(wine.parent / 'wineserver'), flag], env=env,
                                   capture_output=True, timeout=15)
            record = {'case': name, 'environment': {key: env[key] for key in env
                      if key.startswith('LC_') or key in ('LANG', 'LANGUAGE', 'TZ')},
                      'exitCode': code, 'report': report.read_text() if report.exists() else None}
            records.append(record)
            print(json.dumps(record), flush=True)
    (output / 'summary.json').write_text(json.dumps(records, indent=2) + '\n')
    return int(any(record['exitCode'] != 0 or record['report'] is None for record in records))


if __name__ == '__main__':
    raise SystemExit(main())
