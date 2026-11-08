"""Native pack tuning: fog distance, MER emissivity and roughness, from backups.

Implements Minecraft's pack format directly. No Windows Store app or Python
imaging dependency is required. Supports non-interlaced 8-bit RGB/RGBA/PNG8 MERs.
"""
import json
from pathlib import Path
import struct
import zlib


def tune_png(data, emissivity, roughness):
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise RuntimeError('The MER texture is not a PNG.')
    offset, compressed, palette, transparency = 8, bytearray(), b'', b''
    width = height = depth = color = compression = filtering = interlace = None
    while offset + 12 <= len(data):
        length = struct.unpack_from('>I', data, offset)[0]
        kind = data[offset + 4:offset + 8]
        chunk = data[offset + 8:offset + 8 + length]
        if len(chunk) != length:
            raise RuntimeError('The MER texture is truncated.')
        if kind == b'IHDR':
            width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', chunk)
        elif kind == b'IDAT':
            compressed.extend(chunk)
        elif kind == b'PLTE':
            palette = chunk
        elif kind == b'tRNS':
            transparency = chunk
        offset += length + 12
    if depth != 8 or color not in (2, 3, 6) or interlace or compression or filtering or not width or not height or width * height > 16777216:
        raise RuntimeError('MER tuning supports non-interlaced 8-bit RGB, RGBA and indexed PNG textures up to 16 megapixels.')
    channels = {2: 3, 3: 1, 6: 4}[color]
    stride = width * channels
    decoder = zlib.decompressobj()
    raw = decoder.decompress(bytes(compressed), (stride + 1) * height + 1)
    if len(raw) != (stride + 1) * height or not decoder.eof:
        raise RuntimeError('Invalid MER texture data length.')
    previous = bytearray(stride)
    output = bytearray()
    for y in range(height):
        kind = raw[y * (stride + 1)]
        row = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if kind > 4:
            raise RuntimeError('Unknown PNG row filter.')
        for x in range(stride):
            a = row[x - channels] if x >= channels else 0
            b = previous[x]
            c = previous[x - channels] if x >= channels else 0
            if kind == 1:
                predict = a
            elif kind == 2:
                predict = b
            elif kind == 3:
                predict = (a + b) // 2
            elif kind == 4:
                p = a + b - c
                candidates = (abs(p - a), abs(p - b), abs(p - c))
                predict = (a, b, c)[candidates.index(min(candidates))]
            else:
                predict = 0
            row[x] = (row[x] + predict) & 255
        previous = row
        output.append(0)
        for x in range(width):
            if color == 3:
                index = row[x]
                rgb = palette[index * 3:index * 3 + 3]
                if len(rgb) != 3:
                    raise RuntimeError('Invalid MER texture palette.')
                r, g, b = rgb
                alpha = transparency[index] if index < len(transparency) else 255
            else:
                r, g, b = row[x * channels:x * channels + 3]
                alpha = row[x * channels + 3] if channels == 4 else 255
                if color == 2 and len(transparency) == 6 and (r, g, b) == struct.unpack('>HHH', transparency):
                    alpha = 0
            output.extend((r, min(255, round(g * emissivity)), min(255, round(b * roughness)), alpha))
    def chunk(kind, content):
        return struct.pack('>I', len(content)) + kind + content + struct.pack('>I', zlib.crc32(kind + content))
    return (data[:8] + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(bytes(output))) + chunk(b'IEND', b''))


def tuned_files(pack, originals, fog, emissivity, roughness):
    from launcher_enhancements import local
    pack, originals = Path(pack), Path(originals)
    updates = {}
    def original(path):
        name = path.relative_to(pack).as_posix()
        backup = local(originals, name)
        return backup.read_bytes() if backup.is_file() else local(pack, name).read_bytes()
    def fog_values(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ('fog_start', 'fog_end') and isinstance(child, (int, float)):
                    value[key] = child * fog
                else:
                    fog_values(child)
        elif isinstance(value, list):
            for child in value:
                fog_values(child)
    for path in pack.rglob('*.json'):
        relative = path.relative_to(pack).as_posix()
        if path.name.endswith('.texture_set.json'):
            document = json.loads(original(path))
            texture = document.get('minecraft:texture_set', {})
            mer = texture.get('metalness_emissive_roughness')
            if isinstance(mer, list) and len(mer) == 3 and all(isinstance(x, (int, float)) for x in mer):
                texture['metalness_emissive_roughness'] = [mer[0], min(255, round(mer[1] * emissivity)), min(255, round(mer[2] * roughness))]
                updates[relative] = json.dumps(document, indent=2).encode()
            elif isinstance(mer, str):
                name = mer if mer.endswith('.png') else mer + '.png'
                candidates = [path.parent / name, pack / name]
                for candidate in candidates:
                    # Validate the reference before touching the texture.
                    candidate = local(pack, candidate.relative_to(pack).as_posix())
                    if candidate.is_file():
                        updates[candidate.relative_to(pack).as_posix()] = tune_png(original(candidate), emissivity, roughness)
                        break
        elif relative.startswith('fogs/'):
            document = json.loads(original(path))
            fog_values(document)
            updates[relative] = json.dumps(document, indent=2).encode()
    return updates
