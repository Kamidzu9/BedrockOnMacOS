#!/usr/bin/env python3
"""Build Blockintosh's window/input and host-relaunch integration for MetalSharp 4.0.

Keep the official FEX, PE modules and renderers intact in a separate runtime.
Fetch MetalSharp-Wine tag v4.0 and its src/wine submodule before running this.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from build_patches import apply_build_patch

ROOT = Path(__file__).resolve().parents[1]
WINE_COMMIT = '6824dba8ccca8ea3066a76252c769316de7c226b'
PATCH = ROOT / 'patches/metalsharp/0001-blockintosh-window-and-input-parity.patch'
LOADER_PATCH = ROOT / 'patches/metalsharp/0002-preserve-game-host-on-process-relaunch.patch'
DRIVER = 'lib/wine/aarch64-unix/winemac.so'
CORE = 'lib/wine/aarch64-unix/ntdll.so'
MARKER = '.blockintosh-runtime.json'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'artifacts/metalsharp-4-source/src/wine')
    parser.add_argument('--base', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64')
    parser.add_argument('--build', type=Path, default=ROOT / 'artifacts/metalsharp-driver-build')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh2')
    args = parser.parse_args()
    source, base, build, output = (value.resolve() for value in (args.source, args.base, args.build, args.output))
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
    if commit != WINE_COMMIT:
        raise RuntimeError('Wine source does not match MetalSharp 4.0.')
    for patch, path in ((PATCH, 'dlls/winemac.drv'), (LOADER_PATCH, 'dlls/ntdll/unix/loader.c')):
        reverse = subprocess.run(['git', 'apply', '--reverse', '--check', str(patch)], cwd=source, capture_output=True)
        if reverse.returncode:
            apply_build_patch(source, patch)
        changes = subprocess.check_output(['git', 'diff', '--', path], cwd=source)
        if changes != patch.read_bytes():
            raise RuntimeError('The source differs from the recorded integration patch: ' + path)
    if output.exists() or base == output:
        raise RuntimeError('Choose a new runtime output; existing runtimes are preserved.')
    build.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET='15.0')
    env['PATH'] = '/opt/homebrew/opt/bison/bin:/opt/homebrew/opt/flex/bin:/opt/homebrew/bin:' + env['PATH']
    # Replace only the native driver and loader core. PE modules and FEX remain
    # the official release; no cross compiler or renderer rebuild is needed.
    # Wine's generated Makefile needs a relative srcdir when the workspace
    # contains spaces (for example GitHub Desktop).
    subprocess.run([os.path.relpath(source / 'configure', build), '--enable-archs=none', '--without-x', '--without-wayland',
                    '--without-vulkan', '--without-opengl', '--disable-tests', 'CC=clang -arch arm64',
                    'CFLAGS=-O2 -mmacosx-version-min=15.0',
                    'LDFLAGS=-mmacosx-version-min=15.0 -Wl,-headerpad_max_install_names',
                    'CONFIG_SITE=' + os.path.relpath(source.parents[1] / 'scripts/config.site', build)], cwd=build, env=env, check=True)
    subprocess.run(['make', '-j6', 'dlls/ntdll/ntdll.so', 'dlls/winemac.drv/winemac.so'], cwd=build, env=env, check=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.metalsharp-integration-', dir=output.parent) as temporary:
        stage = Path(temporary) / 'runtime'
        subprocess.run(['/bin/cp', '-cR', str(base), str(stage)], check=True)
        for relative, built in ((DRIVER, 'dlls/winemac.drv/winemac.so'), (CORE, 'dlls/ntdll/ntdll.so')):
            target = stage / relative
            shutil.copy2(build / built, target)
            subprocess.run(['codesign', '--force', '--sign', '-', str(target)], check=True)
            subprocess.run(['codesign', '--verify', '--strict', str(target)], check=True)
        (stage / MARKER).write_text(json.dumps({'integration': 'blockintosh2', 'metalsharpVersion': '4.0',
            'wineCommit': commit, 'patchSHA256': digest(PATCH), 'loaderPatchSHA256': digest(LOADER_PATCH),
            'driverSHA256': digest(stage / DRIVER), 'coreSHA256': digest(stage / CORE),
            'originalDriverSHA256': digest(base / DRIVER), 'originalCoreSHA256': digest(base / CORE)}, indent=2) + '\n')
        stage.rename(output)
    print(output)


if __name__ == '__main__':
    main()
