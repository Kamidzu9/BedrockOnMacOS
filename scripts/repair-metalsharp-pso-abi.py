"""Version-pinned diagnostic correction for MetalSharp v1.0's legacy PSO ABI.

The public legacy D3D12_GRAPHICS_PIPELINE_STATE_DESC has five shader bytecodes.
This release reads seven, interpreting stream-output/blend bytes as MS/AS and
shifting every subsequent field by 32 bytes. Correct only that converter in a
new bundle; retain the internal mesh-capable state layout and all feature checks.
This is an experimental binary repair, not a production runtime installer.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess

CORE_SHA256 = '78ab917a20dbc050ba3d0def8c0241e53c90ded0a036462955108e0ef78022a8'
START, END = 0x180086120, 0x180086368


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    source = args.source.resolve()
    core = source / 'd3d12core.dll'
    data = bytearray(core.read_bytes())
    if hashlib.sha256(data).hexdigest() != CORE_SHA256:
        raise SystemExit('Core does not match the verified MetalSharp v1.0 release.')
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    sections, optional_size = struct.unpack_from('<H', data, pe + 6)[0], struct.unpack_from('<H', data, pe + 20)[0]
    image_base = struct.unpack_from('<Q', data, pe + 24 + 24)[0]

    def offset(address):
        rva = address - image_base
        for i in range(sections):
            section = pe + 24 + optional_size + i * 40
            size, start, raw_size, raw = struct.unpack_from('<IIII', data, section + 8)
            if start <= rva < start + min(size, raw_size):
                return raw + rva - start
        raise ValueError('Address outside a file-backed section')

    disassembly = subprocess.check_output(['x86_64-w64-mingw32-objdump', '-d',
        '--insn-width=16', f'--start-address={START}', f'--stop-address={END}', str(core)], text=True)
    changes = []
    for line in disassembly.splitlines():
        instruction = re.match(r'\s*([0-9a-f]+):\s+((?:[0-9a-f]{2}\s+)+)\s*(.*)', line)
        if not instruction:
            continue
        address = int(instruction[1], 16)
        old = bytes.fromhex(instruction[2])
        assembly = instruction[3]
        new = old
        if address in (0x180086167, 0x18008616f):
            expected = bytes.fromhex('0f104758' if address == 0x180086167 else '0f104768')
            if old != expected:
                raise ValueError('Unexpected MS/AS load instruction')
            new = bytes.fromhex('0f57c090')  # xorps xmm0,xmm0; nop
        else:
            memory = re.search(r'0x([0-9a-f]+)\(%rdi\)', assembly)
            if memory and int(memory[1], 16) >= 0x78:
                displacement = int(memory[1], 16)
                # The sole disp8 instruction is the StreamOutput load at +0x78.
                width = 1 if address == 0x180086177 else 4
                before = displacement.to_bytes(width, 'little')
                after = (displacement - 32).to_bytes(width, 'little')
                if old.count(before) != 1:
                    raise ValueError('Ambiguous instruction displacement')
                new = old.replace(before, after)
        if new != old:
            file_offset = offset(address)
            if data[file_offset:file_offset + len(old)] != old:
                raise ValueError('Disassembly does not match input bytes')
            data[file_offset:file_offset + len(old)] = new
            changes.append({'address': hex(address), 'old': old.hex(), 'new': new.hex(), 'instruction': assembly})
    if len(changes) != 34:
        raise SystemExit(f'Unexpected patch count: {len(changes)}; no bundle written.')
    output = args.output.resolve()
    if output == source or source in output.parents:
        raise SystemExit('Output must be outside the source bundle.')
    if output.exists():
        raise SystemExit('Output must be a new directory; original bundles are never overwritten.')
    shutil.copytree(source, output)
    # The PE checksum no longer describes the derived image.
    struct.pack_into('<I', data, pe + 24 + 64, 0)
    (output / 'd3d12core.dll').write_bytes(data)
    (output / 'SHA256SUMS').rename(output / 'UPSTREAM-SHA256SUMS')
    report = {'originalCoreSha256': CORE_SHA256, 'derivedCoreSha256': hashlib.sha256(data).hexdigest(),
              'scope': 'Legacy graphics PSO descriptor conversion only', 'changes': changes}
    (output / 'abi-repair.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({key: value for key, value in report.items() if key != 'changes'}, indent=2))


if __name__ == '__main__':
    main()
