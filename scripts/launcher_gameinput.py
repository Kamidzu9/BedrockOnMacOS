"""Read the licensed GameInput MSI as an archive, without executing MSI actions.

Only the File/Component/Directory tables and embedded cabinets are needed. CFB
streams are handled by olefile; macOS libarchive (bsdtar) decompresses cabinets.
MSI storage format: https://learn.microsoft.com/en-us/windows/win32/msi/database
"""
from pathlib import Path, PureWindowsPath
import re
import struct
import subprocess
import tempfile


def decode_stream_name(name):
    alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz._'
    result = []
    for character in name:
        value = ord(character)
        if 0x3800 <= value < 0x4800:
            value -= 0x3800
            result.extend((alphabet[value & 63], alphabet[value >> 6]))
        elif 0x4800 <= value < 0x4840:
            result.append(alphabet[value - 0x4800])
        elif value != 0x4840:
            result.append(character)
    return ''.join(result)


class MsiPayload:
    """A narrow, read-only MSI table reader; unsupported packages fail closed."""
    def __init__(self, streams):
        self.streams = streams
        pool, data = streams['_StringPool'], streams['_StringData']
        if len(pool) < 4 or len(pool) % 4:
            raise ValueError('Invalid MSI string pool')
        low, high = struct.unpack_from('<HH', pool)
        self.string_width = 3 if high & 0x8000 else 2
        codepage = low | ((high & 0x7fff) << 16)
        encoding = {0: 'cp1252', 65001: 'utf-8', 1200: 'utf-16le'}.get(codepage, f'cp{codepage}')
        self.strings = ['']
        position, offset = 4, 0
        while position < len(pool):
            length, refs = struct.unpack_from('<HH', pool, position)
            position += 4
            if not length and refs:
                low_length, high_length = struct.unpack_from('<HH', pool, position)
                length = low_length | (high_length << 16)
                position += 4
            if offset + length > len(data):
                raise ValueError('Truncated MSI string data')
            self.strings.append(data[offset:offset + length].decode(encoding))
            offset += length
        if offset != len(data):
            raise ValueError('Invalid MSI string data length')

    def table(self, name, schema):
        data = self.streams[name]
        widths = [self.string_width if kind == 's' else kind for kind in schema]
        if len(data) % sum(widths):
            raise ValueError('Invalid MSI ' + name + ' table')
        rows = [[] for _ in range(len(data) // sum(widths))]
        offset = 0
        for kind, width in zip(schema, widths):
            for row in rows:
                value = int.from_bytes(data[offset:offset + width], 'little')
                offset += width
                row.append(self.strings[value] if kind == 's' else value ^ (1 << (width * 8 - 1)))
        return rows

    def files(self):
        directories = {key: (parent, name.split(':', 1)[0].split('|')[-1])
                       for key, parent, name in self.table('Directory', ['s'] * 3)}
        components = {row[0]: row[2] for row in self.table('Component', ['s', 's', 's', 2, 's', 's'])}
        result = {}
        destinations = set()
        for row in self.table('File', ['s', 's', 's', 4, 's', 's', 2, 4]):
            identifier, component, filename, size = row[:4]
            directory, parts, visited = components[component], [], set()
            while directory:
                if directory in visited:
                    raise ValueError('Cyclic MSI directory table')
                visited.add(directory)
                directory, part = directories[directory]
                if part.casefold() == 'microsoft gameinput':
                    break
                parts.insert(0, part)
            else:
                continue  # Windows Kits catalogs are not part of the input runtime.
            parts.append(filename.split('|')[-1])
            if not parts or parts[0] not in ('x64', 'x86'):
                raise ValueError('Unsupported GameInput architecture directory')
            if any(not part or PureWindowsPath(part).name != part or part in ('.', '..')
                   or ':' in part or '/' in part for part in parts):
                raise ValueError('Unsafe GameInput payload path')
            destination = Path(*parts)
            if destination.as_posix().casefold() in destinations or not re.fullmatch(r'[\w.-]+', identifier):
                raise ValueError('Invalid or duplicate GameInput file')
            if not 0 < size <= 64 * 1024 * 1024:
                raise ValueError('Invalid GameInput file size')
            result[identifier] = (destination, size)
            destinations.add(destination.as_posix().casefold())
        if Path('x64/GameInputRedist.dll') not in {path for path, _ in result.values()}:
            raise ValueError('The licensed MSI contains no x64 GameInputRedist.dll')
        return result


def extract_payload(installer, destination):
    """Extract and verify every GameInput file before the prefix is modified."""
    try:
        import olefile
        with olefile.OleFileIO(installer) as package:
            streams = {decode_stream_name(name[0]): package.openstream(name).read()
                       for name in package.listdir() if len(name) == 1}
        files = MsiPayload(streams).files()
        remaining = dict(files)
        destination = Path(destination)
        with tempfile.TemporaryDirectory(prefix='gameinput-cabinets-') as temporary:
            for index, data in enumerate(streams.values()):
                if not data.startswith(b'MSCF'):
                    continue
                cabinet = Path(temporary) / f'{index}.cab'
                cabinet.write_bytes(data)
                listing = subprocess.run(['/usr/bin/tar', '-tf', str(cabinet)], check=True,
                                         capture_output=True, timeout=30).stdout.decode('utf-8').splitlines()
                for identifier in listing:
                    if identifier not in remaining:
                        continue
                    path, size = remaining.pop(identifier)
                    contents = subprocess.run(['/usr/bin/tar', '-xOf', str(cabinet), '--', identifier],
                                              check=True, capture_output=True, timeout=30).stdout
                    if len(contents) != size:
                        raise ValueError('GameInput cabinet file size does not match the MSI')
                    target = destination / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(contents)
        if remaining:
            raise ValueError('GameInput cabinet is missing required files')
        return [path for path, _ in files.values()]
    except (ImportError, OSError, ValueError, KeyError, IndexError, LookupError, struct.error,
            subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise RuntimeError('Could not extract the licensed GameInput payload: ' + str(error)) from error
