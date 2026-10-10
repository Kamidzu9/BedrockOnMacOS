"""Create a native direct-launch app, with structured configuration."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import uuid


def create_shortcut(template, destination, workspace, profile, engine, game, metal_hud, graphics_backend='d3dmetal'):
    template, destination = Path(template), Path(destination).expanduser().absolute()
    binary = template / 'Contents/MacOS/BedrockOnMacOS'
    if not binary.is_file():
        raise RuntimeError('Build the native launcher before creating shortcuts.')
    if destination.suffix.lower() != '.app' or destination.exists() or destination.is_symlink():
        raise RuntimeError('Choose a new .app filename for the shortcut.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.shortcut-', dir=destination.parent) as temporary:
        bundle = Path(temporary) / destination.name
        contents = bundle / 'Contents'
        (contents / 'MacOS').mkdir(parents=True)
        (contents / 'Resources').mkdir()
        resources = template / 'Contents/Resources'
        if resources.is_dir():
            shutil.copytree(resources, contents / 'Resources', dirs_exist_ok=True,
                            symlinks=True,
                            ignore=shutil.ignore_patterns('Workspace.plist', 'DirectLaunch.plist'))
        shutil.copy2(binary, contents / 'MacOS/BedrockOnMacOS')
        helper = template / 'Contents/MacOS/BedrockCredentials'
        if helper.is_file():
            shutil.copy2(helper, contents / 'MacOS/BedrockCredentials')
            subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(contents / 'MacOS/BedrockCredentials')], check=True)
        info = {'CFBundleIdentifier': 'dev.bedrockonmacos.play.' + uuid.uuid4().hex,
                'CFBundleName': destination.stem, 'CFBundleDisplayName': destination.stem,
                'CFBundleExecutable': 'BedrockOnMacOS', 'CFBundlePackageType': 'APPL',
                'CFBundleShortVersionString': '0.6.0', 'CFBundleVersion': '8',
                'LSMinimumSystemVersion': '14.0', 'NSHighResolutionCapable': True}
        if (contents / 'Resources/BedrockOnMacOS.icns').is_file():
            info['CFBundleIconFile'] = 'BedrockOnMacOS.icns'
        template_info = template / 'Contents/Info.plist'
        if template_info.is_file() and (contents / 'Resources/Assets.car').is_file():
            template_metadata = plistlib.loads(template_info.read_bytes())
            for key in ('CFBundleShortVersionString', 'CFBundleVersion', 'BlockintoshReleaseChannel', 'LSMinimumSystemVersion'):
                if key in template_metadata:
                    info[key] = template_metadata[key]
            icon_name = template_metadata.get('CFBundleIconName')
            if icon_name:
                info['CFBundleIconName'] = icon_name
        (contents / 'Info.plist').write_bytes(plistlib.dumps(info))
        (contents / 'Resources/Workspace.plist').write_bytes(plistlib.dumps({'Path': str(workspace)}))
        config = {'profile': profile, 'engine': engine, 'gamePath': str(game), 'metalHUD': metal_hud,
                  'graphicsBackend': graphics_backend}
        (contents / 'Resources/DirectLaunch.plist').write_bytes(plistlib.dumps(config))
        subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(bundle)], check=True)
        subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(bundle)], check=True)
        bundle.rename(destination)
    return str(destination)
