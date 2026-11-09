#!/usr/bin/env python3
"""Build a mixed-ABI virtual-method hook fixture with LLVM-MinGW and MinHook 1.3.4."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--toolchain', type=Path, required=True, help='LLVM-MinGW bin directory with ARM64EC/ARM64X support')
    parser.add_argument('--minhook', type=Path, required=True, help='Unmodified MinHook v1.3.4 source directory')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    cc, mh, out = (p.resolve() for p in (args.toolchain, args.minhook, args.output))
    pins = json.loads((ROOT / 'docs/arke-arm64ec/minhook-1.3.4-sha256.json').read_text())
    for name, digest in pins.items():
        source = (mh / name).read_bytes().replace(b'\r\n', b'\n').rstrip() + b'\n'
        if hashlib.sha256(source).hexdigest() != digest:
            raise RuntimeError('MinHook 1.3.4 source checksum mismatch: ' + name)
    out.mkdir(parents=True, exist_ok=True)
    target, probe = out / 'arm64ec_hook_target.dll', out / 'arm64ec_hook_probe.exe'
    subprocess.run([str(cc / 'arm64ec-w64-mingw32-clang++'), '-O2', '-marm64x', '-Werror', '-fno-rtti', '-fno-exceptions', '-shared',
                    str(ROOT / 'tests/arm64ec_hook_target.cpp'), '-o', str(target)], check=True)
    subprocess.run([str(cc / 'x86_64-w64-mingw32-clang'), '-O2', '-Wall', '-Wextra', '-Wno-cast-function-type',
                    '-I' + str(mh / 'include'), str(ROOT / 'tests/arm64ec_hook_probe.c'),
                    *[str(mh / p) for p in ('src/buffer.c', 'src/hook.c', 'src/trampoline.c', 'src/hde/hde64.c')],
                    '-o', str(probe)], check=True)
    symbols = subprocess.check_output([str(cc / 'llvm-nm'), '-C', str(target)], text=True)
    patched = 'EXP+#_ZN12PatchableApi4call' in symbols
    ordinary = 'EXP+#_ZN11OrdinaryApi4call' in symbols
    if not patched or ordinary:
        raise RuntimeError('The compiler did not emit the intended ordinary/patched virtual-method comparison.')
    assembly = out / 'fixture-arm64ec.s'
    subprocess.run([str(cc / 'arm64ec-w64-mingw32-clang++'), '-O2', '-S',
                    str(ROOT / 'tests/arm64ec_hook_target.cpp'), '-o', str(assembly)], check=True)
    asm = assembly.read_text()
    if ('\t.xword\t"#_ZN11OrdinaryApi4callEydydyy"' not in asm or
            '\t.xword\t_ZN12PatchableApi4callEydydyy' not in asm or
            '_ZN12PatchableApi4callEydydyy = "EXP+#_ZN12PatchableApi4callEydydyy"' not in asm):
        raise RuntimeError('The virtual table does not reference the expected x64 fast-forward entry.')
    report = {'scope': 'Build/static validation only; run probe-arm64ec-hooks.py for runtime validation.',
              'hybridPatchableVirtualMethodHasX64FFS': patched, 'ordinaryVirtualMethodHasX64FFS': ordinary,
              'hybridPatchableVTableReferencesX64FFS': True,
              'minhookVersion': '1.3.4', 'minhookSourceVerified': True,
              'sourceSHA256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in
                               ('tests/arm64ec_hook_probe.c', 'tests/arm64ec_hook_target.cpp', 'native/arke_bridge/x64_entry.h')},
              'binaries': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (target, probe)}}
    (out / 'build-validation.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Built AMD64 hook probe and ARM64X fixture; compiler-generated x64 FFS verified.')


if __name__ == '__main__':
    main()
