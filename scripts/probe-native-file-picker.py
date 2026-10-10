#!/usr/bin/env python3
"""Interactively test the WinRT → macOS picker in an empty Wine prefix.

Choose the printed fixture with Cmd-Shift-G, or press Cancel with --cancel.
This never launches Minecraft or reads accounts/player profiles.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from launcher_file_picker import native_file_picker
from launcher_paths import engine_root
from prefix_setup import configure_registry

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--app', type=Path)
parser.add_argument('--cancel', action='store_true')
parser.add_argument('--transport-only', action='store_true', help='Exercise the real Wine API/RPC with a scripted host response; no dialog')
args = parser.parse_args()
backend = args.app.resolve() / 'Contents/Resources/backend' if args.app else ROOT
wine = backend / 'runtime/containers/wine_installations/10000073/bin/wine' if args.app else engine_root('gamehub-x64') / 'bin/wine'
helper = backend / 'artifacts/BlockintoshFilePicker.app/Contents/MacOS/BlockintoshFilePicker'
dll = backend / 'artifacts/winrt-build/blockintosh.pickers.dll'
probe = ROOT / 'artifacts/winrt-build/skin_picker_probe.exe'

with tempfile.TemporaryDirectory(prefix='blockintosh-skin-test-', dir='/private/tmp') as temporary:
    folder = Path(temporary)
    prefix = folder / 'prefix'
    skin = folder / 'My skin 日本語.png'
    def chunk(name, data):
        return struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))
    skin.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 64, 64, 8, 6, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress((b'\0' + b'\x37\xbc\x83\xff' * 64) * 64)) + chunk(b'IEND', b''))
    if args.transport_only:
        helper = folder / 'scripted-picker'
        helper.write_text('#!' + sys.executable + '\nimport json,sys\njson.load(sys.stdin)\nprint(' +
                          repr(json.dumps([] if args.cancel else [str(skin)])) + ')\n')
        helper.chmod(0o700)
    env = dict(os.environ, WINEPREFIX=str(prefix), WINEDEBUG='-all', WINEDLLOVERRIDES='winemenubuilder.exe=d;blockintosh.pickers=n,b')
    try:
        configure_registry(wine, prefix, env, {
            r'Software\Microsoft\WindowsRuntime\ActivatableClassId\Microsoft.Windows.Storage.Pickers.FileOpenPicker': {
                'DllPath': r'C:\windows\system32\blockintosh.pickers.dll', 'ThreadingModel': 'Both'}})
        shutil.copy2(dll, prefix / 'drive_c/windows/system32/blockintosh.pickers.dll')
        print('Choose Cancel' if args.cancel else 'Choose host PNG: ' + str(skin), flush=True)
        expected = '--cancel' if args.cancel else 'Z:' + str(skin).replace('/', '\\')
        with native_file_picker(env, helper) as picker_env:
            subprocess.run([str(wine), str(probe), expected], env=picker_env, check=True, timeout=240)
    finally:
        if wine.is_file():
            subprocess.run([str(wine.parent / 'wineserver'), '-k'], env=env, check=False, capture_output=True)
