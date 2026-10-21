"""Prevent a metadata refresh from presenting old executable code as a new build."""
import hashlib
import json
from pathlib import Path


def inputs(root):
    root = Path(root)
    paths = [root / 'sources.lock.json']
    for name in ('native', 'scripts', 'patches'):
        paths.extend(p for p in (root / name).rglob('*')
                     if p.is_file() and not any(part.startswith('.') or part == '__pycache__'
                                               for part in p.relative_to(root).parts))
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths)}


def require_current(app, root):
    record = Path(app) / 'Contents/Resources/build-input-sha256.json'
    try:
        saved = json.loads(record.read_text())
    except (OSError, ValueError):
        raise RuntimeError('This app has no build provenance. Run a full build before refreshing metadata.') from None
    if saved != inputs(root):
        raise RuntimeError('Executable build inputs changed. --metadata-only cannot update code or runtime; run a full build.')
