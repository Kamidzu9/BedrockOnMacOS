#!/usr/bin/env python3
"""Minecraft Dungeons from the Microsoft Store: run it with the executables Xodus decrypted for this launch.

Xodus (run) asks Microsoft for the licence, decrypts each encrypted file of the download into an unnamed file on a RAM
disk it created, and starts this with their descriptors (WINE_DLL_FILE_MAP: fd:\\??\\Z:<download>\\<name>). Each one is
copied to a named file on that RAM disk and linked into the launch folder in place of the encrypted original; then the
launch command (launcher_dungeons_store.licensed) runs and this exits with its status. Xodus detaches the RAM disk
once this exits, so the plaintext never outlives the game. Nothing is written to the download itself.
"""
import json
import os
from pathlib import Path, PureWindowsPath
import plistlib
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import launcher_ramdisk  # noqa: E402


def plist(command):
    return plistlib.loads(subprocess.run(command, check=True, capture_output=True).stdout)


def verified_ram(path):
    """Xodus's RAM disk, or exit: plaintext goes nowhere else."""
    ram = Path(path).resolve()
    info = plist(['/usr/sbin/diskutil', 'info', '-plist', str(ram)])
    device = '/dev/' + info['DeviceIdentifier']
    images = plist(['/usr/bin/hdiutil', 'info', '-plist'])['images']
    if not any(str(image.get('image-path', '')).startswith('ram://') and
               any(entry.get('dev-entry') == device for entry in image.get('system-entities', []))
               for image in images):
        raise SystemExit('Refusing to stage plaintext outside a verified RAM disk.')
    if Path(info['MountPoint']).resolve() != ram:
        raise SystemExit('Unexpected RAM disk mount point.')
    return ram


def entries(value, source):
    """(fd, relative parts) for each decrypted file, all inside the download."""
    root = ('\\??\\Z:' + str(source).replace('/', '\\') + '\\').casefold()
    found = []
    for entry in filter(None, value.split('|')):
        fd, _, name = entry.partition(':')
        if not fd.isdigit() or not name.casefold().startswith(root):
            raise SystemExit('Invalid inherited image map.')
        relative = PureWindowsPath(name[len(root):])
        if relative.is_absolute() or '..' in relative.parts or not relative.parts:
            raise SystemExit('Invalid mapped image path.')
        found.append((int(fd), relative.parts))
    return found


def open_folder(mirror, parts):
    """The launch folder's own folder at parts: a linked folder on the way is made real, its entries linked, so a
    replacement never lands in the download."""
    folder = Path(mirror)
    for part in parts:
        folder = folder / part
        if folder.is_symlink():
            target = folder.resolve()
            if not target.is_dir():
                return None
            folder.unlink()
            folder.mkdir(mode=0o700)
            for entry in target.iterdir():
                (folder / entry.name).symlink_to(entry)
        elif not folder.is_dir():
            return None
    return folder


def place(mirror, source, parts, plaintext):
    """Link plaintext in place of the encrypted file the launch folder links to. A file the mirror left out or
    replaced with Blockintosh's own (xgameruntime.dll, version.dll) stays as the mirror has it."""
    folder = open_folder(mirror, parts[:-1])
    if folder is None:
        return False
    local = folder / parts[-1]
    if not local.is_symlink():
        return False
    try:
        Path(os.readlink(local)).resolve().relative_to(Path(source).resolve())
    except ValueError:
        return False
    local.unlink()
    local.symlink_to(plaintext)
    return True


def main():
    spec = json.loads(os.environ.pop('BOM_DUNGEONS_HANDOFF'))
    ram = verified_ram(os.environ.pop('XODUS_RAMDISK_DIR', ''))
    stage = ram / 'Dungeons'
    stage.mkdir(mode=0o700)
    placed = 0
    for fd, parts in entries(os.environ.pop('WINE_DLL_FILE_MAP', ''), spec['source']):
        plaintext = stage.joinpath(*parts)
        plaintext.parent.mkdir(parents=True, exist_ok=True)
        launcher_ramdisk.transfer_image(fd, plaintext, ram)
        os.close(fd)
        placed += place(spec['mirror'], spec['source'], parts, plaintext)
    print('Licensed: ' + str(placed) + ' decrypted file' + ('' if placed == 1 else 's') + ' in the launch folder.',
          flush=True)
    env = {**os.environ, **spec.get('dyld', {})}
    try:
        return subprocess.run(spec['command'], env=env, cwd=spec['cwd']).returncode
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
