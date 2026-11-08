"""Transfer Xodus's anonymous images to named files on its verified RAM disk."""
import os
from pathlib import Path
import shutil
import stat


def transfer_image(fd, destination, ram):
    """Copy first, then release anonymous RAM storage inherited from Xodus.

    Xodus keeps its descriptors alive until the handoff exits, but never reads
    them again. Closing our duplicate alone cannot free that storage. Reclaim
    only unlinked regular files on the already verified RAM volume; named game
    files and descriptors from any other volume are never changed.
    """
    destination = Path(destination)
    original = os.fstat(fd)
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(os.dup(fd), 'rb') as source, os.fdopen(descriptor, 'wb') as target:
        source.seek(0)
        shutil.copyfileobj(source, target, length=4 * 1024 * 1024)
    if destination.stat().st_size != original.st_size:
        raise RuntimeError('Incomplete licensed image transfer to the RAM disk.')
    if (stat.S_ISREG(original.st_mode) and original.st_nlink == 0
            and original.st_dev == Path(ram).stat().st_dev):
        os.ftruncate(fd, 0)

