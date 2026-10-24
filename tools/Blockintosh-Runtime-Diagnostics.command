#!/bin/bash
# Run with the installed app's Python; no developer tools are required.
set -eu
backend="${1:-/Applications/Blockintosh.app}/Contents/Resources/backend"
python_home="$backend/python/Python.framework/Versions/Current"
if [ ! -x "$python_home/bin/python3" ]; then
    echo "Cannot find Blockintosh's bundled Python at: $python_home"
    exit 1
fi
unset PYTHONPATH
export PYTHONHOME="$python_home" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
exec "$python_home/bin/python3" -B - "$backend" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import tempfile
import zipfile

backend = Path(sys.argv[1])
wine = backend / 'runtime/wine/bin/wine'
if not wine.is_file():
    raise SystemExit('Bundled Wine is missing: ' + str(wine))
os.umask(0o077)
report_root = Path(os.environ.get('BOM_DIAGNOSTIC_OUTPUT_DIR', Path.home() / 'Desktop'))
output = Path(tempfile.mkdtemp(prefix='Blockintosh-runtime-report-', dir=report_root))
print('Quit Blockintosh before running this helper. Each test uses a separate temporary prefix.', flush=True)
print('Reports: ' + str(output), flush=True)

def run(command, env, log, timeout=90):
    with log.open('w') as stream:
        try:
            return subprocess.run(command, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                  timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            stream.write('\nDIAGNOSTIC: timed out\n')
            return 'timeout'
        except OSError as error:
            stream.write(str(error) + '\n')
            return 'could not start'

# Never copy login tokens or dump the inherited environment.
environment = {key: os.environ[key] for key in ('HOME', 'USER', 'LOGNAME', 'TMPDIR',
    'LANG', 'LANGUAGE', 'TZ') if key in os.environ}
environment.update({key: value for key, value in os.environ.items() if key.startswith('LC_')})
environment['PATH'] = '/usr/bin:/bin:/usr/sbin:/sbin'
summary = {'macOS': platform.mac_ver()[0], 'architecture': platform.machine(),
           'wine': str(wine), 'diagnosticVersion': 2, 'cases': []}
# wineboot compares getaddrinfo's canonical hostname with "localhost".
# Capture the native resolver separately; Wine's own results are in +winsock.
resolver = {}
try:
    hostname = socket.gethostname()
    resolver['hostname'] = hostname
    for name in (hostname, 'localhost'):
        try:
            resolver[name] = socket.getaddrinfo(name, None, socket.AF_UNSPEC,
                                               0, 0, socket.AI_CANONNAME)
        except OSError as error:
            resolver[name] = {'error': str(error)}
except OSError as error:
    resolver['error'] = str(error)
(output / 'hostname-resolution.json').write_text(json.dumps(resolver, indent=2) + '\n')
for name in ('release.json', 'bundle.json'):
    if (backend / name).is_file():
        summary[name] = json.loads((backend / name).read_text())
summary['runtimeHashes'] = {str(path.relative_to(backend)): hashlib.sha256(path.read_bytes()).hexdigest()
    for path in (wine, wine.parent.parent / 'lib/wine/x86_64-unix/ntdll.so') if path.is_file()}
run(['/usr/bin/arch', '-x86_64', '/usr/bin/uname', '-m'], environment, output / 'x86-execution.txt', 15)
run(['/usr/sbin/sysctl', '-n', 'machdep.cpu.brand_string'], environment, output / 'chip.txt', 15)
for case in ('inherited', 'english-us'):
    print('Testing fresh Wine prefix: ' + case, flush=True)
    with tempfile.TemporaryDirectory(prefix='blockintosh-wine-probe-') as prefix:
        env = dict(environment, WINEPREFIX=prefix, WINEMSYNC='1',
                   WINEDLLOVERRIDES='winemenubuilder.exe,mscoree,mshtml=d',
                   WINEDEBUG='-all,err+all,warn+all,+seh,+loaddll,+module,+process,+msvcrt,+winsock,+wineboot')
        if case == 'english-us':
            env = {key: value for key, value in env.items()
                   if not key.startswith('LC_') and key not in ('LANG', 'LANGUAGE')}
            env.update(LANG='en_US.UTF-8', LC_ALL='en_US.UTF-8')
        try:
            code = run([str(wine), 'wineboot', '-u'], env, output / (case + '.log'))
            summary['cases'].append({'case': case, 'status': code,
                'locale': {key: value for key, value in env.items()
                           if key.startswith('LC_') or key in ('LANG', 'LANGUAGE', 'TZ')}})
        finally:
            for flag in ('-k', '-w'):
                run([str(wine.parent / 'wineserver'), flag], env,
                    output / (case + '-server-' + flag[1:] + '.log'), 15)
(output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
archive = output.with_suffix('.zip')
with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
    for path in output.iterdir():
        bundle.write(path, arcname=output.name + '/' + path.name)
print('Finished. Send this ZIP to the developer: ' + str(archive), flush=True)
print('The report contains local paths, hostname, resolved addresses and locale settings; review it before sharing.', flush=True)
PY
