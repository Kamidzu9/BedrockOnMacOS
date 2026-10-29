"""Pinned GPTK 2.0 evaluation payload for explicit isolated Rosetta diagnostics."""
import hashlib
import json
from pathlib import Path

from launcher_paths import ROOT


def plan(directory, *, d3d11_only=False):
    directory = Path(directory).resolve()
    record = json.loads((ROOT / 'sources.lock.json').read_text())['gptk2_experiment']
    for relative, digest in record['files'].items():
        path = directory / relative
        if (not path.resolve().is_relative_to(directory) or path.is_symlink() or
                not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise RuntimeError('The matched GPTK 2.0 experimental payload is missing or changed: ' + relative)
    for relative, target in record['links'].items():
        path = directory / relative
        # The archive retains a Headers link without shipping development
        # headers. All executable/resource targets are separately hash-pinned.
        if (not path.is_symlink() or str(path.readlink()) != target or
                not path.resolve().is_relative_to(directory)):
            raise RuntimeError('The GPTK 2.0 bridge link is missing or changed: ' + relative)
    # GPTK 2 implements D3D12 directly. Never mix Wine/GPTK 4's split core
    # into this older renderer. No Metal 4 or newer-generation DXR settings.
    overrides = ['d3d11,dxgi=b', 'd3d12,d3d12core=d'] if d3d11_only else [
        'd3d11,d3d12,dxgi=b', 'd3d12core=d']
    return {'id': 'd3dmetal', 'available': True, 'experimental': True,
            'description': 'GPTK 2.0 · isolated Rosetta experiment · ' + ('D3D11 only' if d3d11_only else 'D3D11/12'),
            'components': [str(directory / 'wine')], 'overrides': overrides,
            'environment': {'CX_ACTIVE_GRAPHICS_BACKEND': 'd3dmetal',
                            'WINEDLLPATH_PREPEND': str(directory / 'wine'),
                            'WINE_GPTK_LIBD3DSHARED_PATH': str(directory / 'external/libd3dshared.dylib'),
                            'BOM_EXPERIMENTAL_GPTK2_RUNTIME': str(directory)},
            'native': {}, 'missing': []}
