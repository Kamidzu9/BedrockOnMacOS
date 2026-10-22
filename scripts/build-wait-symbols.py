#!/usr/bin/env python3
"""Small function-range maps from the exact diagnostic Wine PE binaries."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess


def build(binary):
    data = binary.read_bytes()
    pe = struct.unpack_from('<I', data, 60)[0]
    count, timestamp = struct.unpack_from('<HI', data, pe + 6)
    optional = pe + 24
    optional_size = struct.unpack_from('<H', data, pe + 20)[0]
    image_base = struct.unpack_from('<Q', data, optional + 24)[0]
    size, checksum = struct.unpack_from('<I', data, optional + 56)[0], struct.unpack_from('<I', data, optional + 64)[0]
    sections = [struct.unpack_from('<IIII', data, optional + optional_size + i * 40 + 8) for i in range(count)]

    def offset(rva):
        for virtual_size, address, raw_size, raw in sections:
            if address <= rva < address + max(virtual_size, raw_size):
                return raw + rva - address
        raise ValueError('Unmapped PE RVA')

    symbols = {}
    text = subprocess.check_output(['x86_64-w64-mingw32-nm', '-n', '--defined-only', str(binary)], text=True)
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] in ('t', 'T') and not parts[2].startswith('.'):
            symbols.setdefault(int(parts[0], 16) - image_base, []).append(parts[2])
    rva, length = struct.unpack_from('<II', data, optional + 112 + 3 * 8)
    ranges = []
    for i in range(length // 12):
        start, end, _ = struct.unpack_from('<III', data, offset(rva) + i * 12)
        if start in symbols and start < end:
            ranges.append({'start': start, 'end': end, 'functions': symbols[start]})
    return {'sha256': hashlib.sha256(data).hexdigest(), 'image_timestamp': timestamp,
            'image_checksum': checksum, 'size': size, 'ranges': sorted(ranges, key=lambda row: row['start']),
            'source': 'Exact PE exception-function ranges and COFF symbols; no nearest-export guesses or private PDB names.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = {name: build(args.runtime / 'lib/wine/x86_64-windows' / name)
              for name in ('ws2_32.dll', 'kernelbase.dll', 'ntdll.dll')}
    args.output.write_text(json.dumps(result, separators=(',', ':')) + '\n')
    print({name: len(row['ranges']) for name, row in result.items()})
