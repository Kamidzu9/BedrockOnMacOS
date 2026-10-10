"""Build a native x64 app that owns Minecraft's Wine process and Game Mode opt-in."""
import hashlib
import argparse
import os
from pathlib import Path
import plistlib
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / 'artifacts/runtime/containers/wine_installations/10000073'
RUNTIME = ENGINE / 'lib/wine/x86_64-unix/ntdll.so'
BUNDLE = ROOT / 'artifacts/MinecraftGameHost.app'
RESOURCES = ROOT / 'native/MinecraftGameHost/Resources'


def build_bundle(bundle, name, identifier, icon_name, digest, *, engine=ENGINE, relative=False):
    contents = bundle / 'Contents'
    binary = contents / 'MacOS/MinecraftGameHost'
    binary.parent.mkdir(parents=True, exist_ok=True)
    resources = contents / 'Resources'
    resources.mkdir(exist_ok=True)
    info = {'CFBundleIdentifier': identifier,
            'CFBundleName': name, 'CFBundleDisplayName': name,
            'CFBundleExecutable': binary.name, 'CFBundlePackageType': 'APPL',
            'CFBundleShortVersionString': '0.1.0', 'CFBundleVersion': '2',
            'LSMinimumSystemVersion': '14.0', 'NSHighResolutionCapable': True,
            'LSApplicationCategoryType': 'public.app-category.games',
            'LSSupportsGameMode': True, 'GCSupportsGameMode': True}
    runtime = engine / 'lib/wine/x86_64-unix/ntdll.so'
    runtime_path = os.path.relpath(runtime, binary.parent) if relative else str(runtime)
    wine_path = os.path.relpath(engine / 'bin/wine', binary.parent) if relative else str(engine / 'bin/wine')
    (resources / 'WineRuntime.plist').write_bytes(plistlib.dumps({
        'wine': wine_path, 'ntdll': runtime_path, 'sha256': digest}))
    icon_info = resources / 'app-icon-info.plist'
    subprocess.run(['xcrun', 'actool', str(RESOURCES / (icon_name + '.icon')),
                    '--compile', str(resources), '--platform', 'macosx',
                    '--minimum-deployment-target', '14.0', '--app-icon', icon_name,
                    '--output-partial-info-plist', str(icon_info)], check=True)
    compiled_icon = resources / (icon_name + '.icns')
    if not compiled_icon.is_file() or not (resources / 'Assets.car').is_file() or not icon_info.is_file():
        raise RuntimeError('Icon Composer compilation did not produce the required game container icon assets.')
    info.update(plistlib.loads(icon_info.read_bytes()))
    # Keep the legacy resource name for older macOS releases.
    shutil.copy2(compiled_icon, resources / 'MinecraftGameHost.icns')
    info['CFBundleIconFile'] = 'MinecraftGameHost.icns'
    (contents / 'Info.plist').write_bytes(plistlib.dumps(info))
    subprocess.run(['xcrun', 'clang', '-arch', 'x86_64', '-mmacosx-version-min=14.0',
                    '-Wall', '-Wextra', '-Wno-deprecated-declarations',
                    '-Wl,-no_pie', '-Wl,-pagezero_size,0x1000', '-Wl,-image_base,0x200000000',
                    '-Wl,-segaddr,WINE_RESERVE,0x1000', '-Wl,-segaddr,WINE_TOP_DOWN,0x7ff000000000',
                    '-Wl,-exported_symbol,_wine_main_preload_info',
                    '-Wl,-sectcreate,__TEXT,__info_plist,' + str(contents / 'Info.plist'),
                    '-DBOM_NTDLL_PATH="' + runtime_path + '"',
                    '-DBOM_NTDLL_SHA256="' + digest + '"',
                    str(ROOT / 'native/MinecraftGameHost/main.c'), '-o', str(binary)], check=True)
    subprocess.run(['codesign', '--force', '--sign', '-', str(bundle)], check=True)
    subprocess.run(['codesign', '--verify', '--strict', str(bundle)], check=True)
    subprocess.run([str(binary), '--verify'], check=True)
    print(bundle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--engine-root', type=Path, default=ENGINE)
    parser.add_argument('--output-root', type=Path, default=ROOT / 'artifacts')
    parser.add_argument('--relative-runtime', action='store_true')
    args = parser.parse_args()
    runtime = args.engine_root / 'lib/wine/x86_64-unix/ntdll.so'
    if not runtime.is_file():
        raise SystemExit('Copy the Wine runtime before building the game host.')
    digest = hashlib.sha256(runtime.read_bytes()).hexdigest()
    build_bundle(args.output_root / 'MinecraftGameHost.app', 'Minecraft Bedrock', 'dev.bedrockonmacos.minecraft',
                 'bedrockcontainer', digest, engine=args.engine_root, relative=args.relative_runtime)
    build_bundle(args.output_root / 'MinecraftPreviewGameHost.app', 'Minecraft Bedrock Preview',
                 'dev.bedrockonmacos.minecraft.preview', 'bedrockpreviewcontainer', digest,
                 engine=args.engine_root, relative=args.relative_runtime)


if __name__ == '__main__':
    main()
