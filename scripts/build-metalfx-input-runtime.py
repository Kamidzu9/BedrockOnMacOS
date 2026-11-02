"""Build the opt-in automatic input-scale driver over the pinned graphics runtime."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'artifacts/metalsharp-4-source/src/wine')
    parser.add_argument('--build', type=Path, default=ROOT / 'artifacts/metalsharp-driver-build')
    parser.add_argument('--mullion-source', type=Path, default=ROOT / 'artifacts/mullion-build-source')
    parser.add_argument('--mullion-build', type=Path, default=ROOT / 'artifacts/mullion-build-arm64x')
    parser.add_argument('--base', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh3')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh4')
    args = parser.parse_args()
    source, build, base, output = [getattr(args, key).resolve() for key in ('source', 'build', 'base', 'output')]
    mullion_source, mullion_build = args.mullion_source.resolve(), args.mullion_build.resolve()
    if output.exists() or output == base:
        raise RuntimeError('Choose a new runtime output; existing runtimes are preserved.')
    lock = json.loads((ROOT / 'sources.lock.json').read_text())
    expected, scaling = lock['metalsharp_blockintosh'], lock['metalsharp_input_scaling']
    if subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip() != expected['wineCommit']:
        raise RuntimeError('Wine source does not match the pinned MetalSharp commit.')
    patches = [ROOT / expected['patch'], ROOT / expected['loaderPatch'], ROOT / scaling['patch']]
    if sha(patches[-1]) != scaling['patchSHA256']:
        raise RuntimeError('Input-scale patch checksum mismatch.')
    mullion_patch = ROOT / scaling['mullionPatch']
    mullion_files = ['src/mullion/mullion_presenter.cpp', 'src/winemetal/unix/winemetal_unix.c']
    if (sha(mullion_patch) != scaling['mullionPatchSHA256'] or
            subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=mullion_source, text=True).strip() != lock['metalsharp_graphics_update']['mullionCommit'] or
            subprocess.check_output(['git', 'diff', '--name-only'], cwd=mullion_source, text=True).splitlines() != mullion_files or
            subprocess.check_output(['git', 'diff', '--', *mullion_files], cwd=mullion_source) != mullion_patch.read_bytes()):
        raise RuntimeError('Mullion source differs from the pinned native-output patch.')
    paths = {name for patch in patches for name in re.findall(r'^--- a/(.+)$', patch.read_text(), re.M)}
    # Reconstruct the exact approved source in a temporary tree. This accepts
    # neither unrelated edits nor a stale driver lacking the scaling patch.
    with tempfile.TemporaryDirectory(prefix='blockintosh-driver-source-') as temporary:
        tree = Path(temporary)
        for name in paths:
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=source))
        for patch in patches:
            subprocess.run(['git', 'apply', str(patch)], cwd=tree, check=True)
        changed = set(subprocess.check_output(['git', 'diff', '--name-only'], cwd=source, text=True).splitlines())
        if changed != paths or any((source / name).read_bytes() != (tree / name).read_bytes() for name in paths):
            raise RuntimeError('Wine source differs from the approved host and input-scale patches.')
    driver = 'lib/wine/aarch64-unix/winemac.so'
    core = 'lib/wine/aarch64-unix/ntdll.so'
    if sha(base / driver) != scaling['baseDriverSHA256'] or sha(base / core) != expected['coreSHA256']:
        raise RuntimeError('Base runtime does not match the pinned graphics/host integration.')
    for relative, digest in expected['graphicsSHA256'].items():
        if relative.startswith('lib/mullion/') or relative == 'lib/wine/aarch64-windows/winemetal.dll' or relative == 'lib/wine/aarch64-unix/winemetal.so':
            continue  # Replaced below from the verified patched source/build.
        if sha(base / relative) != digest:
            raise RuntimeError('Base graphics component differs from its pinned hash: ' + relative)
    env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET='15.0')
    subprocess.run(['make', '-j6', 'CC=/usr/bin/clang -arch arm64', 'dlls/winemac.drv/winemac.so'], cwd=build, env=env, check=True)
    modules = [('d3d10core.dll', 'd3d10'), ('d3d11.dll', 'd3d11'), ('d3d12.dll', 'd3d12'),
               ('d3d12core.dll', 'd3d12'), ('dxgi.dll', 'dxgi'), ('winemetal.dll', 'winemetal')]
    # Meson postprocessing adds Wine's builtin signature. Building only the
    # .dll target skips it and makes Wine load unrelated system32 stubs.
    targets = ['src/' + folder + '/' + name + '.postproc' for name, folder in modules] + ['src/winemetal/unix/winemetal.so']
    subprocess.run(['ninja', '-j6', '-C', str(mullion_build), *targets], env=env, check=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.metalfx-input-', dir=output.parent) as temporary:
        stage = Path(temporary) / 'runtime'
        subprocess.run(['/bin/cp', '-cR', str(base), str(stage)], check=True)
        shutil.copy2(build / 'dlls/winemac.drv/winemac.so', stage / driver)
        subprocess.run(['codesign', '--force', '--sign', '-', str(stage / driver)], check=True)
        subprocess.run(['codesign', '--verify', '--strict', str(stage / driver)], check=True)
        record = json.loads((base / '.blockintosh-runtime.json').read_text())
        for name, folder in modules:
            relative = 'lib/mullion/aarch64-windows/' + name
            if (mullion_build / 'src' / folder / name).read_bytes()[64:80] != b'Wine builtin DLL':
                raise RuntimeError('Mullion module is missing Wine builtin postprocessing: ' + name)
            shutil.copy2(mullion_build / 'src' / folder / name, stage / relative)
            record['graphicsSHA256'][relative] = sha(stage / relative)
            if name == 'winemetal.dll':
                relative = 'lib/wine/aarch64-windows/' + name
                shutil.copy2(mullion_build / 'src' / folder / name, stage / relative)
                record['graphicsSHA256'][relative] = sha(stage / relative)
        for relative in ('lib/mullion/aarch64-unix/winemetal.so', 'lib/wine/aarch64-unix/winemetal.so'):
            target = stage / relative
            shutil.copy2(mullion_build / 'src/winemetal/unix/winemetal.so', target)
            subprocess.run(['codesign', '--force', '--sign', '-', str(target)], check=True)
            subprocess.run(['codesign', '--verify', '--strict', str(target)], check=True)
            record['graphicsSHA256'][relative] = sha(target)
        record.update(integration='blockintosh4', driverSHA256=sha(stage / driver),
                      inputScalePatchSHA256=scaling['patchSHA256'], outputScalePatchSHA256=scaling['mullionPatchSHA256'])
        (stage / '.blockintosh-runtime.json').write_text(json.dumps(record, indent=2) + '\n')
        stage.rename(output)
    print(output)


if __name__ == '__main__':
    main()
