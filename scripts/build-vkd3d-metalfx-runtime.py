"""Enable the existing automatic input-scale driver for the VKD3D 5.0 lane."""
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
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'artifacts/metalsharp-4-source/src/wine')
    parser.add_argument('--build', type=Path, default=ROOT / 'artifacts/metalsharp-driver-build')
    parser.add_argument('--base', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh5')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh6')
    args = parser.parse_args()
    source, build, base, output = [getattr(args, key).resolve() for key in ('source', 'build', 'base', 'output')]
    if output.exists() or output == base:
        raise RuntimeError('Choose a new output; existing runtimes are preserved.')
    lock = json.loads((ROOT / 'sources.lock.json').read_text())
    expected, scaling = lock['metalsharp_blockintosh'], lock['metalsharp_vkd3d_metalfx']
    marker = base / '.blockintosh-runtime.json'
    if sha(marker) != scaling['baseRuntimeMarkerSHA256']:
        raise RuntimeError('Base runtime marker does not match build 65.')
    record = json.loads(marker.read_text())
    for name, digest in {**record['graphicsSHA256'],
                         'lib/wine/aarch64-unix/winemac.so': record['driverSHA256'],
                         'lib/wine/aarch64-unix/ntdll.so': record['coreSHA256']}.items():
        if sha(base / name) != digest:
            raise RuntimeError('Base runtime component changed: ' + name)
    patches = [ROOT / expected['patch'], ROOT / expected['loaderPatch'],
               ROOT / lock['metalsharp_input_scaling']['patch'], ROOT / scaling['patch']]
    if sha(patches[-1]) != scaling['patchSHA256']:
        raise RuntimeError('VKD3D input-scale patch checksum mismatch.')
    if subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip() != expected['wineCommit']:
        raise RuntimeError('Wine source commit mismatch.')
    paths = {name for patch in patches for name in re.findall(r'^--- a/(.+)$', patch.read_text(), re.M)}
    with tempfile.TemporaryDirectory(prefix='vkd3d-metalfx-source-') as temporary:
        tree = Path(temporary)
        for name in paths:
            path = tree / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=source))
        for patch in patches:
            subprocess.run(['git', 'apply', str(patch)], cwd=tree, check=True)
        changed = set(subprocess.check_output(['git', 'diff', '--name-only'], cwd=source, text=True).splitlines())
        if changed != paths or any((tree / name).read_bytes() != (source / name).read_bytes() for name in paths):
            raise RuntimeError('Wine source differs from the approved patches.')
    subprocess.run(['make', '-j6', 'CC=/usr/bin/clang -arch arm64', 'dlls/winemac.drv/winemac.so'],
                   cwd=build, env=dict(os.environ, MACOSX_DEPLOYMENT_TARGET='15.0'), check=True)
    with tempfile.TemporaryDirectory(prefix='.vkd3d-metalfx-', dir=output.parent) as temporary:
        stage = Path(temporary) / 'runtime'
        subprocess.run(['/bin/cp', '-cR', str(base), str(stage)], check=True)
        driver = stage / 'lib/wine/aarch64-unix/winemac.so'
        shutil.copy2(build / 'dlls/winemac.drv/winemac.so', driver)
        subprocess.run(['codesign', '--force', '--sign', '-', str(driver)], check=True)
        subprocess.run(['codesign', '--verify', '--strict', str(driver)], check=True)
        record.update(integration='blockintosh6', driverSHA256=sha(driver),
                      vkd3dInputScalePatchSHA256=scaling['patchSHA256'])
        (stage / '.blockintosh-runtime.json').write_text(json.dumps(record, indent=2) + '\n')
        stage.rename(output)
    print(output)


if __name__ == '__main__':
    main()
