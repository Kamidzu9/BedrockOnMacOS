"""Verify the upstream-pinned Windows GDK threading delegate."""
import hashlib
import json
from pathlib import Path
import os
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent.parent
DESTINATION = ROOT / 'artifacts/gdk-runtime/xgameruntime.dll.threading'


def spec():
    return json.loads((ROOT / 'sources.lock.json').read_text())['runtime_downloads']['gdk_proton_10_32']


def verify_delegate(path=DESTINATION):
    path = Path(path)
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != spec()['threading_sha256']:
        raise RuntimeError('Xbox threading runtime is missing or changed. Run scripts/prepare-threading.py with the pinned archive.')
    return path


def prepare_delegate(archive, destination=DESTINATION):
    archive, destination = Path(archive), Path(destination)
    pinned = spec()
    if archive.stat().st_size != pinned['bytes']:
        raise RuntimeError('GDK-Proton archive size mismatch.')
    with archive.open('rb') as source:
        if hashlib.file_digest(source, 'sha256').hexdigest() != pinned['sha256']:
            raise RuntimeError('GDK-Proton archive checksum mismatch.')
    # Read only the named regular file; never unpack a Linux engine or tar paths.
    with tarfile.open(archive, 'r:gz') as source:
        member = source.getmember(pinned['threading_member'])
        if not member.isfile() or not 0 < member.size <= 8 * 1024 * 1024:
            raise RuntimeError('Invalid GDK threading archive member.')
        payload = source.extractfile(member).read()
    if not payload.startswith(b'MZ') or hashlib.sha256(payload).hexdigest() != pinned['threading_sha256']:
        raise RuntimeError('GDK threading DLL checksum mismatch.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.threading-', dir=destination.parent)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, destination)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)
    return destination
