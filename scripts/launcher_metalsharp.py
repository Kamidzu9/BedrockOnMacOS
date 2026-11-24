"""Pinned Blockintosh Wine runtimes and their matching game hosts."""
import platform
import hashlib
import json
from pathlib import Path

from launcher_paths import DATA, PACKAGED, RUNTIME_ROOT, ROOT

ENGINE = 'metalsharp-fex'
VERSION = '5.0'
INTEGRATION = 'blockintosh-wine-' + VERSION
RUNTIME_NAME = 'blockintosh-wine-' + VERSION
DEVELOPMENT_RUNTIME_NAME = 'blockintosh-wine-' + VERSION + '-arm64'
ARCHIVE = 'Blockintosh-Wine-' + VERSION + '-arm64.zip'
SHA256 = 'd5753c1185e6bfe95b747860a79ef4fa23ec0327328c72e2c14720b591b76469'
URL = 'https://github.com/aaf2tbz/blockintosh-wine/releases/download/v' + VERSION + '/' + ARCHIVE


def installed_root(architecture='arm64'):
    base = DATA / 'runtimes' if PACKAGED else RUNTIME_ROOT / 'engines'
    if PACKAGED:
        # Like Rosetta, use the read-only runtime paired with this app's hosts.
        return RUNTIME_ROOT / (RUNTIME_NAME if architecture == 'arm64' else 'wine')
    return base / (RUNTIME_NAME + '-' + architecture)


def require_supported():
    if platform.system() == 'Darwin':
        if platform.machine().lower() not in ('arm64', 'aarch64'):
            raise RuntimeError('Blockintosh Wine requires native Apple silicon execution.')
        version = platform.mac_ver()[0]
        if not version or int(version.split('.')[0]) < 15:
            raise RuntimeError('Blockintosh Wine requires macOS 15 or later.')
    root = installed_root()
    for relative in ('bin/wine', 'bin/wineserver', 'lib/wine/aarch64-unix/wine', 'lib/wine/aarch64-unix/ntdll.so',
                     'lib/wine/aarch64-windows/libarm64ecfex.dll'):
        if not (root / relative).is_file():
            raise RuntimeError('Blockintosh Wine ' + VERSION + ' is incomplete. Install it again (scripts/install-metalsharp.py). Missing: ' + relative)
    require_integration(root)


def require_integration(root, architecture='arm64'):
    root = Path(root)
    try:
        record = json.loads((root / '.blockintosh-runtime.json').read_text())
        lock = json.loads((ROOT / 'sources.lock.json').read_text())
        key = 'metalsharp_blockintosh' + ('_x86_64' if architecture == 'x86_64' else '')
        expected = lock[key]
        receipt = json.loads((root / '.blockintosh-install.json').read_text())
        pin = lock['blockintosh_wine_release' + ('_x86_64' if architecture == 'x86_64' else '')]
        if (receipt['archiveSHA256'] != pin['sha256'] or
                receipt['recordSHA256'] != hashlib.sha256((root / '.blockintosh-runtime.json').read_bytes()).hexdigest() or
                receipt['recordSHA256'] != expected['recordSHA256'] or
                any(record.get(k) != expected[k] for k in ('integration', 'metalsharpVersion', 'wineCommit', 'architecture'))):
            raise ValueError('release mismatch')
        unix = 'lib/wine/' + ('aarch64' if architecture == 'arm64' else 'x86_64') + '-unix/'
        hashes = {**record['graphicsSHA256'], unix + 'ntdll.so': record['coreSHA256'],
                  unix + 'winemac.so': record['driverSHA256']}
        for relative, digest in hashes.items():
            path = root / relative
            if Path(relative).is_absolute() or '..' in Path(relative).parts or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError('runtime mismatch')
    except (OSError, KeyError, ValueError, TypeError):
        raise RuntimeError('Blockintosh Wine ' + VERSION + ' is missing or changed. Install it again (scripts/install-metalsharp.py).') from None


def graphics_for(engine, backend):
    # FEX uses its matched ARM64 stack. Rosetta retains the profile’s renderer,
    # including D3DMetal/D3D12 and its matched Mullion (DirectX 12).
    if engine == ENGINE:
        return backend if backend in ('fex-vkd3d', 'fex-mullion') else 'fex-vkd3d'
    if backend in ('fex-vkd3d', 'fex-mullion'):
        raise RuntimeError('The selected ARM64 graphics stack requires Blockintosh Wine (FEX).')
    return backend
