#!/usr/bin/env python3
"""Build the native development launcher as a local .app bundle."""
import os
from pathlib import Path
import plistlib
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent.parent
env = dict(os.environ)
env.pop('SDKROOT', None)
# Honor the selected Xcode; override an inherited stale CLT SDK path.
SDK = subprocess.run(['/usr/bin/xcrun', '--sdk', 'macosx', '--show-sdk-path'],
                     env=env, check=True, capture_output=True, text=True).stdout.strip()
env['SDKROOT'] = SDK
package = ROOT / 'native/BedrockOnMacOS'
scratch = ROOT / 'artifacts/native-build'
subprocess.run(['/usr/bin/xcrun', 'swift', 'build', '--package-path', str(package),
                '--scratch-path', str(scratch), '-c', 'release'], env=env, check=True)
bundle = ROOT / 'artifacts/BedrockOnMacOS.app/Contents'
(bundle / 'MacOS').mkdir(parents=True, exist_ok=True)
(bundle / 'Resources').mkdir(exist_ok=True)
shutil.copy2(scratch / 'release/BedrockOnMacOS', bundle / 'MacOS/BedrockOnMacOS')
shutil.copy2(scratch / 'release/BedrockCredentials', bundle / 'MacOS/BedrockCredentials')
resources = package / 'Sources/BedrockOnMacOS/Resources'
for asset in resources.iterdir():
    if asset.is_file():
        shutil.copy2(asset, bundle / 'Resources' / asset.name)
shutil.copy2(ROOT / 'news/launcher.json', bundle / 'Resources/launcher-news.json')
# Compile the Composer design, including appearance variants and a legacy ICNS.
icon_info = scratch / 'app-icon-info.plist'
subprocess.run(['/usr/bin/xcrun', 'actool', str(resources / 'blockintosh.icon'),
                '--compile', str(bundle / 'Resources'), '--platform', 'macosx',
                '--minimum-deployment-target', '14.0', '--app-icon', 'blockintosh',
                '--output-partial-info-plist', str(icon_info)], env=env, check=True)
compiled_icon = bundle / 'Resources/blockintosh.icns'
if not compiled_icon.is_file() or not (bundle / 'Resources/Assets.car').is_file() or not icon_info.is_file():
    raise RuntimeError('Icon Composer compilation did not produce the required app icon assets.')
# Retain the filename consumed by game-host and direct-launch bundles.
shutil.copy2(compiled_icon, bundle / 'Resources/BedrockOnMacOS.icns')
subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(bundle / 'MacOS/BedrockCredentials')], check=True)
info = {'CFBundleIdentifier': 'dev.bedrockonmacos.launcher', 'CFBundleName': 'BedrockOnMacOS',
        'CFBundleDisplayName': 'BedrockOnMacOS', 'CFBundleExecutable': 'BedrockOnMacOS',
        'CFBundlePackageType': 'APPL', 'CFBundleIconFile': 'BedrockOnMacOS.icns', 'CFBundleShortVersionString': '0.5.0',
        'CFBundleVersion': '7', 'LSMinimumSystemVersion': '14.0', 'NSHighResolutionCapable': True}
info.update(plistlib.loads(icon_info.read_bytes()))
info['CFBundleIconFile'] = 'BedrockOnMacOS.icns'
extensions = ('mcworld', 'mcpack', 'mcaddon', 'mctemplate', 'mcskin', 'bomprofile')
identifiers = ['dev.bedrockonmacos.' + extension for extension in extensions]
info['CFBundleDocumentTypes'] = [{'CFBundleTypeName': 'Minecraft content',
                                'CFBundleTypeRole': 'Viewer', 'LSHandlerRank': 'Alternate',
                                'LSItemContentTypes': identifiers}]
info['UTImportedTypeDeclarations'] = [
    {'UTTypeIdentifier': identifier, 'UTTypeDescription': 'Minecraft ' + extension,
     'UTTypeConformsTo': ['public.zip-archive'],
     'UTTypeTagSpecification': {'public.filename-extension': [extension]}}
    for extension, identifier in zip(extensions, identifiers)]
(bundle / 'Info.plist').write_bytes(plistlib.dumps(info))
(bundle / 'Resources/Workspace.plist').write_bytes(plistlib.dumps({'Path': str(ROOT)}))
subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(bundle.parent)], check=True)
subprocess.run(['python3', str(ROOT / 'scripts/build-game-host.py')], env=env, check=True)
print(bundle.parent)
