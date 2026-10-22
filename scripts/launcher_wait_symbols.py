"""Resolve bounded caller candidates only against verified bundled function maps."""
from bisect import bisect_right
from functools import lru_cache
import hashlib
import json
from launcher_paths import ROOT, ENGINE, engine_root


@lru_cache(maxsize=1)
def maps():
    try:
        records = json.loads((ROOT / 'artifacts/diagnostic-wait-symbols.json').read_text())
        return {name: row for name, row in records.items() if name in ('ws2_32.dll', 'kernelbase.dll', 'ntdll.dll')
                and hashlib.sha256((engine_root(ENGINE) / 'lib/wine/x86_64-windows' / name).read_bytes()).hexdigest() == row['sha256']}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def resolve(candidate, module, records=None):
    record = (maps() if records is None else records).get(module['name'].lower())
    if not record or any(module.get(key) != record.get(key) for key in ('image_timestamp', 'image_checksum', 'size')):
        return
    rva = int(candidate['rva'], 16)
    rows = record['ranges']
    if '_starts' not in record:
        record['_starts'] = [row['start'] for row in rows]
    index = bisect_right(record['_starts'], rva) - 1
    if index >= 0 and rva < rows[index]['end']:
        candidate.update(functions=rows[index]['functions'], function_offset=rva - rows[index]['start'],
                         symbol_binary_sha256=record['sha256'], symbol_source=record['source'])
