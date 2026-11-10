"""Native pack tuning: fog distance, MER emissivity and roughness, from backups.

Implements Minecraft's pack format directly. No Windows Store app or Python
imaging dependency is required. Reads every non-interlaced PNG a MER texture comes as: indexed and grayscale at 1, 2,
4 or 8 bits, grayscale with alpha, and RGB and RGBA at 8 or 16 bits; writes 8-bit RGBA. An interlaced texture is left
as it is (UnsupportedTexture), so one odd file does not stop a pack from being tuned.
"""
import json
from pathlib import Path
import struct
import zlib


class UnsupportedTexture(RuntimeError):
    """A MER texture in a PNG layout the tuner does not read (interlaced, or past 16 megapixels): left untuned."""


# samples per pixel for each PNG colour type, and the bit depths it allows
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
DEPTHS = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}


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
    if color not in CHANNELS or depth not in DEPTHS[color] or compression or filtering or not width or not height:
        raise RuntimeError('The MER texture is not a valid PNG.')
    if interlace or width * height > 16777216:
        raise UnsupportedTexture('Interlaced or larger than 16 megapixels.')
    samples = CHANNELS[color]
    bits = samples * depth
    stride = (width * bits + 7) // 8
    # the filters' "previous pixel" is a whole pixel back, or one byte for pixels smaller than a byte
    channels = max(1, bits // 8)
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
        if depth < 8:
            # packed samples, most significant bits first
            mask, per_byte = (1 << depth) - 1, 8 // depth
            values = [(row[x // per_byte] >> (8 - depth * (x % per_byte + 1))) & mask for x in range(width)]
        elif depth == 16:
            values = [(row[i * 2] << 8) | row[i * 2 + 1] for i in range(width * samples)]
        else:
            values = list(row)
        top = (1 << depth) - 1
        def byte(value):
            return value if depth == 8 else value >> 8 if depth == 16 else value * 255 // top
        for x in range(width):
            pixel = values[x * samples:(x + 1) * samples]
            if color == 3:
                index = pixel[0]
                rgb = palette[index * 3:index * 3 + 3]
                if len(rgb) != 3:
                    raise RuntimeError('Invalid MER texture palette.')
                r, g, b = rgb
                alpha = transparency[index] if index < len(transparency) else 255
            elif color in (0, 4):
                r = g = b = byte(pixel[0])
                alpha = byte(pixel[1]) if color == 4 else 255
                if color == 0 and len(transparency) == 2 and pixel[0] == struct.unpack('>H', transparency)[0]:
                    alpha = 0
            else:
                r, g, b = (byte(v) for v in pixel[:3])
                alpha = byte(pixel[3]) if color == 6 else 255
                if color == 2 and len(transparency) == 6 and tuple(pixel[:3]) == struct.unpack('>HHH', transparency):
                    alpha = 0
            output.extend((r, min(255, round(g * emissivity)), min(255, round(b * roughness)), alpha))
    def chunk(kind, content):
        return struct.pack('>I', len(content)) + kind + content + struct.pack('>I', zlib.crc32(kind + content))
    return (data[:8] + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(bytes(output))) + chunk(b'IEND', b''))


def tuned_files(pack, originals, fog, emissivity, roughness):
    from launcher_enhancements import local
    pack, originals = Path(pack), Path(originals)
    updates, skipped = {}, []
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
                        try:
                            updates[candidate.relative_to(pack).as_posix()] = tune_png(original(candidate), emissivity, roughness)
                        except UnsupportedTexture:
                            skipped.append(candidate.relative_to(pack).as_posix())
                        break
        elif relative.startswith('fogs/'):
            document = json.loads(original(path))
            fog_values(document)
            updates[relative] = json.dumps(document, indent=2).encode()
    if skipped:
        print(f'Left {len(skipped)} MER texture(s) untuned (interlaced or over 16 megapixels), e.g. {skipped[0]}.', flush=True)
    return updates
