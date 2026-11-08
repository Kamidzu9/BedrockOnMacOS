"""Install an optional, complete GPTK 3 redistributable outside the app bundle."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import tarfile
from pathlib import PurePosixPath
from urllib.request import Request, urlopen
from urllib.error import URLError
import uuid
import struct

from launcher_paths import DATA, ROOT

VERSION_PLIST = 'external/D3DMetal.framework/Versions/A/Resources/version.plist'
REQUIRED = (
    'external/libd3dshared.dylib',
    'external/D3DMetal.framework/Versions/A/D3DMetal',
    VERSION_PLIST,
    'external/D3DMetal.framework/Versions/A/Resources/Info.plist',
    'external/D3DMetal.framework/Versions/A/Resources/LICENSE',
    'external/D3DMetal.framework/Versions/A/Resources/default.metallib',
    *('external/D3DMetal.framework/Versions/A/Resources/' + name for name in
      ('libdxcompiler.dylib', 'libdxccontainer.dylib', 'libdxilconv.dylib', 'libmetalirconverter.dylib')),
    *('wine/x86_64-windows/' + name for name in
      ('d3d11.dll', 'd3d12.dll', 'dxgi.dll')),
    *('wine/x86_64-unix/' + name for name in ('d3d11.so', 'd3d12.so', 'dxgi.so')),
)


def mirror_record():
    return json.loads((ROOT / 'sources.lock.json').read_text())['runtime_downloads']['gptk_3_stable']


def native_minimum_versions(data):
    """Read Mach-O deployment targets without requiring Xcode command line tools."""
    magic = data[:4]
    fat_formats = {b'\xca\xfe\xba\xbe': ('>', 20, 'I'), b'\xbe\xba\xfe\xca': ('<', 20, 'I'),
                   b'\xca\xfe\xba\xbf': ('>', 32, 'Q'), b'\xbf\xba\xfe\xca': ('<', 32, 'Q')}
    thin_formats = {b'\xcf\xfa\xed\xfe': ('<', 32), b'\xfe\xed\xfa\xcf': ('>', 32),
                    b'\xce\xfa\xed\xfe': ('<', 28), b'\xfe\xed\xfa\xce': ('>', 28)}
    if magic in fat_formats:
        endian, stride, width = fat_formats[magic]
        if len(data) < 8:
            raise RuntimeError('Invalid GPTK 3 native library header.')
        count = struct.unpack_from(endian + 'I', data, 4)[0]
        if count > 64 or 8 + count * stride > len(data):
            raise RuntimeError('Invalid GPTK 3 native architecture table.')
        versions = []
        for index in range(count):
            offset, size = struct.unpack_from(endian + width * 2, data, 8 + index * stride + 8)
            if offset < 8 + count * stride or offset + size > len(data) or data[offset:offset + 4] not in thin_formats:
                raise RuntimeError('Invalid GPTK 3 native architecture.')
            versions.extend(native_minimum_versions(data[offset:offset + size]))
        return versions
    if magic not in thin_formats:
        return []
    endian, header_size = thin_formats[magic]
    if len(data) < header_size:
        raise RuntimeError('Invalid GPTK 3 native library header.')
    count, commands_size = struct.unpack_from(endian + 'II', data, 16)
    limit = header_size + commands_size
    if limit > len(data) or count > commands_size // 8:
        raise RuntimeError('Invalid GPTK 3 native load commands.')
    position = header_size
    versions = []
    for _ in range(count):
        if position + 8 > limit:
            raise RuntimeError('Invalid GPTK 3 native load command.')
        command, size = struct.unpack_from(endian + 'II', data, position)
        if size < 8 or position + size > limit:
            raise RuntimeError('Invalid GPTK 3 native load command size.')
        if command in (0x32, 0x24):  # LC_BUILD_VERSION / LC_VERSION_MIN_MACOSX
            if size < (24 if command == 0x32 else 16):
                raise RuntimeError('Invalid GPTK 3 native deployment target.')
            value = struct.unpack_from(endian + 'I', data, position + (12 if command == 0x32 else 8))[0]
            versions.append((value >> 16, (value >> 8) & 255, value & 255))
        position += size
    return versions


def extract_mirror(archive_path, destination, record):
    """Extract only the matched Apple renderer, never the mirror's Wine engine."""
    prefix = record['payloadPrefix']
    total = count = 0
    with tarfile.open(archive_path, 'r|xz') as archive:
        for member in archive:
            if not member.name.startswith(prefix):
                continue
            relative = PurePosixPath(member.name[len(prefix):])
            selected = (relative.parts and relative.parts[0] == 'external' and
                        (relative.name == 'libd3dshared.dylib' or 'D3DMetal.framework' in relative.parts))
            selected = selected or relative.as_posix() in {
                'wine/x86_64-windows/' + name for name in (
                    'd3d10.dll', 'd3d11.dll', 'd3d12.dll', 'd3d12core.dll', 'dxgi.dll',
                    'nvapi64.dll', 'nvngx-on-metalfx.dll', 'atidxx64.dll')}
            selected = selected or relative.as_posix() in {
                'wine/x86_64-unix/' + name for name in (
                    'd3d10.so', 'd3d11.so', 'd3d12.so', 'd3d12core.so', 'dxgi.so',
                    'nvapi64.so', 'nvngx-on-metalfx.so', 'atidxx64.so')}
            selected = selected or relative.as_posix() in ('License.rtf', 'Acknowledgements.rtf', 'Read Me.rtf', 'SOURCE.txt')
            if not selected:
                continue
            if relative.is_absolute() or '..' in relative.parts:
                raise RuntimeError('Unsafe GPTK 3 renderer archive path.')
            total += member.size
            count += 1
            if total > 512 * 1024**2 or count > 20_000 or member.islnk():
                raise RuntimeError('Invalid GPTK 3 renderer archive.')
            member.name = relative.as_posix()
            archive.extract(member, destination, filter='data')


def download_and_install(agree_to_license=False, emit=None):
    """Download, verify and prepare GPTK 3 entirely within the launcher."""
    if not agree_to_license:
        raise RuntimeError('Read and accept the Apple GPTK 3 license in Settings → Runtime before installing.')
    emit = emit or (lambda event: None)
    record = mirror_record()
    destination = installed_root()
    if destination.is_symlink():
        raise RuntimeError('The GPTK 3 installation must not be a symbolic link.')
    if destination.is_dir() and not missing_components(destination):
        validate_payload(destination)
        emit({'type': 'download-progress', 'phase': 'complete', 'completedBytes': 0, 'totalBytes': 0})
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    def progress(phase, completed=0):
        emit({'type': 'download-progress', 'phase': phase,
              'completedBytes': completed, 'totalBytes': record['bytes']})

    with tempfile.TemporaryDirectory(prefix='.gptk-3-download-', dir=destination.parent) as temporary:
        archive_path = Path(temporary) / 'renderer.tar.xz'
        digest = hashlib.sha256()
        completed = 0
        progress('preparing')
        try:
            request = Request(record['url'], headers={'User-Agent': 'Blockintosh GPTK installer'})
            with urlopen(request, timeout=45) as response, archive_path.open('wb') as output:
                if not response.geturl().startswith('https://'):
                    raise RuntimeError('GPTK 3 download was redirected to an insecure connection.')
                while chunk := response.read(1024 * 1024):
                    completed += len(chunk)
                    if completed > record['bytes']:
                        raise RuntimeError('GPTK 3 download exceeded its expected size.')
                    output.write(chunk)
                    digest.update(chunk)
                    progress('downloading', completed)
        except (URLError, TimeoutError) as error:
            raise RuntimeError('Could not download GPTK 3. Check your connection and retry in the launcher.') from error
        progress('verifying', completed)
        if completed != record['bytes'] or digest.hexdigest() != record['sha256']:
            raise RuntimeError('GPTK 3 download verification failed. Retry the installation.')
        staged = Path(temporary) / 'gptk-3.0'
        staged.mkdir()
        progress('runtime', completed)
        try:
            extract_mirror(archive_path, staged, record)
        except tarfile.TarError as error:
            raise RuntimeError('GPTK 3 could not be prepared from the downloaded archive. Retry the installation.') from error
        for name, expected in record['notices'].items():
            source = ROOT / 'licenses' / name
            if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
                raise RuntimeError('The GPTK 3 license notices are missing or changed. Reinstall Blockintosh.')
            shutil.copy2(source, staged / name)
        validate_payload(staged)
        for name in ('d3d11.so', 'd3d12.so', 'dxgi.so'):
            link = staged / 'wine/x86_64-unix' / name
            if not link.is_symlink() or link.resolve() != (staged / 'external/libd3dshared.dylib').resolve():
                raise RuntimeError('GPTK 3 is missing its paired native bridge link: ' + name)
        # Audit actual native requirements rather than relying on a version label.
        for path in staged.rglob('*'):
            if path.is_symlink() or not path.is_file():
                continue
            minimum = tuple(map(int, record['minimumMacOS'].split('.')))
            minimum += (0,) * (3 - len(minimum))
            for value in native_minimum_versions(path.read_bytes()):
                if value > minimum:
                    raise RuntimeError('This GPTK 3 component requires macOS ' + '.'.join(map(str, value)) + ': ' + path.name)
        hashes = {path.relative_to(staged).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in sorted(staged.rglob('*')) if path.is_file() and not path.is_symlink()}
        (staged / 'installation.json').write_text(json.dumps({
            'version': '3.0', 'source': record['url'], 'archiveSHA256': record['sha256'],
            'minimumMacOS': record['minimumMacOS'], 'licenseAccepted': True, 'sha256': hashes}, indent=2) + '\n')
        previous = destination.with_name('gptk-3.0.previous-' + uuid.uuid4().hex)
        if destination.exists():
            destination.rename(previous)
        try:
            staged.rename(destination)
        except BaseException:
            if previous.exists():
                previous.rename(destination)
            raise
    progress('complete', completed)
    return destination


def installed_root():
    from launcher_graphics import bundled_gptk
    bundled = bundled_gptk(stable=True)
    return bundled if bundled.is_dir() else DATA / 'runtimes/gptk-3.0'


def missing_components(root):
    root = Path(root)
    missing = [str(root / name) for name in REQUIRED if not (root / name).is_file()]
    try:
        version = plistlib.loads((root / VERSION_PLIST).read_bytes())
        if not isinstance(version, dict) or version.get('CFBundleVersion') != '3.0':
            missing.append('GPTK 3.0 stable version metadata')
    except (OSError, ValueError, plistlib.InvalidFileException):
        missing.append('GPTK 3.0 stable version metadata')
    return missing


def validate_payload(root):
    root = Path(root).resolve()
    missing = missing_components(root)
    if missing:
        raise RuntimeError('Select the complete GPTK 3.0 stable evaluation environment. Missing or invalid: ' + missing[0])
    for path in root.rglob('*'):
        if path.is_symlink() and (not path.exists() or not path.resolve().is_relative_to(root)):
            raise RuntimeError('GPTK contains an external or broken symbolic link: ' + str(path))
        if not path.is_symlink() and not (path.is_file() or path.is_dir()):
            raise RuntimeError('GPTK contains an unsupported file: ' + str(path))


@contextmanager
def evaluation_folder(source):
    source = Path(source).expanduser().resolve()
    if source.is_dir():
        yield source
        return
    if not source.is_file() or source.suffix.lower() != '.dmg':
        raise RuntimeError('Choose Evaluation environment for Windows games 3.0.dmg or its mounted volume.')
    with tempfile.TemporaryDirectory(prefix='blockintosh-gptk-mount-') as temporary:
        mount = Path(temporary) / 'image'
        result = subprocess.run(['/usr/bin/hdiutil', 'attach', '-readonly', '-nobrowse',
                                 '-mountpoint', str(mount), str(source)],
                                capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError('Could not open the GPTK image. Mount it in Finder and select its volume instead.')
        try:
            yield mount
        finally:
            result = subprocess.run(['/usr/bin/hdiutil', 'detach', str(mount)],
                                    capture_output=True, timeout=30)
            if result.returncode:
                raise RuntimeError('Could not eject the GPTK installer image. Eject it in Finder before retrying.')


def install(source):
    """Validate and stage first, then publish; never write into Wine prefixes."""
    destination = installed_root()
    if destination.exists() or destination.is_symlink():
        if destination.is_symlink() or missing_components(destination):
            raise RuntimeError('The existing GPTK 3 installation is incomplete. Move it aside before reinstalling: ' + str(destination))
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix='.gptk-3-install-', dir=destination.parent) as temporary:
        staged = Path(temporary) / 'gptk-3.0'
        with evaluation_folder(source) as folder:
            payload = folder / 'redist/lib'
            if not payload.is_dir():
                raise RuntimeError('Choose the GPTK 3.0 evaluation image or mounted volume containing redist/lib.')
            validate_payload(payload)
            shutil.copytree(payload, staged, symlinks=True)
            # Keep the original redistribution notices beside the complete pair.
            for name in ('License.rtf', 'Acknowledgements.rtf', 'Read Me.rtf'):
                notice = next((parent / name for parent in (folder, folder / 'redist', payload)
                               if (parent / name).is_file()), None)
                if notice is None:
                    raise RuntimeError('The GPTK evaluation image is missing ' + name + '.')
                shutil.copy2(notice, staged / name)
        validate_payload(staged)
        hashes = {path.relative_to(staged).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in sorted(staged.rglob('*')) if path.is_file() and not path.is_symlink()}
        (staged / 'installation.json').write_text(json.dumps({'version': '3.0', 'sha256': hashes}, indent=2) + '\n')
        staged.rename(destination)
    return destination
