#!/usr/bin/env python3
"""Verify a copied beta without developer PATH entries or existing player data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import importlib.util
import plistlib
import re

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('packaging', ROOT / 'scripts/package-native-backend.py')
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


def run(command, env=None, timeout=180):
    result = subprocess.run(list(map(str, command)), env=env, timeout=timeout,
                            capture_output=True, text=True)
    if result.returncode:
        print(result.stdout, file=sys.stderr)
        print(result.stderr, file=sys.stderr)
        result.check_returncode()
    return result


def verify(app, game=None):
    with tempfile.TemporaryDirectory(prefix='blockintosh-beta-', dir='/private/tmp') as temporary:
        scratch = Path(temporary)
        moved = scratch / 'Moved app with spaces.app'
        shutil.copytree(app, moved, symlinks=True)
        print('Verifying relocated app:', moved, flush=True)
        run(['/usr/bin/codesign', '--verify', '--deep', '--strict', moved])
        backend = moved / 'Contents/Resources/backend'
        minimum = plistlib.loads((moved / 'Contents/Info.plist').read_bytes())['LSMinimumSystemVersion']
        python = backend / 'python/Python.framework/Versions/Current/bin/python3'
        env = dict(os.environ, PATH=str(python.parent) + ':/usr/bin:/bin:/usr/sbin:/sbin',
                   BOM_DATA_DIR=str(scratch / 'player-data'),
                   BOM_CREDENTIAL_HELPER=str(moved / 'Contents/MacOS/BedrockCredentials'),
                   PYTHONHOME=str(python.parent.parent), PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
                   SSL_CERT_FILE=str(backend / 'python/cert.pem'))
        for key in ('PYTHONPATH', 'VIRTUAL_ENV', 'BOM_ROOT', 'WINEDLLPATH', 'DYLD_LIBRARY_PATH'):
            env.pop(key, None)
        inventory = json.loads((backend / 'payload-sha256.json').read_text())
        for name, expected in inventory.items():
            if hashlib.sha256((backend / name).read_bytes()).hexdigest() != expected:
                raise RuntimeError('Bundled payload hash mismatch: ' + name)
        for path in backend.rglob('*'):
            if path.is_symlink() and (not path.exists() or not path.resolve().is_relative_to(backend)):
                raise RuntimeError('External or broken bundle link: ' + str(path))
            if packaging.is_macho(path):
                loads = run(['/usr/bin/otool', '-L', path]).stdout.splitlines()[1:]
                for line in loads:
                    dependency = line.strip().split(' (compatibility version', 1)[0]
                    if dependency.startswith('/') and not dependency.startswith(('/usr/lib/', '/System/Library/')):
                        raise RuntimeError('External native dependency: ' + dependency)
                commands = run(['/usr/bin/otool', '-l', path]).stdout.splitlines()
                for required in re.findall(r'^\s*minos (\d+(?:\.\d+)*)', '\n'.join(commands), re.M):
                    if tuple(map(int, required.split('.'))) > tuple(map(int, minimum.split('.'))):
                        raise RuntimeError('App minimum macOS is lower than a bundled dependency: ' + str(path))
                for index, line in enumerate(commands):
                    if line.strip() == 'cmd LC_RPATH':
                        value = commands[index + 2].strip().removeprefix('path ').split(' (offset', 1)[0]
                        if value.startswith('/') and not value.startswith(('/usr/lib/', '/System/Library/')):
                            raise RuntimeError('External native library search path: ' + value)
        print('Signature, payload hashes and internal links verified', flush=True)
        probe = '''import json,sys,ssl,ctypes,sqlite3,lzma,cryptography,cffi,websocket
sys.path.insert(0, sys.argv[1])
import launcher_paths as paths, launcher_graphics as graphics, launcher_service as service
from threading_runtime import verify_delegate
assert paths.PACKAGED
assert graphics.runtime_plan('d3dmetal')['available']
assert not service.installed_games()
assert paths.default_prefix('gamehub-x64').is_relative_to(paths.DATA)
verify_delegate()
print(json.dumps({'python':sys.executable,'runtime':str(paths.RUNTIME_ROOT),'data':str(paths.DATA),'tlsRoots':ssl.create_default_context().cert_store_stats()}))
'''
        print(run([python, '-B', '-c', probe, backend / 'scripts'], env=env).stdout, end='', flush=True)
        result = run([python, '-B', backend / 'scripts/launcher_service.py', 'content-status'], env=env)
        content = json.loads(result.stdout)
        assert not content['worlds'] and not content['packs']
        wine = backend / 'runtime/containers/wine_installations/10000073/bin/wine'
        print(run([wine, '--version'], env=env).stdout, end='', flush=True)
        probe = scratch / 'runtime-load-probe'
        run(['/usr/bin/xcrun', 'clang', '-arch', 'x86_64', ROOT / 'tests/runtime_load_probe.c', '-o', probe])
        renderer = backend / 'runtime/downloads/gptk-4.0-2/external/D3DMetal.framework/Versions/A/D3DMetal'
        print(run([probe, renderer], env=env).stdout, end='', flush=True)
        for host in ('MinecraftGameHost.app', 'MinecraftPreviewGameHost.app'):
            print(run([backend / 'artifacts' / host / 'Contents/MacOS/MinecraftGameHost', '--verify'], env=env).stdout, end='', flush=True)
        if game:
            try:
                result = run([python, '-B', backend / 'scripts/launcher_service.py', 'setup',
                              '--game-dir', Path(game).resolve()], env=env, timeout=300)
                print(result.stdout, end='', flush=True)
                print('Fresh Default profile setup with bundled Wine and licensed GameInput passed', flush=True)
            finally:
                prefix = scratch / 'player-data/default/prefixes/gamehub-x64'
                server_env = dict(env, WINEPREFIX=str(prefix), WINEDEBUG='-all')
                server = wine.parent / 'wineserver'
                for flag in ('-k', '-w'):
                    subprocess.run([str(server), flag], env=server_env, timeout=30, capture_output=True)
        print('Relocated beta checks passed. No sign-in or game launch was performed.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', type=Path)
    parser.add_argument('--setup-game', type=Path, help='Also prepare an isolated prefix using an existing licensed game’s GameInput installer')
    args = parser.parse_args()
    verify(args.app, args.setup_game)
