"""Replace only VKD3D and its matched MoltenVK in a new FEX runtime.

Download and extract the two checksum-pinned archives in the packages folder
before running. Wine, FEX and the patched Mullion stack are preserved.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh4')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh5')
    parser.add_argument('--packages', type=Path, default=ROOT / 'artifacts/vkd3d-update-20261103')
    args = parser.parse_args()
    base, output, packages = [getattr(args, key).resolve() for key in ('base', 'output', 'packages')]
    if output.exists() or base == output:
        raise RuntimeError('Choose a new output; existing runtimes are preserved.')
    update = json.loads((ROOT / 'sources.lock.json').read_text())['metalsharp_vkd3d_update']
    marker = base / '.blockintosh-runtime.json'
    if sha(marker) != update['baseRuntimeMarkerSHA256']:
        raise RuntimeError('The base runtime marker differs from the pinned build 64 integration.')
    record = json.loads(marker.read_text())
    for relative, digest in {**record['graphicsSHA256'],
                             'lib/wine/aarch64-unix/winemac.so': record['driverSHA256'],
                             'lib/wine/aarch64-unix/ntdll.so': record['coreSHA256']}.items():
        if sha(base / relative) != digest:
            raise RuntimeError('Base component checksum mismatch: ' + relative)
    for item in update['downloads']:
        archive = packages / 'downloads' / item['name']
        if archive.stat().st_size != item['bytes'] or sha(archive) != item['sha256']:
            raise RuntimeError('Release archive checksum mismatch: ' + item['name'])
        folder = packages / item['name'].removesuffix('.tar.zst')
        for line in (folder / 'SHA256SUMS').read_text().splitlines():
            digest, name = line.split(None, 1)
            path = PurePosixPath(name.lstrip('*'))
            if path.is_absolute() or '..' in path.parts or sha(folder / path) != digest:
                raise RuntimeError('Extracted package checksum mismatch: ' + name)
    vkd3d = packages / ('vkd3d-proton-v' + update['version'] + '-arm64')
    molten = packages / ('moltenvk-v' + update['version'] + '-universal')
    for name in ('libMoltenVK.dylib', 'libmetalirconverter.dylib'):
        # Reuse the already-pinned Apple converter when its bytes are unchanged;
        # certificate-chain trust checks need not repeat for the identical file.
        if sha(molten / name) != sha(base / 'lib' / name):
            subprocess.run(['codesign', '--verify', '--strict', str(molten / name)], check=True)
    with tempfile.TemporaryDirectory(prefix='.vkd3d-update-', dir=output.parent) as temporary:
        stage = Path(temporary) / 'runtime'
        subprocess.run(['/bin/cp', '-cR', str(base), str(stage)], check=True)
        hashes = record['graphicsSHA256']

        def copy(source, relative):
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_symlink():
                target.unlink()
            shutil.copy2(source, target)
            hashes[relative] = sha(target)

        pe = 'lib/vkd3d-proton/x86_64-windows/'
        for name in ('d3d12.dll', 'd3d12core.dll', 'nvngx.dll', 'nvapi64.dll'):
            copy(vkd3d / 'aarch64-windows' / name, pe + name)
        for name in ('dxgi.dll', 'd3d11.dll', 'd3d10core.dll'):
            copy(vkd3d / 'x86_64-windows' / name, pe + name)
        for name in ('libMoltenVK.dylib', 'libmetalirconverter.dylib'):
            copy(molten / name, 'lib/' + name)
        manifest = json.loads((molten / 'MoltenVK_icd.json').read_text())
        manifest['ICD']['library_path'] = '../../../lib/libMoltenVK.dylib'
        relative = 'share/vulkan/icd.d/MoltenVK_icd.json'
        (stage / relative).write_text(json.dumps(manifest, indent=2) + '\n')
        hashes[relative] = sha(stage / relative)
        relative = 'lib/vkd3d-proton/VERSION'
        (stage / relative).write_text('VKD3D-Proton macOS ' + update['version'] + '\n')
        hashes[relative] = sha(stage / relative)
        for package in (vkd3d, molten):
            for path in package.iterdir():
                if path.name.startswith(('LICENSE', 'ACKNOWLEDGEMENTS')):
                    copy(path, 'share/licenses/blockintosh-graphics-update/' + package.name + '/' + path.name)
        for name in ('vkd3d.conf', 'dxvk.conf'):
            copy(vkd3d / name, 'share/blockintosh/vkd3d-' + update['version'] + '/' + name)
        record.update(integration='blockintosh5', vkd3dUpdate=update['id'], vkd3dVersion=update['version'],
                      vkd3dCommit=update['commit'])
        (stage / '.blockintosh-runtime.json').write_text(json.dumps(record, indent=2) + '\n')
        stage.rename(output)
    print(output)


if __name__ == '__main__':
    main()
