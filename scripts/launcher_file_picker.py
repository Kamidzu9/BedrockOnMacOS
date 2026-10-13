"""Per-game, private file-picker bridge from WinRT to macOS panels.

Requests and responses are atomically published in a mode-0700 temporary
directory. Only the selected paths are returned, as Wine Z: paths; no user
files are copied into a prefix. The bridge and any open panel die with the
game's handoff process.
"""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'artifacts/BlockintoshFilePicker.app/Contents/MacOS/BlockintoshFilePicker'
REQUEST_NAME = re.compile(r'[0-9a-fA-F-]{36}\.request')
MAX_MESSAGE = 128 * 1024
REQUEST_V2 = 0x324B5042  # BPK2, followed by mode, location and filter count.


def extensions_from_filters(filters):
    extensions = []
    unrestricted = not filters
    for value in filters:
        if value in ('*', '*.*'):
            unrestricted = True
            continue
        extension = value.removeprefix('*').removeprefix('.')
        if not re.fullmatch(r'[a-zA-Z0-9]{1,32}', extension):
            raise ValueError('Invalid file-picker extension')
        extensions.append(extension.lower())
    return [] if unrestricted else list(dict.fromkeys(extensions))


def decode_request(data):
    if len(data) < 8 or len(data) > MAX_MESSAGE or len(data) % 2 or not data.endswith(b'\0\0\0\0'):
        raise ValueError('Invalid file-picker request')
    multiple, = struct.unpack_from('<I', data)
    if multiple == REQUEST_V2:
        if len(data) < 24:
            raise ValueError('Invalid file-picker request header')
        _, mode, location, count = struct.unpack_from('<4I', data)
        fields = data[16:].decode('utf-16-le').split('\0')
        if mode not in (0, 1, 2) or location > 9 or len(fields) != count + 5 or fields[-2:] != ['', '']:
            raise ValueError('Invalid file-picker request fields')
        prompt, name, default = fields[:3]
        if default:
            extensions_from_filters([default])
        return {'mode': 'save' if mode == 2 else 'open', 'multiple': mode == 1,
                'location': location, 'prompt': prompt, 'suggestedName': name,
                'defaultExtension': default.removeprefix('.'),
                'extensions': extensions_from_filters(fields[3:-2])}
    if multiple not in (0, 1):
        raise ValueError('Invalid selection mode')
    filters = data[4:].decode('utf-16-le').rstrip('\0').split('\0')
    return {'multiple': bool(multiple), 'extensions': extensions_from_filters([] if filters == [''] else filters)}


def encode_response(paths, multiple=False, *, save=False):
    if not isinstance(paths, list) or len(paths) > (1024 if multiple else 1):
        raise ValueError('Invalid file-picker result')
    windows = []
    for value in paths:
        if not isinstance(value, str) or '\0' in value or not Path(value).is_absolute():
            raise ValueError('The selected file is unavailable')
        path = Path(value)
        if save:
            if not path.parent.is_dir() or (path.exists() and not path.is_file()):
                raise ValueError('The selected save destination is unavailable')
        elif not path.is_file():
            raise ValueError('The selected file is unavailable')
        # Wine maps Z: to the host filesystem, including folders outside C:.
        windows.append('Z:' + value.replace('/', '\\'))
    result = struct.pack('<I', 0) + ('\0'.join(windows) + '\0\0').encode('utf-16-le')
    if len(result) > MAX_MESSAGE:
        raise ValueError('File-picker result too large')
    return result


def serve_request(request, stop, helper, environment=None):
    process = None
    response = request.with_suffix('.response')
    try:
        if request.is_symlink() or request.stat().st_size > MAX_MESSAGE:
            raise ValueError('Invalid file-picker request file')
        payload = decode_request(request.read_bytes())
        process = subprocess.Popen([str(helper)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env=dict(os.environ, **(environment or {})))
        data = json.dumps(payload).encode()
        while True:
            try:
                output, _ = process.communicate(input=data, timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                data = None
                if stop.is_set() or not request.exists():
                    return
        if process.returncode:
            raise RuntimeError('macOS file picker exited unsuccessfully')
        if len(output) > MAX_MESSAGE:
            raise ValueError('File-picker result too large')
        result = encode_response(json.loads(output), payload['multiple'], save=payload.get('mode') == 'save')
    except Exception as error:
        print('macOS file picker:', str(error), flush=True)
        result = struct.pack('<I', 0x80004005) + b'\0\0\0\0'
    finally:
        if process:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            for pipe in (process.stdin, process.stdout, process.stderr):
                if pipe:
                    pipe.close()
    if not stop.is_set() and request.exists():
        temporary = response.with_suffix('.tmp')
        temporary.write_bytes(result)
        temporary.replace(response)


@contextmanager
def native_file_picker(environment, helper=HELPER):
    if not helper.is_file():
        raise RuntimeError('The native macOS file picker is missing. Rebuild or reinstall Blockintosh.')
    with tempfile.TemporaryDirectory(prefix='blockintosh-picker-') as temporary:
        folder = Path(temporary)
        stop = threading.Event()
        def worker():
            handled = set()
            while not stop.wait(0.05):
                for request in sorted(folder.glob('*.request')):
                    if REQUEST_NAME.fullmatch(request.name) and request.name not in handled:
                        handled.add(request.name)
                        serve_request(request, stop, helper, environment)
                        if stop.is_set():
                            return
        thread = threading.Thread(target=worker, name='macOS file picker', daemon=True)
        thread.start()
        env = dict(environment, BOM_FILE_PICKER_DIR='Z:' + str(folder).replace('/', '\\'))
        try:
            yield env
        finally:
            stop.set()
            thread.join(timeout=5)
