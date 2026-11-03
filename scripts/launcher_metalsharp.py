"""The matched MetalSharp 4.0 FEX runtime."""
import platform
import hashlib
import json
from pathlib import Path

from launcher_paths import DATA, PACKAGED, RUNTIME_ROOT, ROOT

ENGINE = 'metalsharp-fex'
VERSION = '4.0'
RUNTIME_NAME = 'metalsharp-4.0-blockintosh6'
DEVELOPMENT_RUNTIME_NAME = 'metalsharp-wine-4.0-arm64-blockintosh6'
ARCHIVE = 'metalsharp-wine-4.0-arm64.tar.xz'
SHA256 = '88ab68b5062ccf45e6aecbeca9bc4c95809c5e39c8df392c660d7ae026786f65'
URL = 'https://github.com/metalsharp/MetalSharp-Wine/releases/download/v4.0/' + ARCHIVE


def installed_root():
    base = DATA / 'runtimes' if PACKAGED else RUNTIME_ROOT / 'engines'
    if PACKAGED:
        # Like Rosetta, use the read-only runtime paired with this app's hosts.
        return RUNTIME_ROOT / RUNTIME_NAME
    return base / DEVELOPMENT_RUNTIME_NAME


def require_supported():
    if platform.system() == 'Darwin':
        if platform.machine().lower() not in ('arm64', 'aarch64'):
            raise RuntimeError('MetalSharp FEX requires native Apple silicon execution.')
        version = platform.mac_ver()[0]
        if not version or int(version.split('.')[0]) < 15:
            raise RuntimeError('MetalSharp FEX requires macOS 15 or later.')
    root = installed_root()
    for relative in ('bin/wine', 'bin/wineserver', 'lib/wine/aarch64-unix/ntdll.so',
                     'lib/wine/aarch64-windows/libarm64ecfex.dll'):
        if not (root / relative).is_file():
            raise RuntimeError('The Blockintosh FEX runtime is incomplete. Reinstall the 0.6.6 test build. Missing: ' + relative)
    require_integration(root)


def require_integration(root):
    root = Path(root)
    try:
        record = json.loads((root / '.blockintosh-runtime.json').read_text())
        expected = json.loads((ROOT / 'sources.lock.json').read_text())['metalsharp_blockintosh']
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
        raise RuntimeError('The Blockintosh FEX window/input integration is missing or changed. Reinstall the 0.6.6 test build.') from None


def graphics_for(engine, backend):
    # FEX uses its matched ARM64 stack. Rosetta retains the profile’s renderer,
    # including D3DMetal/D3D12 and the optional DXMT/D3D11 fallback.
    if engine == ENGINE:
        return backend if backend in ('fex-vkd3d', 'fex-mullion') else 'fex-vkd3d'
    if backend in ('fex-vkd3d', 'fex-mullion'):
        raise RuntimeError('The selected ARM64 graphics stack requires the MetalSharp FEX runtime.')
    return backend
