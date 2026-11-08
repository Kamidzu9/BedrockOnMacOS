#!/usr/bin/env python3
"""Integrate the pinned MetalSharp Wine 5 release without rebuilding its renderers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import launcher_metalsharp as metalsharp

ROOT = Path(__file__).resolve().parents[1]
DRIVER = 'lib/wine/aarch64-unix/winemac.so'
CORE = 'lib/wine/aarch64-unix/ntdll.so'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'artifacts/metalsharp-5-source')
    parser.add_argument('--archive', type=Path, default=ROOT / 'artifacts/metalsharp-5-update/downloads/metalsharp-wine-5.0-arm64.tar.xz')
    parser.add_argument('--build', type=Path, default=ROOT / 'artifacts/metalsharp-5-driver-build')
    parser.add_argument('--wine-tools', type=Path, help='Reuse compatible Wine 11.20 native build tools; no parser generation is needed')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/runtime/engines' / 'blockintosh-wine-1.0-arm64')
    parser.add_argument('--write-lock', action='store_true', help='Record the assembled runtime in sources.lock.json')
    args = parser.parse_args()
    if args.write_lock and metalsharp.VERSION != '1.0':
        raise RuntimeError('This historical Wine 1.0 recipe cannot replace Wine 2.0 pins. Use install-metalsharp.py.')
    source, archive, build, output = [getattr(args, key).resolve() for key in ('source', 'archive', 'build', 'output')]
    lock_path = ROOT / 'sources.lock.json'
    lock = json.loads(lock_path.read_text())
    pin = lock['metalsharp5_update']
    if output.exists():
        raise RuntimeError('Choose a new output; existing runtimes are preserved.')
    if archive.stat().st_size != pin['bytes'] or sha(archive) != pin['archiveSHA256']:
        raise RuntimeError('MetalSharp release archive checksum mismatch.')
    if subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip() != pin['wineCommit']:
        raise RuntimeError('Wine source commit mismatch.')
    patches = [ROOT / pin[key] for key in ('patch', 'loaderPatch')]
    for patch, key in zip(patches, ('patchSHA256', 'loaderPatchSHA256')):
        if sha(patch) != pin[key]:
            raise RuntimeError('Integration patch checksum mismatch: ' + str(patch))
    paths = {name for patch in patches for name in re.findall(r'^--- a/(.+)$', patch.read_text(), re.M)}
    with tempfile.TemporaryDirectory(prefix='metalsharp5-source-') as temporary:
        tree = Path(temporary)
        for name in paths:
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=source))
        for patch in patches:
            subprocess.run(['git', 'apply', str(patch)], cwd=tree, check=True)
        changed = set(subprocess.check_output(['git', 'diff', '--name-only'], cwd=source, text=True).splitlines())
        if changed != paths or any((tree / name).read_bytes() != (source / name).read_bytes() for name in paths):
            raise RuntimeError('Wine source differs from the approved integration patches.')
    build.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET='15.0')
    env['PATH'] = '/opt/homebrew/opt/bison/bin:/opt/homebrew/opt/flex/bin:/opt/homebrew/bin:' + env['PATH']
    tools = []
    if args.wine_tools:
        # These targets use widl/makedep, with no bison-generated code. This
        # avoids rebuilding parser tools solely to replace two native modules.
        tools = ['--with-wine-tools=' + os.path.relpath(args.wine_tools.resolve(), build)]
        env['wine_cv_recent_bison'] = 'yes'
    site = ROOT / pin['configSite']
    if sha(site) != pin['configSiteSHA256']:
        raise RuntimeError('Wine deployment configuration checksum mismatch.')
    subprocess.run([os.path.relpath(source / 'configure', build), *tools, '--enable-archs=none',
        '--without-freetype', '--without-x', '--without-wayland', '--without-vulkan', '--without-opengl', '--disable-tests',
        'CC=/usr/bin/clang -arch arm64', 'CFLAGS=-O2 -mmacosx-version-min=15.0',
        'LDFLAGS=-mmacosx-version-min=15.0 -Wl,-headerpad_max_install_names',
        'CONFIG_SITE=' + os.path.relpath(site, build)], cwd=build, env=env, check=True)
    subprocess.run(['make', '-j6', 'CC=/usr/bin/clang -arch arm64', 'dlls/ntdll/ntdll.so', 'dlls/winemac.drv/winemac.so'],
                   cwd=build, env=env, check=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.metalsharp5-', dir=output.parent) as temporary:
        temporary = Path(temporary)
        # Only the checksum-verified official archive is extracted. Its original
        # licenses and Apple-signed converter are retained unchanged.
        subprocess.run(['tar', '-xJf', str(archive), '-C', str(temporary)], check=True)
        stage = temporary / 'metalsharp-wine-5.0-arm64'
        originals = {name: sha(stage / name) for name in (DRIVER, CORE)}
        for relative, built in ((DRIVER, 'dlls/winemac.drv/winemac.so'), (CORE, 'dlls/ntdll/ntdll.so')):
            target = stage / relative
            shutil.copy2(build / built, target)
            subprocess.run(['codesign', '--force', '--sign', '-', str(target)], check=True)
            subprocess.run(['codesign', '--verify', '--strict', str(target)], check=True)
        # Upstream already routes canonical NGX/NVAPI per lane. Mullion's SDK
        # alias uses its own core; the VKD3D alias is routed by the loader patch.
        (stage / 'lib/wine/aarch64-windows/_nvngx.dll').symlink_to('nvngx.dll')
        graphics = {}
        for name in ('lib/mullion', 'lib/vkd3d-proton', 'lib/dxvk', 'share/licenses'):
            for path in sorted((stage / name).rglob('*')):
                if path.is_file():
                    graphics[path.relative_to(stage).as_posix()] = sha(path)
        for name in ('lib/libMoltenVK.dylib', 'lib/libvulkan.1.dylib', 'lib/libmetalirconverter.dylib',
                     'share/vulkan/icd.d/MoltenVK_icd.json', 'lib/wine/aarch64-unix/winemetal.so',
                     'lib/wine/aarch64-unix/win32u.so', 'lib/wine/aarch64-windows/winemetal.dll',
                     'lib/wine/aarch64-windows/nvapi64.dll', 'lib/wine/aarch64-windows/nvngx.dll',
                     'lib/wine/aarch64-windows/_nvngx.dll', 'lib/wine/aarch64-windows/libarm64ecfex.dll',
                     'lib/wine/aarch64-windows/libwow64fex.dll'):
            graphics[name] = sha(stage / name)
        for name in ('d3d12.dll', 'd3d12core.dll', 'dxgi.dll', 'nvngx.dll', 'nvapi64.dll'):
            if (stage / 'lib/vkd3d-proton/x86_64-windows' / name).read_bytes()[64:80] != b'Wine builtin DLL':
                raise RuntimeError('The matched VKD3D payload must be Wine builtin-stamped: ' + name)
        record = {key: pin[key] for key in ('metalsharpVersion', 'wineCommit', 'sourceCommit', 'release',
                    'archive', 'archiveSHA256', 'patch', 'patchSHA256', 'loaderPatch', 'loaderPatchSHA256',
                    'mullionCommit', 'vkd3dCommit', 'vkd3dVersion', 'fexCommit')}
        record.update(integration='blockintosh-wine-1.0', recipe='scripts/build-metalsharp5-runtime.py',
            driverSHA256=sha(stage / DRIVER), coreSHA256=sha(stage / CORE),
            originalDriverSHA256=originals[DRIVER], originalCoreSHA256=originals[CORE], graphicsSHA256=graphics)
        (stage / '.blockintosh-runtime.json').write_text(json.dumps(record, indent=2) + '\n')
        stage.rename(output)
    if args.write_lock:
        lock['metalsharp_blockintosh'] = record
        lock_path.write_text(json.dumps(lock, indent=2) + '\n')
    print(output)


if __name__ == '__main__':
    main()
