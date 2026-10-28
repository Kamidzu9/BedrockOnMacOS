"""The matched MetalSharp 3.0 FEX runtime."""
import platform

from launcher_paths import DATA, PACKAGED, RUNTIME_ROOT

ENGINE = 'metalsharp-fex'
VERSION = '3.0'
ARCHIVE = 'MetalSharp-Wine-3.0-arm64.zip'
SHA256 = 'e4922640f98e3f9feea1e900db83e8f1118aeab8a4ff72f000654b5f5884480b'
URL = 'https://github.com/metalsharp/MetalSharp-Wine/releases/download/v3.0/' + ARCHIVE


def installed_root():
    base = DATA / 'runtimes' if PACKAGED else RUNTIME_ROOT / 'engines'
    return base / 'metalsharp-3.0/MetalSharp-Wine.app/Contents'


def require_supported():
    if platform.system() == 'Darwin':
        if platform.machine().lower() not in ('arm64', 'aarch64'):
            raise RuntimeError('MetalSharp FEX requires native Apple silicon execution.')
        version = platform.mac_ver()[0]
        if not version or int(version.split('.')[0]) < 15:
            raise RuntimeError('MetalSharp FEX requires macOS 15 or later.')
    root = installed_root()
    for relative in ('MacOS/wine', 'MacOS/wineserver', 'lib/wine/aarch64-unix/ntdll.so',
                     'lib/wine/aarch64-windows/libarm64ecfex.dll'):
        if not (root / relative).is_file():
            raise RuntimeError('Install MetalSharp 3.0 in Settings → Runtime. Missing: ' + relative)


def graphics_for(engine, backend):
    # FEX uses its matched ARM64 stack. Rosetta retains the profile’s renderer,
    # including D3DMetal/D3D12 and the optional DXMT/D3D11 fallback.
    if engine == ENGINE:
        return 'fex-vkd3d'
    if backend == 'fex-vkd3d':
        raise RuntimeError('The selected ARM64 graphics stack requires the MetalSharp FEX runtime.')
    return backend
