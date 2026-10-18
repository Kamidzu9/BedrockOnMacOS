"""Compile Icon Composer artwork, or reuse an explicitly pinned local cache."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


def source_hash(source):
    source = Path(source)
    if not source.is_dir() or not (source / 'icon.json').is_file():
        raise RuntimeError('Icon Composer source is missing: ' + str(source))
    digest = hashlib.sha256()
    for path in sorted(source.rglob('*')):
        if path.is_file():
            digest.update(path.relative_to(source).as_posix().encode() + b'\0')
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def compile_icon(source, destination, name, metadata, *, env=None):
    environment = os.environ if env is None else env
    cache = environment.get('BOM_COMPILED_ICON_CACHE')
    destination, metadata = Path(destination), Path(metadata)
    if cache:
        cached = Path(cache) / name
        record = json.loads((cached / 'manifest.json').read_text())
        if record['sourceSHA256'] != source_hash(source):
            raise RuntimeError('Cached artwork does not match the current icon source: ' + name)
        files = {name + '.icns': destination / (name + '.icns'),
                 'Assets.car': destination / 'Assets.car', 'app-icon-info.plist': metadata}
        for relative in files:
            path = cached / relative
            if (not path.is_file() or
                    hashlib.sha256(path.read_bytes()).hexdigest() != record['sha256'].get(relative)):
                raise RuntimeError('Cached artwork is missing or changed: ' + str(path))
        for relative, target in files.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cached / relative, target)
        print('Reused source-matched compiled artwork: ' + name, flush=True)
    else:
        subprocess.run(['xcrun', 'actool', str(source), '--compile', str(destination),
                        '--platform', 'macosx', '--minimum-deployment-target', '14.0',
                        '--app-icon', name, '--output-partial-info-plist', str(metadata)],
                       env=environment, check=True)
    if not all(path.is_file() for path in (destination / (name + '.icns'), destination / 'Assets.car', metadata)):
        raise RuntimeError('Icon compilation did not produce the required assets: ' + name)
