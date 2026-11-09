from pathlib import Path
import hashlib
import json
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_arke_bridge as bridge


def fixture():
    data = bytearray(0x1200)
    data[:2] = b'MZ'
    struct.pack_into('<I', data, 0x3c, 0x80)
    data[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<HH', data, 0x84, 0x8664, 1)
    struct.pack_into('<H', data, 0x94, 240)
    opt = 0x98
    struct.pack_into('<H', data, opt, 0x20b)
    struct.pack_into('<II', data, opt + 120, 0x1000, 40)
    struct.pack_into('<IIII', data, opt + 240 + 8, 0x1000, 0x1000, 0x1000, 0x200)
    struct.pack_into('<IIIII', data, 0x200, 0x1040, 0, 0, 0x1080, 0x1040)
    data[0x280:0x28e] = b'LeviLamina.dll\0'
    position = 0x300
    for index, name in enumerate((bridge.HOOK, bridge.HOOK_EX, bridge.UNHOOK)):
        struct.pack_into('<Q', data, 0x240 + index * 8, position - 0x200 + 0x1000)
        encoded = b'\0\0' + name.encode() + b'\0'
        data[position:position + len(encoded)] = encoded
        position += len(encoded)
    return bytes(data)


class ArkeBridgeTests(unittest.TestCase):
    def test_redirect_changes_only_import_module_name(self):
        original = fixture()
        patched = bridge.redirected(original)
        imports = bridge.imports(patched)
        self.assertEqual(imports[0][0], bridge.PROXY)
        self.assertEqual(imports[0][2], [bridge.HOOK, bridge.HOOK_EX, bridge.UNHOOK])
        self.assertEqual(patched[:0x280], original[:0x280])
        self.assertEqual(patched[0x28e:], original[0x28e:])
        self.assertEqual(len(patched), len(original))

    def test_malformed_and_wrong_architecture_are_rejected(self):
        for data in (b'', b'MZ', fixture()[:0x250]):
            with self.assertRaises(RuntimeError):
                bridge.redirected(data)
        data = bytearray(fixture())
        struct.pack_into('<H', data, 0x84, 0xaa64)
        with self.assertRaises(RuntimeError):
            bridge.redirected(data)

    def test_debug_overlay_does_not_modify_profile_even_through_linked_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            profile = root / 'profile/mods/arke'
            profile.mkdir(parents=True)
            original = fixture()
            (profile / 'arke.dll').write_bytes(original)
            stage = root / 'ram'
            stage.mkdir()
            (stage / 'mods').symlink_to(profile.parent, target_is_directory=True)
            payload = root / 'artifacts/arke-bridge'
            payload.mkdir(parents=True)
            (payload / bridge.PROXY).write_bytes(b'proxy')
            (root / 'arke-bridge-debug.json').write_text(json.dumps({
                'enabled': True, 'proxySHA256': hashlib.sha256(b'proxy').hexdigest()}))
            env = {'BOM_LAUNCH_LOG': str(root / 'logs/launch.log')}
            with patch.object(bridge, 'ROOT', root), patch.object(bridge, 'ARKE_010_SHA256', hashlib.sha256(original).hexdigest()):
                self.assertFalse(bridge.prepare(stage, 'd3dmetal', env))
                self.assertFalse(bridge.prepare(stage, 'fex-mullion', {'BOM_ARKE_EC_BRIDGE': '0'}))
                self.assertTrue(bridge.prepare(stage, 'fex-vkd3d', env))
            self.assertEqual((profile / 'arke.dll').read_bytes(), original)
            self.assertFalse((stage / 'mods/arke/arke.dll').is_symlink())
            self.assertEqual(bridge.imports((stage / 'mods/arke/arke.dll').read_bytes())[0][0], bridge.PROXY)
            self.assertEqual(env['BOM_ARKE_BRIDGE_LOG'], 'Z:' + str(root / 'logs/launch.arke-bridge.log').replace('/', '\\'))

    def test_unknown_arke_stops_before_writing_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / 'ram'
            (stage / 'mods/arke').mkdir(parents=True)
            arke = stage / 'mods/arke/arke.dll'
            arke.write_bytes(b'unknown-version')
            (root / 'arke-bridge-debug.json').write_text('{"enabled": true}')
            with patch.object(bridge, 'ROOT', root), self.assertRaisesRegex(RuntimeError, 'Arke 0.1.0'):
                bridge.prepare(stage, 'fex-mullion', {})
            self.assertEqual(arke.read_bytes(), b'unknown-version')
            self.assertFalse((stage / bridge.PROXY).exists())


if __name__ == '__main__':
    unittest.main()
