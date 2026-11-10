from pathlib import Path
import struct
import sys
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import launcher_rtx_tuner as tuner


class LowBitPNGTests(unittest.TestCase):
    """MER textures as packs ship them: indexed at 1, 2 and 4 bits, grayscale, 16-bit RGB."""
    @staticmethod
    def png(width, height, depth, color, rows, palette=b''):
        def chunk(kind, content):
            return struct.pack('>I', len(content)) + kind + content + struct.pack('>I', zlib.crc32(kind + content))
        raw = b''.join(b'\x00' + row for row in rows)
        data = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, depth, color, 0, 0, 0))
        if palette:
            data += chunk(b'PLTE', palette)
        return data + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')

    @staticmethod
    def rgba(data):
        width, height = struct.unpack('>II', data[16:24])
        offset, idat = 8, b''
        while offset < len(data):
            length = struct.unpack_from('>I', data, offset)[0]
            if data[offset + 4:offset + 8] == b'IDAT':
                idat += data[offset + 8:offset + 8 + length]
            offset += length + 12
        raw = zlib.decompress(idat)
        return [tuple(raw[y * (width * 4 + 1) + 1 + x * 4:y * (width * 4 + 1) + 1 + x * 4 + 4])
                for y in range(height) for x in range(width)]

    def test_indexed_low_bit_depths_keep_their_palette_colours(self):
        palette = bytes([10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 110, 120])
        for depth, row in ((4, bytes([0x01, 0x23])), (2, bytes([0b00011011])), (1, bytes([0b01100000]))):
            with self.subTest(depth=depth):
                width = 4 if depth != 1 else 3
                indices = [0, 1, 2, 3] if depth != 1 else [0, 1, 1]
                out = self.rgba(tuner.tune_png(self.png(width, 1, depth, 3, [row], palette), 2.0, 0.5))
                expected = [(palette[i * 3], min(255, palette[i * 3 + 1] * 2), round(palette[i * 3 + 2] * 0.5), 255) for i in indices]
                self.assertEqual(out, expected)

    def test_grayscale_and_sixteen_bit_rgb(self):
        out = self.rgba(tuner.tune_png(self.png(2, 1, 8, 0, [bytes([100, 200])]), 1.0, 1.0))
        self.assertEqual(out, [(100, 100, 100, 255), (200, 200, 200, 255)])
        out = self.rgba(tuner.tune_png(self.png(1, 1, 16, 2, [bytes([0x12, 0x34, 0x40, 0x00, 0x80, 0xff])]), 2.0, 1.0))
        self.assertEqual(out, [(0x12, 0x80, 0x80, 255)])

    def test_interlaced_textures_are_left_alone(self):
        data = bytearray(self.png(1, 1, 8, 2, [bytes([1, 2, 3])]))
        data[28] = 1  # interlace method
        with self.assertRaises(tuner.UnsupportedTexture):
            tuner.tune_png(bytes(data), 1.0, 1.0)
