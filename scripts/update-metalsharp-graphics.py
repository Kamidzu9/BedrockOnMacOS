#!/usr/bin/env python3
"""Assemble the pinned FEX graphics update without changing Wine or its host patches.

Inputs are checksum-verified release packages and a clean Mullion source build.
See docs/metalsharp-graphics-update.md for the compiler recipe.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assemble(base, output, packages, source, build):
    lock = json.loads((ROOT / 'sources.lock.json').read_text())
    update = lock['metalsharp_graphics_update']
    expected = lock['metalsharp_blockintosh']
    if output.exists() or output == base:
        raise RuntimeError('Use a new output directory; existing runtimes are preserved.')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
    diff = subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=source, text=True)
    if commit != update['mullionCommit'] or diff:
        raise RuntimeError('Mullion must be built from the clean pinned source commit.')
    for item in update['downloads']:
        if sha(packages / 'downloads' / item['name']) != item['sha256']:
            raise RuntimeError('Graphics archive checksum mismatch: ' + item['name'])
    for name, relative in [('coreSHA256', 'lib/wine/aarch64-unix/ntdll.so'),
                           ('driverSHA256', 'lib/wine/aarch64-unix/winemac.so')]:
        digest = (lock.get('metalsharp_input_scaling', {}).get('baseDriverSHA256', expected[name])
                  if name == 'driverSHA256' else expected[name])
        if sha(base / relative) != digest:
            raise RuntimeError('Base runtime is missing the pinned Blockintosh host integration.')
    subprocess.run(['/bin/cp', '-cR', str(base), str(output)], check=True)
    changed = []

    def copy(source_file, relative):
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink():
            target.unlink()
        shutil.copy2(source_file, target)
        changed.append(relative)

    vkd3d = packages / 'vkd3d-proton-v4.9-arm64/vkd3d-proton-v4.9-arm64'
    molten = packages / 'moltenvk-v4.9-universal/moltenvk-v4.9-universal'
    for name in ('d3d12.dll', 'd3d12core.dll'):
        copy(vkd3d / 'aarch64-windows' / name, 'lib/vkd3d-proton/x86_64-windows/' + name)
    for name in ('dxgi.dll', 'd3d11.dll', 'd3d10core.dll'):
        copy(vkd3d / 'x86_64-windows' / name, 'lib/vkd3d-proton/x86_64-windows/' + name)
    # Bedrock does not use NGX; enabling MetalFX/DLSS also needs newer Wine routing.
    # Do not mix this lane's NVAPI with the Mullion builtins.
    for name in ('libMoltenVK.dylib', 'libmetalirconverter.dylib'):
        copy(molten / name, 'lib/' + name)
    manifest = json.loads((molten / 'MoltenVK_icd.json').read_text())
    manifest['ICD']['library_path'] = '../../../lib/libMoltenVK.dylib'
    icd = 'share/vulkan/icd.d/MoltenVK_icd.json'
    (output / icd).write_text(json.dumps(manifest, indent=2) + '\n')
    changed.append(icd)
    for name, folder in [('d3d10core.dll', 'd3d10'), ('d3d11.dll', 'd3d11'),
                         ('d3d12.dll', 'd3d12'), ('d3d12core.dll', 'd3d12'),
                         ('dxgi.dll', 'dxgi'), ('winemetal.dll', 'winemetal')]:
        copy(build / 'src' / folder / name, 'lib/mullion/aarch64-windows/' + name)
        if name == 'winemetal.dll':
            copy(build / 'src' / folder / name, 'lib/wine/aarch64-windows/' + name)
    for relative in ('lib/mullion/aarch64-unix/winemetal.so', 'lib/wine/aarch64-unix/winemetal.so'):
        copy(build / 'src/winemetal/unix/winemetal.so', relative)
        target = output / relative
        # Link against the runtime's relocated IDs; no build-machine paths.
        dependencies = subprocess.check_output(['otool', '-L', str(target)], text=True)
        for line in dependencies.splitlines()[1:]:
            dependency = line.strip().split(' (', 1)[0]
            if dependency.startswith(str(base)):
                subprocess.run(['install_name_tool', '-change', dependency,
                                '@rpath/' + Path(dependency).name, str(target)], check=True)
        subprocess.run(['codesign', '--force', '--sign', '-', str(target)], check=True)
    for folder, version in [('mullion', 'Mullion ' + commit), ('vkd3d-proton', 'VKD3D-Proton macOS 4.9')]:
        relative = 'lib/' + folder + '/VERSION'
        (output / relative).write_text(version + '\n')
        changed.append(relative)
    for package in (vkd3d, molten):
        for path in package.iterdir():
            if path.name.startswith(('LICENSE', 'ACKNOWLEDGEMENTS')):
                copy(path, 'share/licenses/blockintosh-graphics-update/' + package.name + '/' + path.name)
    copy(source / 'LICENSE', 'share/licenses/blockintosh-graphics-update/mullion/LICENSE')
    record = json.loads((base / '.blockintosh-runtime.json').read_text())
    record.update(integration='blockintosh3', graphicsUpdate=update['id'],
                  mullionCommit=commit, graphicsSHA256={relative: sha(output / relative) for relative in changed})
    (output / '.blockintosh-runtime.json').write_text(json.dumps(record, indent=2) + '\n')
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh2')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh3')
    parser.add_argument('--packages', type=Path, default=ROOT / 'artifacts/metalsharp-update-20261102')
    parser.add_argument('--source', type=Path, default=ROOT / 'artifacts/mullion-build-source')
    parser.add_argument('--build', type=Path, default=ROOT / 'artifacts/mullion-build-arm64x')
    args = parser.parse_args()
    assemble(*(getattr(args, key).resolve() for key in ('base', 'output', 'packages', 'source', 'build')))
