#!/usr/bin/env python3
"""Build the AMD64 hook import proxy for the checksum-pinned Arke 0.1.0 DLL."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from launcher_arke_bridge import ARKE_010_SHA256, HOOK, HOOK_EX, UNHOOK, PROXY, imports

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--toolchain', type=Path, required=True)
    parser.add_argument('--arke', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    data = args.arke.read_bytes()
    if hashlib.sha256(data).hexdigest() != ARKE_010_SHA256:
        raise RuntimeError('Expected the pinned Arke 0.1.0 binary.')
    symbols = next(symbols for name, _, symbols in imports(data) if name.casefold() == 'levilamina.dll')
    if any(symbol.startswith('#') for symbol in symbols):
        raise RuntimeError('Ordinal LeviLamina imports are unsupported.')
    wrappers = {HOOK: 'bom_hook', HOOK_EX: 'bom_hook_ex', UNHOOK: 'bom_unhook'}
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    definition = out / 'levi-forwarders.def'
    definition.write_text('LIBRARY ' + PROXY + '\nEXPORTS\n' + '\n'.join(
        '    "' + symbol + '"=' + (wrappers[symbol] if symbol in wrappers else '"LeviLamina.' + symbol + '"')
        for symbol in symbols) + '\n')
    subprocess.run([str(args.toolchain.resolve() / 'x86_64-w64-mingw32-clang'),
                    '-O2', '-Wall', '-Wextra', '-Werror', '-shared',
                    str(ROOT / 'native/arke_bridge/levi_hook_bridge.c'), str(definition),
                    '-o', str(out / PROXY)], check=True)
    exports = subprocess.check_output([str(args.toolchain.resolve() / 'llvm-readobj'),
                                       '--coff-exports', str(out / PROXY)], text=True)
    if any('Name: ' + symbol + '\n' not in exports for symbol in symbols):
        raise RuntimeError('Missing Arke proxy exports.')
    record = {'enabled': True, 'version': 1, 'arkeVersion': '0.1.0',
              'arkeSHA256': ARKE_010_SHA256, 'proxySHA256': hashlib.sha256((out / PROXY).read_bytes()).hexdigest(),
              'importsForwarded': len(symbols) - len(wrappers), 'hooksIntercepted': len(wrappers),
              'validation': 'Build/static checks only; Wine and Arke runtime testing pending.'}
    record['sourceSHA256'] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                             for p in (ROOT / 'native/arke_bridge').glob('*') if p.is_file()}
    (out / 'arke-bridge-debug.json').write_text(json.dumps(record, indent=2) + '\n')
    print('Built Arke client hook proxy:', out / PROXY)


if __name__ == '__main__':
    main()
