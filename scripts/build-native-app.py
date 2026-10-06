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
shutil.copy2(package / 'Sources/BedrockOnMacOS/Resources/launcher-default-background.png',
             bundle / 'Resources/launcher-default-background.png')
subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(bundle / 'MacOS/BedrockCredentials')], check=True)
info = {'CFBundleIdentifier': 'dev.bedrockonmacos.launcher', 'CFBundleName': 'BedrockOnMacOS',
        'CFBundleDisplayName': 'BedrockOnMacOS', 'CFBundleExecutable': 'BedrockOnMacOS',
        'CFBundlePackageType': 'APPL', 'CFBundleShortVersionString': '0.5.0',
        'CFBundleVersion': '6', 'LSMinimumSystemVersion': '14.0', 'NSHighResolutionCapable': True}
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
print(bundle.parent)
