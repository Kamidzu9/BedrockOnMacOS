#!/usr/bin/env python3
"""Isolated (Not)Proton 1.1.4 / CrossOver 26.3 Rosetta + D3DMetal experiment.

Uses the official runner patches directly, without installing into Steam.
This is not a test of NotProton's Steam shim, overlay, or Steam Input.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shlex
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_SHA = 'dabd725e5409b9dbc8fa8ab4e39b54d28ea6a2fabf647ae9801e2a52dc2f64f4'
NTDLL = {
    'x86_64-windows': ('6dff64c00793ce92124f1316985c63783f539f26b392975c70f57637458d2387',
                       'c0e21a9a5250f0a97c08d3c3e1798566255387213e2553b1e555264fb9ded97e', 'detour2-cx26.bin'),
    'i386-windows': ('2c60ee6b00dd13b7f6cb11017778a041ba6a321eaea194f1fa0dca7eab8403e2',
                     'e641d7b2e81ee13877823494679ba2d87e0d61b8a87e8a1ce92b4fe73631ae74', 'detour32-cx26.bin'),
}


def sha(path):
    with Path(path).open('rb') as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
        return digest.hexdigest()


def environment(output):
    runner = output / 'CrossOver'
    gptk = runner / 'lib64/apple_gptk'
    loader = runner / 'lib/wine/x86_64-unix/wine'
    env = dict(os.environ)
    for key in ('WINE_GPTK_LIBD3DSHARED_PATH', 'WINE_SONAME_LIBVULKAN',
                'DYLD_INSERT_LIBRARIES', 'WINELOADER', 'WINESERVER', 'CX_BOTTLE'):
        env.pop(key, None)
    env.update(CX_ROOT=str(runner), CX_HOME=str(output / 'cx-home'),
               CX_APPLEGPTK_LIBD3DSHARED_PATH=str(gptk / 'external/libd3dshared.dylib'),
               WINE_GPTK_LIBD3DSHARED_PATH=str(gptk / 'external/libd3dshared.dylib'),
               CX_GRAPHICS='d3dmetal', WINEMSYNC='0', WINELOADER=str(loader),
               WINESERVER=str(runner / 'bin/wineserver'),
               WINEDLLPATH=':'.join(str(p) for p in (
                   gptk / 'wine', runner / 'lib/wine/x86_64-windows',
                   runner / 'lib/wine/x86_64-unix')))
    return env


def verify(output):
    manifest = json.loads((output / 'runner.json').read_text())
    for relative, expected in manifest['files'].items():
        if sha(output / relative) != expected:
            raise RuntimeError('Experiment component changed: ' + relative)


def prepare(args, output):
    archive = args.archive.resolve()
    source = args.crossover.resolve() / 'Contents/SharedSupport/CrossOver'
    patcher = args.source.resolve() / 'ntdll-patch/apply.py'
    if archive.stat().st_size != 72987759 or sha(archive) != ARCHIVE_SHA:
        raise RuntimeError('NotProton 1.1.4 archive checksum/size mismatch.')
    revision = subprocess.check_output(['git', '-C', str(args.source), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != 'b12f382dd7ed51069898bd021179501be77606ba':
        raise RuntimeError('Use the upstream NotProton v1.1.4 source checkout.')
    patch_env = dict(os.environ)
    dependency_dir = ROOT / 'artifacts/notproton-python'
    patch_env['PYTHONPATH'] = str(dependency_dir) + os.pathsep + patch_env.get('PYTHONPATH', '')
    subprocess.run([sys.executable, '-c', 'import capstone'], env=patch_env, check=True)
    for arch, (clean, _, _) in NTDLL.items():
        if sha(source / 'lib/wine' / arch / 'ntdll.dll') != clean:
            raise RuntimeError('This experiment requires the supported, clean CrossOver 26.3 build.')
    if (output / 'CrossOver').exists() or (output / 'runner.json').exists():
        raise RuntimeError('Runner already exists; choose a fresh output directory.')
    if args.gptk_root:
        for name in ('wine/x86_64-windows/d3d12.dll', 'wine/x86_64-unix/d3d12.so',
                     'external/libd3dshared.dylib'):
            if not (args.gptk_root.expanduser().resolve() / name).is_file():
                raise RuntimeError('Missing external GPTK component: ' + name)
    output.mkdir(parents=True, exist_ok=True)
    runner = output / 'CrossOver'
    # Independent APFS clone: patches cannot change the installed CrossOver files.
    subprocess.run(['/bin/cp', '-cR', str(source), str(runner)], check=True)
    if args.gptk_root:
        paired = runner / 'lib64/apple_gptk'
        paired.rename(paired.with_name('apple_gptk-crossover-original'))
        subprocess.run(['/bin/cp', '-cR', str(args.gptk_root.expanduser().resolve()), str(paired)], check=True)
    resources = 'NotProton.app/Contents/Resources/NotProtonApp_NotProtonApp.bundle/Contents/Resources/'
    files = {}
    with zipfile.ZipFile(archive) as release:
        for arch, (_, patched, payload) in NTDLL.items():
            detour = output / payload
            detour.write_bytes(release.read(resources + payload))
            dll = runner / 'lib/wine' / arch / 'ntdll.dll'
            subprocess.run([sys.executable, str(patcher), str(dll), str(dll), str(detour)], env=patch_env, check=True)
            if sha(dll) != patched:
                raise RuntimeError('Patched ntdll differs from the upstream pinned result.')
            files[str(dll.relative_to(output))] = patched
        for arch, name in (('x86_64-windows', 'lsteamclient.dll'),
                           ('i386-windows', 'lsteamclient.dll'), ('x86_64-unix', 'lsteamclient.so')):
            dll = runner / 'lib/wine' / arch / name
            dll.write_bytes(release.read(resources + 'payload/bridge/' + arch + '-' + name))
            files[str(dll.relative_to(output))] = sha(dll)
    (output / 'cx-home').mkdir(exist_ok=True)
    env = environment(output)
    wrappers = output / 'bin'
    wrappers.mkdir()
    for name, executable in (('wine', env['WINELOADER']), ('wineserver', env['WINESERVER'])):
        wrapper = wrappers / name
        exports = '\n'.join('export ' + key + '=' + shlex.quote(env[key]) for key in (
            'CX_ROOT', 'CX_HOME', 'CX_GRAPHICS', 'CX_APPLEGPTK_LIBD3DSHARED_PATH', 'WINE_GPTK_LIBD3DSHARED_PATH',
            'WINELOADER', 'WINESERVER', 'WINEDLLPATH', 'WINEMSYNC'))
        wrapper.write_text('#!/bin/sh\nunset WINE_GPTK_LIBD3DSHARED_PATH WINE_SONAME_LIBVULKAN DYLD_INSERT_LIBRARIES CX_BOTTLE\n'
                           + exports + '\nexport WINEDLLOVERRIDES="${WINEDLLOVERRIDES:+$WINEDLLOVERRIDES;}d3d11,d3d12,dxgi=n,b"\n'
                           + 'exec ' + shlex.quote(executable) + ' "$@"\n')
        wrapper.chmod(0o755)
        files[str(wrapper.relative_to(output))] = sha(wrapper)
    for path in (Path(env['WINELOADER']), Path(env['WINESERVER']),
                 Path(env['CX_APPLEGPTK_LIBD3DSHARED_PATH'])):
        files[str(path.relative_to(output))] = sha(path)
    renderer = runner / 'lib64/apple_gptk'
    for path in renderer.rglob('*'):
        if path.is_file():
            files[str(path.relative_to(output))] = sha(path)
    version = plistlib.loads((renderer / 'external/D3DMetal.framework/Versions/A/Resources/version.plist').read_bytes())
    (output / 'runner.json').write_text(json.dumps({
        'notproton': '1.1.4', 'sourceCommit': revision, 'archiveSha256': ARCHIVE_SHA,
        'crossover': str(args.crossover), 'graphics': 'D3DMetal',
        'externalGptkSource': str(args.gptk_root) if args.gptk_root else None,
        'd3dmetalVersion': version['CFBundleVersion'],
        'steamIntegrationTested': False, 'files': files}, indent=2) + '\n')
    print('Prepared isolated patched runner:', runner)


def probe(output, execute_indirect=False):
    verify(output)
    binary = output / 'graphics_probe.exe'
    subprocess.run(['x86_64-w64-mingw32-gcc', str(ROOT / 'tests/graphics_probe.c'),
                    '-o', str(binary), '-Wall', '-Wextra', '-Wno-cast-function-type', '-luuid'], check=True)
    env = environment(output)
    env.update(WINEPREFIX=str(output / 'probe-prefix'), WINEDEBUG='+loaddll,+seh',
               WINEDLLOVERRIDES='winemenubuilder.exe=d;d3d11,d3d12,dxgi=n,b')
    results = []
    try:
        for api in ('d3d11', 'd3d12'):
            report = output / (api + '.log')
            report.unlink(missing_ok=True)
            with (output / (api + '-wine.log')).open('w') as log:
                try:
                    code = subprocess.run([env['WINELOADER'], str(binary), api,
                        'Z:' + str(report).replace('/', '\\')]
                        + (['indirect'] if execute_indirect and api == 'd3d12' else []), env=env, stdout=log,
                        stderr=subprocess.STDOUT, timeout=90).returncode
                except subprocess.TimeoutExpired:
                    code = 'timeout'
            text = report.read_text(errors='replace') if report.exists() else 'Probe did not start.'
            passed = code == 0
            if api == 'd3d12':
                passed = passed and 'BEDROCK_D3D12_12_1 supported' in text
                if execute_indirect:
                    passed = passed and 'BEDROCK_INDIRECT_RENDER passed' in text
            results.append({'api': api, 'exitCode': code, 'report': text, 'passed': passed,
                            'executeIndirectPixelTest': execute_indirect and api == 'd3d12'})
            print(api + ': ' + str(code) + '\n' + text, flush=True)
            subprocess.run([env['WINESERVER'], '-k'], env=env, timeout=10, check=False)
    finally:
        subprocess.run([env['WINESERVER'], '-k'], env=env, timeout=10, check=False)
        (output / 'summary.json').write_text(json.dumps({'results': results,
            'runner': json.loads((output / 'runner.json').read_text())}, indent=2) + '\n')
    return int(any(not item['passed'] for item in results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('prepare', 'probe', 'setup', 'play', 'stop'))
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/notproton-investigation')
    parser.add_argument('--archive', type=Path, default=ROOT / 'artifacts/runtimes/downloads/NotProton-1.1.4.zip')
    parser.add_argument('--source', type=Path, default=ROOT / 'upstream/NotProton')
    parser.add_argument('--crossover', type=Path, default=Path('/Applications/CrossOver.app'))
    parser.add_argument('--gptk-root', type=Path, help='prepare: clone a complete external GPTK wine/external pair for comparison')
    parser.add_argument('--game-dir', type=Path)
    parser.add_argument('--execute-indirect', action='store_true', help='Probe GPU pixel readback for direct and indirect D3D12 draws')
    parser.add_argument('--debug-channels', default='-all', help='Use -all for performance comparisons; diagnostic Wine tracing can affect timing')
    args = parser.parse_args()
    if args.gptk_root and args.command != 'prepare':
        parser.error('--gptk-root selects a renderer during prepare; use --output for that prepared runner afterward')
    if args.execute_indirect and args.command != 'probe':
        parser.error('--execute-indirect requires the probe command')
    output = args.output.expanduser().resolve()
    if args.command == 'prepare':
        prepare(args, output)
        return 0
    verify(output)
    if args.command == 'probe':
        return probe(output, args.execute_indirect)
    if args.command == 'stop':
        env = environment(output)
        env['WINEPREFIX'] = str(output / 'game-prefix')
        return subprocess.run([env['WINESERVER'], '-k'], env=env, timeout=10).returncode
    if not args.game_dir:
        parser.error('setup/play requires --game-dir pointing to your licensed installation')
    version = json.loads((output / 'runner.json').read_text()).get('d3dmetalVersion', '3.0')
    print('Using NotProton patched CrossOver 26.3 with D3DMetal ' + version + '.', flush=True)
    # builtin prevents the general launcher from injecting GameHub's renderer;
    # the verified workspace wrapper selects CrossOver's paired D3DMetal.
    command = [sys.executable, str(ROOT / 'scripts/launch-experiment.py'),
               '--wine', str(output / 'bin/wine'), '--prefix', str(output / 'game-prefix'),
               '--graphics', 'builtin', '--game-dir', str(args.game_dir.expanduser().resolve()),
               '--debug-channels=' + args.debug_channels,
               '--winrt', '--native-gameinput', '--install-gameinput', '--native-threading']
    if args.command == 'setup':
        command.append('--setup-only')
    else:
        command.append('--metal-hud')
    log = output / (args.command + '.log')
    print('Launch diagnostics:', log, flush=True)
    with log.open('w') as diagnostics:
        return subprocess.run(command, stdout=diagnostics, stderr=subprocess.STDOUT).returncode


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
