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
sys.path.insert(0, str(Path(__file__).resolve().parent))
from levilamina_fixture import offline_index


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
    def setUp(self):
        # a LeviLamina release index on disk: nothing here asks GitHub
        index = offline_index(); index.__enter__(); self.addCleanup(index.__exit__, None, None, None)

    def test_starts_uninstalled_and_rejects_wrong_loader_version_without_network(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(features, 'installed_packs', return_value=[]):
            root = Path(folder)
            snapshot = features.status(root / 'prefix', root / 'game', '1.26.50.1')
            self.assertFalse(any(item['installed'] for item in snapshot['items']))
            self.assertFalse(snapshot['items'][0]['canInstall'])
            with patch.object(features, 'fetch') as fetch, self.assertRaisesRegex(RuntimeError, 'No LeviLamina release supports Minecraft 1.26.50.1'):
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
            # disabled, a launch leaves the game's own materials; enabled again, the preset is back
            features.set_enabled(prefix, game, 'betterrtx', False)
            self.assertFalse(next(i for i in features.status(prefix, game, '1.26.60.1')['items'] if i['id'] == 'betterrtx')['enabled'])
            fresh = root / 'ram2'; fresh.mkdir(); (fresh / 'data').symlink_to(game / 'data')
            features.prepare_launch(prefix, game, fresh, '/wine', {})
            self.assertEqual((fresh / 'data/renderer/materials' / features.MATERIALS[0]).read_bytes(), b'vanilla')
            features.set_enabled(prefix, game, 'betterrtx', True)
            features.prepare_launch(prefix, game, fresh, '/wine', {})
            self.assertEqual((fresh / 'data/renderer/materials' / features.MATERIALS[0]).read_bytes(), b'preset')
            # another preset replaces it in place, named in the status, keeping the off state
            features.set_enabled(prefix, game, 'betterrtx', False)
            with self.assertRaisesRegex(RuntimeError, 'Remove the existing'):
                features.install(prefix, game, '1.26.60.1', 'betterrtx', source)
            other = root / 'Golden Hour.rtpack'; other.write_bytes(archive({n: b'golden' for n in features.MATERIALS}))
            features.install(prefix, game, '1.26.60.1', 'betterrtx', other, replace=True)
            item = next(i for i in features.status(prefix, game, '1.26.60.1')['items'] if i['id'] == 'betterrtx')
            self.assertEqual((item['preset'], item['enabled']), ('Golden Hour', False))
            features.set_enabled(prefix, game, 'betterrtx', True)
            again = root / 'ram3'; again.mkdir(); (again / 'data').symlink_to(game / 'data')
            features.prepare_launch(prefix, game, again, '/wine', {})
            self.assertEqual((again / 'data/renderer/materials' / features.MATERIALS[0]).read_bytes(), b'golden')
            # a bad preset leaves the installed one as it was
            bad = root / 'bad.rtpack'; bad.write_bytes(archive({features.MATERIALS[0]: b'x'}))
            with self.assertRaises(RuntimeError):
                features.install(prefix, game, '1.26.60.1', 'betterrtx', bad, replace=True)
            self.assertEqual(next(i for i in features.status(prefix, game, '1.26.60.1')['items'] if i['id'] == 'betterrtx')['preset'], 'Golden Hour')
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
            def payload(destination, release):
                features.write_files(destination, {'PeEditor.exe': b'editor', 'PreLoader.dll': b'loader',
                    'mods/LeviLamina/manifest.json': b'{}', 'bedrock_runtime_data': b'data',
                    'mods/arke/manifest.json': b'{}', 'mods/arke/arke.dll': b'arke'})
            with patch.object(features, 'levi_payload', side_effect=payload):
                features.install(prefix, game, '1.26.60.5', 'levilamina')
            with patch.object(features.subprocess, 'run') as run:
                features.prepare_launch(prefix, game, ram, '/wine', {})
                self.assertEqual(run.call_args.kwargs['cwd'], ram)
                self.assertIn('--inplace', run.call_args.args[0])
            self.assertEqual((game / 'Minecraft.Windows.exe').read_bytes(), b'encrypted')
            self.assertTrue((ram / 'mods/LeviLamina/manifest.json').is_file())
            # an installed mod is one linked folder: what it saves beside itself (shader packs, settings) is kept
            self.assertTrue((ram / 'mods/arke').is_symlink())
            self.assertFalse((ram / 'mods/LeviLamina').is_symlink())
            (ram / 'mods/arke/shaderpacks').mkdir()
            (ram / 'mods/arke/config.json').write_text('{}')
            kept = features.root_for(prefix, game, 'levilamina') / 'payload/mods/arke'
            self.assertTrue((kept / 'shaderpacks').is_dir() and (kept / 'config.json').is_file())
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
            def payload(destination, release):
                features.write_files(destination, {'PeEditor.exe': b'editor', 'PreLoader.dll': b'loader'})
            with patch.object(features, 'levi_payload', side_effect=payload):
                features.install(prefix, game, '1.26.60.5', 'levilamina')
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
                # the applied values are kept for the controls to start from
                saved = features.saved_tuning(prefix, game)['pack']
                self.assertEqual((saved['fog'], saved['emissivity'], saved['roughness']), (2, 2, 0.5))
                self.assertEqual(features.status(prefix, game, '1.26.60.1')['packs'][0]['tuning']['roughness'], 0.5)
                # disabled: the originals are back and tuning waits; enabled: tuned again with the saved values
                features.set_enabled(prefix, game, 'vanillartx-tuner', False)
                for path, original in originals.items():
                    self.assertEqual(path.read_bytes(), original)
                with self.assertRaisesRegex(RuntimeError, 'disabled'):
                    features.tune(prefix, game, 'pack', 1, 1, 1)
                features.set_enabled(prefix, game, 'vanillartx-tuner', True)
                self.assertEqual(json.loads(texture.read_text())['minecraft:texture_set']['metalness_emissive_roughness'], [5,40,50])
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


class RTXWorldTests(unittest.TestCase):
    def test_worlds_with_an_active_raytraced_pack_are_listed_newest_first(self):
        import os
        with tempfile.TemporaryDirectory() as folder:
            folder = str(Path(folder).resolve())
            root = Path(folder) / 'com.mojang'
            def pack(where, uuid, name, raytraced):
                where.mkdir(parents=True)
                manifest = {'header': {'uuid': uuid, 'name': name}}
                if raytraced:
                    manifest['capabilities'] = ['raytraced']
                (where / 'manifest.json').write_text(json.dumps(manifest))
            pack(root / 'resource_packs/shared', 'aaaa', '\u00a7aShared RTX', True)
            pack(root / 'resource_packs/plain', 'bbbb', 'Plain', False)
            def world(name, active, inner=None, modified=0):
                w = root / 'minecraftWorlds' / name
                (w / 'db').mkdir(parents=True)
                (w / 'level.dat').write_bytes(b'x')
                (w / 'levelname.txt').write_text(name)
                (w / 'world_resource_packs.json').write_text(json.dumps([{'pack_id': i} for i in active]))
                if inner:
                    pack(w / 'resource_packs/inner', inner, 'Inner RTX', True)
                os.utime(w / 'level.dat', (modified, modified))
            world('Shared', ['AAAA'], modified=100)
            world('Inside', ['cccc'], inner='cccc', modified=200)
            world('Plain', ['bbbb'], modified=300)
            with patch.object(features, 'content_roots', return_value=[root]), \
                    patch('launcher_content.content_roots', return_value=[root]):
                found = features.rtx_worlds(folder)
            self.assertEqual([(w['name'], w['packs']) for w in found], [('Inside', ['Inner RTX']), ('Shared', ['Shared RTX'])])
            # the tuner can change the RTX pack a world carries, named with its world; plain world packs stay out
            plain = root / 'minecraftWorlds/Inside/resource_packs/plain'
            plain.mkdir(parents=True)
            (plain / 'manifest.json').write_text(json.dumps({'header': {'uuid': 'dddd', 'name': 'Plain'}}))
            with patch.object(features, 'installed_packs', return_value=[]), \
                    patch('launcher_content.content_roots', return_value=[root]):
                names = [p['name'] for p in features.tunable_packs(folder)]
            self.assertEqual(names, ['Inner RTX · Inside'])


class ModInstallTests(unittest.TestCase):
    def test_mods_install_from_zip_or_folder_beside_levilamina(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            game, prefix = root / 'game', root / 'profile'
            manifest(game)
            receipt = features.root_for(prefix, game, 'levilamina')
            (receipt / 'payload/mods/LeviLamina').mkdir(parents=True)
            (receipt / 'receipt.json').write_text('{}')
            mods = receipt / 'payload/mods'
            mod = {'name': 'arke', 'entry': 'arke.dll', 'type': 'native', 'version': '0.1.0', 'platform': 'client'}
            # a zip with the mod in a folder of its own, plus macOS clutter
            zipped = root / 'arke-0.1.0.zip'
            zipped.write_bytes(archive({'arke-0.1.0/arke/manifest.json': json.dumps(mod).encode(),
                                        'arke-0.1.0/arke/arke.dll': b'dll', '__MACOSX/arke/._arke.dll': b'x'}))
            self.assertEqual([c['mods'] for c in features.mod_candidates(root)], [['arke']])
            features.install_mod(prefix, game, zipped)
            self.assertEqual((mods / 'arke/arke.dll').read_bytes(), b'dll')
            self.assertEqual([m['name'] for m in features.installed_mods(prefix, game)], ['arke'])
            # a newer one replaces it; a folder works too, with the manifest at its top
            newer = root / 'newer'; newer.mkdir()
            (newer / 'manifest.json').write_text(json.dumps({**mod, 'version': '0.2.0'}))
            (newer / 'arke.dll').write_bytes(b'dll2')
            features.install_mod(prefix, game, newer)
            self.assertEqual(((mods / 'arke/arke.dll').read_bytes(), features.installed_mods(prefix, game)[0]['version']), (b'dll2', '0.2.0'))
            # server plugins, missing entries and archives without a mod are refused
            for files, message in (({'p/manifest.json': json.dumps({**mod, 'name': 'srv', 'platform': 'server'}).encode(),
                                     'p/arke.dll': b'x'}, 'server plugin'),
                                   ({'manifest.json': json.dumps(mod).encode()}, 'not in the mod'),
                                   ({'readme.txt': b'hi'}, 'No LeviLamina mod')):
                bad = root / 'bad.zip'; bad.write_bytes(archive(files))
                with self.assertRaisesRegex(RuntimeError, message):
                    features.install_mod(prefix, game, bad)
            features.remove_mod(prefix, game, 'arke')
            self.assertEqual(features.installed_mods(prefix, game), [])
            with self.assertRaises(RuntimeError):
                features.remove_mod(prefix, game, 'LeviLamina')


class ModSessionTests(unittest.TestCase):
    def test_worlds_saved_during_a_levilamina_session_are_listed_with_its_mods(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve(); game, prefix = root / 'game', root / 'profile'
            manifest(game)
            levi = features.root_for(prefix, game, 'levilamina')
            (levi / 'payload/mods/arke').mkdir(parents=True)
            (levi / 'receipt.json').write_text('{}')
            (levi / 'payload/mods/arke/manifest.json').write_text(json.dumps({'name': 'arke', 'entry': 'arke.dll', 'type': 'native'}))
            played = {'id': 'w1', 'name': 'Played', 'path': str(root / 'w1'), 'modified': 0}
            other = {'id': 'w2', 'name': 'Other', 'path': str(root / 'w2'), 'modified': 0}
            session = features.begin_mod_session(prefix, game)
            self.assertEqual(session['mods'], ['arke'])
            played['modified'] = session['start'] + 30
            other['modified'] = session['start'] - 3600
            with patch.object(features, 'worlds', return_value=[played, other]):
                features.end_mod_session(prefix, game, session, session['start'] + 60)
                # later played without mods: still listed, with its own latest activity
                played['modified'] = session['start'] + 7200
                found = features.modded_worlds(prefix, game)
            self.assertEqual([(w['name'], w['mods'], w['sessions']) for w in found], [('Played', ['arke'], 1)])
            self.assertEqual(found[0]['modified'], session['start'] + 7200)
            features.set_enabled(prefix, game, 'levilamina', False)
            self.assertIsNone(features.begin_mod_session(prefix, game))


class InstalledOnTests(unittest.TestCase):
    def test_levilamina_on_another_build_is_reported_with_that_builds_version(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve(); prefix = root / 'profile'
            older, newer = root / 'older', root / 'newer'
            manifest(older, '1.26.60.5'); manifest(newer, '1.26.63.1')
            levi = features.root_for(prefix, older, 'levilamina'); levi.mkdir(parents=True)
            (levi / 'receipt.json').write_text(json.dumps({'gameVersion': '1.26.60.5'}))
            item = features.status(prefix, newer, '1.26.63.1')['items'][0]
            self.assertEqual((item['installed'], item['canInstall'], item['installedOn']), (False, False, ['1.26.60.5']))
