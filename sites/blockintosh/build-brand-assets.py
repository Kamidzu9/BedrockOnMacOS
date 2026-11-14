"""Resize the exact supplied app icon for browsers; preserve its artwork/colors."""
from pathlib import Path
import struct
import subprocess

DIST = Path(__file__).resolve().parent / 'dist'
ASSETS = DIST / 'assets'
source = ASSETS / 'blockintosh-icon.png'
sizes = (16, 32, 48)
for size in (*sizes, 180):
    destination = ASSETS / ('apple-touch-icon.png' if size == 180 else f'favicon-{size}.png')
    subprocess.run(['sips', '-z', str(size), str(size), str(source), '--out', str(destination)],
                   check=True, stdout=subprocess.DEVNULL)

offset = 6 + 16 * len(sizes)
directory, payload = bytearray(), bytearray()
for size in sizes:
    image = (ASSETS / f'favicon-{size}.png').read_bytes()
    bits = 32 if image[25] == 6 else 24
    directory.extend(struct.pack('<BBBBHHII', size, size, 0, 0, 1, bits, len(image), offset))
    payload.extend(image)
    offset += len(image)
(DIST / 'favicon.ico').write_bytes(struct.pack('<HHH', 0, 1, len(sizes)) + directory + payload)
print('Built browser icons from the exact supplied blockintosh-icon.png.')
