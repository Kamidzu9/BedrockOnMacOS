from pathlib import Path
import hashlib
import io
import json
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_enhancements as features
import launcher_rtx_tuner as tuner


def archive(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as stream:
        for name, value in files.items():
            stream.writestr(name, value)
    return out.getvalue()


def manifest(game, version='1.26.60.1'):
    game.mkdir(exist_ok=True)
    (game / 'AppxManifest.xml').write_text('<Package><Identity Version="' + version + '"/></Package>')


class EnhancementsTests(unittest.TestCase):
    def test_starts_uninstalled_and_rejects_wrong_loader_version_without_network(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(features, 'installed_packs', return_value=[]):
            root = Path(folder)
            snapshot = features.status(root / 'prefix', root / 'game', '1.26.50.1')
            self.assertFalse(any(item['installed'] for item in snapshot['items']))
            self.assertFalse(snapshot['items'][0]['canInstall'])
            with patch.object(features, 'fetch') as fetch, self.assertRaisesRegex(RuntimeError, 'requires Minecraft'):
                features.install(root / 'prefix', root / 'game', '1.26.50.1', 'levilamina')
            fetch.assert_not_called()
            self.assertFalse((root / 'prefix').exists())

    def test_archive_traversal_duplicate_case_and_links_are_rejected(self):
        for files in ({'../evil': b'bad'}, {'/evil': b'bad'}, {'a.dll': b'a', 'A.dll': b'b'}):
            with self.assertRaises(RuntimeError):
                features.zip_files(archive(files))
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as stream:
            entry = zipfile.ZipInfo('link'); entry.external_attr = 0o120777 << 16
            stream.writestr(entry, '../outside')
        with self.assertRaises(RuntimeError):
            features.zip_files(out.getvalue())

    def test_betterrtx_is_profile_scoped_and_overlay_never_writes_originals(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            game, stage, prefix = root / 'game', root / 'ram', root / 'profile'
            manifest(game)
            materials = game / 'data/renderer/materials'; materials.mkdir(parents=True)
            for name in features.MATERIALS:
                (materials / name).write_bytes(b'vanilla')
            stage.mkdir(); (stage / 'data').symlink_to(game / 'data')
            source = root / 'preset.rtpack'; source.write_bytes(archive({n: b'preset' for n in features.MATERIALS}))
            features.install(prefix, game, '1.26.60.1', 'betterrtx', source)
            features.prepare_launch(prefix, game, stage, '/wine', {})
            for name in features.MATERIALS:
                self.assertEqual((materials / name).read_bytes(), b'vanilla')
                self.assertEqual((stage / 'data/renderer/materials' / name).read_bytes(), b'preset')
            self.assertFalse(features.root_for(root / 'other-profile', game, 'betterrtx').exists())
            features.remove(prefix, game, 'betterrtx')
            self.assertTrue(materials.exists())

    def test_invalid_rtpack_leaves_no_installed_state(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'bad.rtpack'; source.write_bytes(archive({'RTXStub.material.bin': b'one'}))
            with self.assertRaisesRegex(RuntimeError, 'all three'):
                features.install(root / 'prefix', root / 'game', '1.26.60.1', 'betterrtx', source)
            self.assertFalse(features.root_for(root / 'prefix', root / 'game', 'betterrtx').exists())

    def test_loader_patches_only_the_ram_image_and_uses_complete_dependencies(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve(); game, ram, prefix = root / 'game', root / 'ram', root / 'prefix'
            manifest(game); ram.mkdir()
            (game / 'Minecraft.Windows.exe').write_bytes(b'encrypted')
            (ram / 'Minecraft.Windows.exe').write_bytes(b'decrypted')
            original_manifest = (game / 'AppxManifest.xml').read_bytes()
            (ram / 'AppxManifest.xml').symlink_to(game / 'AppxManifest.xml')
            def payload(destination):
                features.write_files(destination, {'PeEditor.exe': b'editor', 'PreLoader.dll': b'loader',
                    'mods/LeviLamina/manifest.json': b'{}', 'bedrock_runtime_data': b'data'})
            with patch.object(features, 'levi_payload', side_effect=payload):
                features.install(prefix, game, '1.26.60.1', 'levilamina')
            with patch.object(features.subprocess, 'run') as run:
                features.prepare_launch(prefix, game, ram, '/wine', {})
                self.assertEqual(run.call_args.kwargs['cwd'], ram)
                self.assertIn('--inplace', run.call_args.args[0])
            self.assertEqual((game / 'Minecraft.Windows.exe').read_bytes(), b'encrypted')
            self.assertTrue((ram / 'mods/LeviLamina/manifest.json').is_file())
            # Dependencies can be large. Keep them in the profile rather than
            # consuming the licensed executable's small RAM staging volume.
            self.assertTrue((ram / 'PreLoader.dll').is_symlink())
            self.assertEqual((ram / 'PreLoader.dll').read_bytes(), b'loader')
            self.assertFalse((ram / 'Minecraft.Windows.exe').is_symlink())
            self.assertFalse((ram / 'AppxManifest.xml').is_symlink())
            (ram / 'AppxManifest.xml').write_bytes(b'loader changes the display name')
            self.assertEqual((game / 'AppxManifest.xml').read_bytes(), original_manifest)

    def test_loader_refuses_patch_when_ram_scratch_is_insufficient(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve(); game, ram, prefix = root / 'game', root / 'ram', root / 'prefix'
            manifest(game); ram.mkdir(); (ram / 'Minecraft.Windows.exe').write_bytes(b'licensed')
            def payload(destination):
                features.write_files(destination, {'PeEditor.exe': b'editor', 'PreLoader.dll': b'loader'})
            with patch.object(features, 'levi_payload', side_effect=payload):
                features.install(prefix, game, '1.26.60.1', 'levilamina')
            with patch.object(features.shutil, 'disk_usage', return_value=type('Usage', (), {'free': 0})()), \
                    patch.object(features.subprocess, 'run') as run:
                with self.assertRaisesRegex(RuntimeError, 'temporary RAM disk'):
                    features.prepare_launch(prefix, game, ram, '/wine', {})
                run.assert_not_called()

    def test_tuning_uses_originals_for_repeat_passes_and_restores_on_remove(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve(); prefix, game, pack = root / 'prefix', root / 'game', root / 'pack'
            pack.mkdir(); (pack / 'fogs').mkdir()
            fog = pack / 'fogs/air.json'; fog.write_text('{"minecraft:fog_settings":{"distance":{"air":{"fog_start":10,"fog_end":100}}}}')
            texture = pack / 'a.texture_set.json'
            texture.write_text('{"minecraft:texture_set":{"metalness_emissive_roughness":[5,20,100]}}')
            originals = {p: p.read_bytes() for p in (fog, texture)}
            record = dict(id='pack', name='Test', path=str(pack), kind='resource_packs', uuid='identity', edition='release')
            with patch.object(features, 'installed_packs', return_value=[record]):
                features.install(prefix, game, '1.26.60.1', 'vanillartx-tuner')
                for _ in range(2):
                    features.tune(prefix, game, 'pack', 2, 2, 0.5)
                    self.assertEqual(json.loads(texture.read_text())['minecraft:texture_set']['metalness_emissive_roughness'], [5,40,50])
                    self.assertEqual(json.loads(fog.read_text())['minecraft:fog_settings']['distance']['air']['fog_end'], 200)
                features.remove(prefix, game, 'vanillartx-tuner')
            for path, original in originals.items():
                self.assertEqual(path.read_bytes(), original)

    def test_png_tuning_preserves_metalness_and_alpha(self):
        def chunk(kind, data):
            return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
        source = b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(bytes([0,10,20,100,77])))+chunk(b'IEND',b'')
        result = tuner.tune_png(source,2,0.5)
        offset = result.index(b'IDAT')
        size = struct.unpack_from('>I', result, offset-4)[0]
        self.assertEqual(zlib.decompress(result[offset+4:offset+4+size]), bytes([0,10,40,50,77]))

    def test_links_in_optional_install_locations_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve(); prefix = root / 'prefix'; prefix.mkdir()
            outside = root / 'outside'; outside.mkdir()
            (prefix / '.blockintosh-enhancements').symlink_to(outside)
            with self.assertRaisesRegex(RuntimeError, 'symbolic links'):
                features.install(prefix, root / 'game', '1.26.60.1', 'vanillartx-tuner')
