import json
from pathlib import Path
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_file_picker as picker


class FilePickerTests(unittest.TestCase):
    def request_v2(self, mode=2, filters=('.mcworld',), name='My world 日本語', extension='mcworld'):
        fields = ['Export', name, extension, *filters, '', '']
        return struct.pack('<4I', picker.REQUEST_V2, mode, 0, len(filters)) + '\0'.join(fields).encode('utf-16-le')

    def test_save_request_preserves_name_prompt_and_default_extension(self):
        self.assertEqual(picker.decode_request(self.request_v2()), {
            'mode': 'save', 'multiple': False, 'location': 0, 'prompt': 'Export',
            'suggestedName': 'My world 日本語', 'defaultExtension': 'mcworld', 'extensions': ['mcworld']})
        self.assertEqual(picker.decode_request(self.request_v2(mode=1))['multiple'], True)
        self.assertEqual(picker.decode_request(self.request_v2(filters=()))['extensions'], [])

    def test_v2_rejects_truncated_header_wrong_count_and_embedded_null(self):
        valid = self.request_v2()
        for message in (valid[:12], valid[:-2], valid[:12] + struct.pack('<I', 100) + valid[16:],
                        self.request_v2(name='world\0injected'), self.request_v2(filters=('.png', '')),
                        self.request_v2(mode=3)):
            with self.subTest(message=message), self.assertRaises(ValueError):
                picker.decode_request(message)

    def test_save_accepts_new_host_path_without_creating_or_truncating_it(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'World 日本語.mcworld'
            response = picker.encode_response([str(path)], save=True)
            self.assertEqual(response[4:].decode('utf-16-le'), 'Z:' + str(path).replace('/', '\\') + '\0\0')
            self.assertFalse(path.exists())
            path.write_bytes(b'existing world')
            picker.encode_response([str(path)], save=True)
            self.assertEqual(path.read_bytes(), b'existing world')
            for invalid in (str(path.parent), str(path / 'missing.mcworld')):
                with self.assertRaises(ValueError):
                    picker.encode_response([invalid], save=True)

    def test_filters_and_multiple_selection(self):
        message = struct.pack('<I', 1) + '.png\0.jpg\0\0'.encode('utf-16-le')
        self.assertEqual(picker.decode_request(message), {'multiple': True, 'extensions': ['png', 'jpg']})
        self.assertEqual(picker.decode_request(struct.pack('<I', 0) + '*\0\0'.encode('utf-16-le')),
                         {'multiple': False, 'extensions': []})

    def test_invalid_requests_are_rejected(self):
        for message in [b'', b'\0' * 7, b'\0' * 9, struct.pack('<I', 3) + b'\0' * 4,
                        struct.pack('<I', 0) + '../png\0\0'.encode('utf-16-le')]:
            with self.subTest(message=message), self.assertRaises(ValueError):
                picker.decode_request(message)

    def test_selected_host_file_keeps_unicode_spaces_and_original_location(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'My skin 日本語.png'
            path.write_bytes(b'fixture')
            response = picker.encode_response([str(path)])
            self.assertEqual(struct.unpack_from('<I', response)[0], 0)
            self.assertEqual(response[4:].decode('utf-16-le'), 'Z:' + str(path).replace('/', '\\') + '\0\0')
            self.assertEqual(path.read_bytes(), b'fixture')
        self.assertEqual(picker.encode_response([]), b'\0' * 8)
        with self.assertRaises(ValueError):
            picker.encode_response(['/missing/skin.png'])

    def test_bridge_publishes_reply_and_removes_private_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            helper = Path(directory) / 'helper'; helper.touch()
            request_data = struct.pack('<I', 0) + '.png\0\0'.encode('utf-16-le')
            with patch.object(picker, 'serve_request') as serve:
                with picker.native_file_picker({}, helper) as environment:
                    folder = Path(environment['BOM_FILE_PICKER_DIR'][2:].replace('\\', '/'))
                    self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
                    request = folder / '01234567-89ab-cdef-0123-456789abcdef.request'
                    request.write_bytes(request_data)
                    deadline = time.monotonic() + 2
                    while not serve.called and time.monotonic() < deadline:
                        time.sleep(0.02)
                    serve.assert_called_once()
                self.assertFalse(folder.exists())

    def test_cancel_returns_successful_empty_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            request = Path(directory) / 'test.request'
            request.write_bytes(struct.pack('<I', 0) + '.png\0\0'.encode('utf-16-le'))
            with patch.object(picker.subprocess, 'Popen') as popen:
                process = popen.return_value
                process.communicate.return_value = (b'[]', b'')
                process.returncode = 0
                process.poll.return_value = 0
                picker.serve_request(request, threading.Event(), Path('/helper'))
                self.assertEqual(request.with_suffix('.response').read_bytes(), b'\0' * 8)

    def test_game_exit_terminates_owned_picker(self):
        with tempfile.TemporaryDirectory() as directory:
            request = Path(directory) / 'test.request'
            request.write_bytes(struct.pack('<I', 0) + '.png\0\0'.encode('utf-16-le'))
            stop = threading.Event(); stop.set()
            with patch.object(picker.subprocess, 'Popen') as popen:
                process = popen.return_value
                process.communicate.side_effect = picker.subprocess.TimeoutExpired('/helper', 0.1)
                process.poll.return_value = None
                picker.serve_request(request, stop, Path('/helper'))
                process.terminate.assert_called_once()
                self.assertFalse(request.with_suffix('.response').exists())


if __name__ == '__main__':
    unittest.main()
