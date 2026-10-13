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
import zipfile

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
        # Match the deep paths produced by App Translocation. A short relocated
        # path missed Wine's optional-installer crash during the original beta QA.
        moved = scratch / 'AppTranslocation' / ('long-path-' + 'a' * 64) / 'd/Moved app with spaces.app'
        moved.parent.mkdir(parents=True)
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
        probe = '''import json,sys,ssl,ctypes,sqlite3,lzma,cryptography,cffi,websocket,olefile
sys.path.insert(0, sys.argv[1])
import launcher_paths as paths, launcher_graphics as graphics, launcher_service as service, launcher_discord as discord
from threading_runtime import verify_delegate
assert paths.PACKAGED
assert graphics.runtime_plan('d3dmetal')['available']
assert not service.installed_games()
assert discord.activity({'enabled': True, 'showLauncher': True, 'launcherStartedAt': 100})['details'] == 'In the launcher'
assert paths.default_prefix('gamehub-x64').is_relative_to(paths.DATA)
verify_delegate()
print(json.dumps({'python':sys.executable,'runtime':str(paths.RUNTIME_ROOT),'data':str(paths.DATA),'tlsRoots':ssl.create_default_context().cert_store_stats()}))
'''
        print(run([python, '-B', '-c', probe, backend / 'scripts'], env=env).stdout, end='', flush=True)
        worker = subprocess.run([str(python), '-B', str(backend / 'scripts/launcher_service.py'), 'discord-presence'],
                                input='{"enabled":false}\n', env=env, capture_output=True, text=True, timeout=10, check=True)
        assert any(json.loads(line).get('status') == 'Discord presence off' for line in worker.stdout.splitlines())
        print('Bundled Discord worker startup and EOF shutdown verified without publishing activity', flush=True)
        result = run([python, '-B', backend / 'scripts/launcher_service.py', 'content-status'], env=env)
        content = json.loads(result.stdout)
        assert not content['worlds'] and not content['packs']
        wine = backend / 'runtime/wine/bin/wine'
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
                prefix = scratch / 'player-data/default/prefixes/gamehub-x64'
                redist = prefix / 'drive_c/Program Files/Microsoft GameInput/x64/GameInputRedist.dll'
                previous = redist.stat()
                result = run([python, '-B', backend / 'scripts/launcher_service.py', 'setup',
                              '--game-dir', Path(game).resolve()], env=env, timeout=300)
                current = redist.stat()
                if (current.st_ino, current.st_mtime_ns) != (previous.st_ino, previous.st_mtime_ns):
                    raise RuntimeError('Repeated setup unexpectedly replaced GameInput.')
                print('Repeated setup reused the completed prefix and GameInput installation', flush=True)
                payload = prefix / 'drive_c/Program Files/Microsoft GameInput'
                targets = list(payload.rglob('*')) + [prefix / 'drive_c/windows/system32' / name
                    for name in ('GameInput.dll', 'GameInputRedist.dll', 'xgameruntime.dll')]
                expected = {path: hashlib.sha256(path.read_bytes()).hexdigest()
                            for path in targets if path.is_file()}
                world = prefix / 'drive_c/users/steamuser/AppData/Roaming/Minecraft Bedrock/Users/Shared/games/com.mojang/minecraftWorlds/RuntimeRepairFixture'
                world.mkdir(parents=True)
                fixture = b'isolated runtime repair world fixture'
                (world / 'level.dat').write_bytes(fixture)
                (world / 'levelname.txt').write_text('Runtime repair fixture')
                for relative in ('x64/GameInputRedist.dll', 'x64/GameInputRedistService.exe'):
                    (payload / relative).write_bytes(b'damaged runtime fixture')
                (payload / 'x86/GameInputRedist.dll').unlink()
                for name in ('GameInput.dll', 'GameInputRedist.dll', 'xgameruntime.dll'):
                    (prefix / 'drive_c/windows/system32' / name).write_bytes(b'damaged import fixture')
                result = run([python, '-B', backend / 'scripts/launcher_service.py', 'repair',
                              '--game-dir', Path(game).resolve()], env=env, timeout=300)
                print(result.stdout, end='', flush=True)
                if any(not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest
                       for path, digest in expected.items()):
                    raise RuntimeError('Repair did not restore every damaged GameInput/GDK file.')
                if (world / 'level.dat').read_bytes() != fixture:
                    raise RuntimeError('Repair changed the fixture world.')
                backups = list((scratch / 'player-data/backups/default').glob('*.bomprofile'))
                if len(backups) != 1:
                    raise RuntimeError('Repair did not create exactly one Minecraft-data backup.')
                with zipfile.ZipFile(backups[0]) as archive:
                    world_files = [name for name in archive.namelist() if name.endswith('/RuntimeRepairFixture/level.dat')]
                    if archive.testzip() or len(world_files) != 1 or archive.read(world_files[0]) != fixture:
                        raise RuntimeError('Repair backup did not preserve the fixture world.')
                print('Real GameInput/GDK repair, world preservation and repair backup verified', flush=True)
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
