"""Blockintosh Wine 1.0: the FEX runtime (MetalSharp Wine 5.0 with Blockintosh's patches), from its own release."""
import platform
import hashlib
import json
from pathlib import Path

from launcher_paths import DATA, PACKAGED, RUNTIME_ROOT, ROOT

ENGINE = 'metalsharp-fex'
VERSION = '1.0'
INTEGRATION = 'blockintosh-wine-' + VERSION
RUNTIME_NAME = 'blockintosh-wine-' + VERSION
DEVELOPMENT_RUNTIME_NAME = 'blockintosh-wine-' + VERSION + '-arm64'
ARCHIVE = 'metalsharp-wine-5.0-arm64.tar.xz'
SHA256 = '1e344ca335b017172acc9566a7eaabb7890b92f397934983eeb244810bf1a393'
URL = 'https://github.com/metalsharp/MetalSharp-Wine/releases/download/v5.0/' + ARCHIVE


def installed_root():
    base = DATA / 'runtimes' if PACKAGED else RUNTIME_ROOT / 'engines'
    if PACKAGED:
        # Like Rosetta, use the read-only runtime paired with this app's hosts.
        return RUNTIME_ROOT / RUNTIME_NAME
    return base / DEVELOPMENT_RUNTIME_NAME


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


def require_integration(root):
    root = Path(root)
    try:
        record = json.loads((root / '.blockintosh-runtime.json').read_text())
        expected = json.loads((ROOT / 'sources.lock.json').read_text())['metalsharp_blockintosh']
        if any(record.get(key) != expected[key] for key in ('metalsharpVersion', 'archiveSHA256') if key in expected):
            raise ValueError('release mismatch')
        driver = root / 'lib/wine/aarch64-unix/winemac.so'
        if (record['integration'] != expected['integration'] or
                any(record[key] != expected[key] for key in ('wineCommit', 'patchSHA256', 'loaderPatchSHA256', 'driverSHA256', 'coreSHA256')) or
                hashlib.sha256(driver.read_bytes()).hexdigest() != record['driverSHA256'] or
                hashlib.sha256((root / 'lib/wine/aarch64-unix/ntdll.so').read_bytes()).hexdigest() != record['coreSHA256']):
            raise ValueError('driver mismatch')
        if any(record.get(key) != expected.get(key) for key in ('inputScalePatchSHA256', 'outputScalePatchSHA256', 'vkd3dInputScalePatchSHA256')):
            raise ValueError('input-scale integration mismatch')
        graphics = expected['graphicsSHA256']
        if record.get('graphicsSHA256') != graphics or any(
                hashlib.sha256((root / relative).read_bytes()).hexdigest() != digest
                for relative, digest in graphics.items()):
            raise ValueError('graphics update mismatch')
    except (OSError, KeyError, ValueError, TypeError):
        raise RuntimeError('Blockintosh Wine ' + VERSION + ' is missing or changed. Install it again (scripts/install-metalsharp.py).') from None


def graphics_for(engine, backend):
    # FEX uses its matched ARM64 stack. Rosetta retains the profile’s renderer,
    # including D3DMetal/D3D12 and the optional DXMT/D3D11 fallback.
    if engine == ENGINE:
        return backend if backend in ('fex-vkd3d', 'fex-mullion') else 'fex-vkd3d'
    if backend in ('fex-vkd3d', 'fex-mullion'):
        raise RuntimeError('The selected ARM64 graphics stack requires Blockintosh Wine (FEX).')
    return backend
