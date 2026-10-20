"""Profile isolation, world round-trips, and archive boundary regressions."""
import json
import os
from pathlib import Path
import plistlib
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_content as content
import launcher_profiles as profiles
import launcher_shortcuts as shortcuts


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.scope = patch.object(profiles, 'DATA', Path(self.temp.name))
        self.scope.start(); self.addCleanup(self.scope.stop)

    def test_same_names_have_distinct_prefixes_and_namespaces(self):
        a = profiles.create_profile('Player / One')
        b = profiles.create_profile('Player / One')
        self.assertNotEqual(a['id'], b['id'])
        self.assertNotEqual(a['prefixes']['mcsoda-x64'], b['prefixes']['mcsoda-x64'])
        self.assertNotEqual(profiles.profile_environment(a['id'])['BOM_XODUS_PROFILE'],
                            profiles.profile_environment(b['id'])['BOM_XODUS_PROFILE'])
        self.assertFalse(Path(a['prefixes']['mcsoda-x64']).exists())
        profiles.rename_profile(a['id'], 'Renamed')
        self.assertEqual(profiles.find_profile(a['id'])['name'], 'Renamed')

    def test_prefix_saved_under_the_former_engine_name_is_adopted_once(self):
        record = profiles.create_profile('Veteran')
        legacy = Path(record['prefixes'][profiles.LEGACY_ENGINE])
        world = legacy / 'drive_c/users/crossover/AppData/Roaming/Minecraft Bedrock/Users/12345/minecraftWorlds/Save'
        world.mkdir(parents=True)
        (world / 'level.dat').write_bytes(b'world')
        (legacy / 'system.reg').write_text('WINE REGISTRY Version 2\n')

        adopted = profiles.find_profile(record['id'])
        current = Path(adopted['prefixes'][profiles.ENGINE])
        self.assertFalse(legacy.exists())
        self.assertEqual((current / world.relative_to(legacy) / 'level.dat').read_bytes(), b'world')
        self.assertTrue((current / 'system.reg').is_file())

        # A prefix already under the current name wins; the stale legacy folder
        # is left in place rather than merged into live player data.
        legacy.mkdir()
        (legacy / 'system.reg').write_text('stale\n')
        profiles.find_profile(record['id'])
        self.assertTrue(legacy.is_dir())
        self.assertEqual((current / 'system.reg').read_text(), 'WINE REGISTRY Version 2\n')

    def test_a_symlinked_legacy_prefix_is_never_adopted(self):
        record = profiles.create_profile('Linked')
        legacy = Path(record['prefixes'][profiles.LEGACY_ENGINE])
        outside = Path(self.temp.name) / 'outside'
        outside.mkdir()
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.symlink_to(outside, target_is_directory=True)
        profiles.find_profile(record['id'])
        self.assertTrue(legacy.is_symlink())
        self.assertFalse(Path(record['prefixes'][profiles.ENGINE]).exists())

    def test_default_preserves_home_and_clears_inherited_namespace(self):
        with patch.dict(os.environ, {'BOM_XODUS_PROFILE': 'wrong-parent-scope', 'HOME': '/example/home'}):
            env = profiles.profile_environment('default')
        self.assertEqual(env['HOME'], '/example/home')
        self.assertNotIn('BOM_XODUS_PROFILE', env)
        self.assertIn('artifacts/minecraft-probe-prefix', profiles.find_profile('default')['prefixes']['mcsoda-x64'])

    def test_invalid_profiles_and_names_cannot_create_paths(self):
        with self.assertRaises(RuntimeError): profiles.find_profile('../outside')
        for name in ('', 'bad\nname', 'a' * 41):
            with self.assertRaises(RuntimeError): profiles.create_profile(name)
        self.assertEqual(len(profiles.profiles()), 1)


class ContentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.prefix = self.root / 'prefix'
        self.shared = self.prefix / 'drive_c/users/steamuser/AppData/Roaming/Minecraft Bedrock/Users/Shared/games/com.mojang'
        (self.shared / 'minecraftpe').mkdir(parents=True)
        (self.shared / 'minecraftpe/options.txt').write_text('gfx_vsync:0')
        self.world = self.shared / 'minecraftWorlds/original'
        (self.world / 'db').mkdir(parents=True)
        (self.world / 'level.dat').write_bytes(b'level-fixture')
        (self.world / 'levelname.txt').write_text('My Test World')
        (self.world / 'db/data.ldb').write_bytes(b'world-fixture')

    def archive(self, name, entries):
        path = self.root / name
        with zipfile.ZipFile(path, 'w') as archive:
            for key, value in entries: archive.writestr(key, value)
        return path

    def test_world_export_import_roundtrip_never_replaces_original(self):
        destination = self.root / 'backup.mcworld'
        content.export_world(self.prefix, 'original', destination)
        with zipfile.ZipFile(destination) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read('db/data.ldb'), b'world-fixture')
        paths = content.import_content(self.prefix, destination)
        self.assertEqual(len(paths), 1)
        self.assertNotEqual(Path(paths[0]), self.world)
        self.assertEqual((Path(paths[0]) / 'db/data.ldb').read_bytes(), b'world-fixture')
        self.assertEqual((self.world / 'level.dat').read_bytes(), b'level-fixture')
        with self.assertRaises(RuntimeError): content.export_world(self.prefix, 'original', destination)
        with self.assertRaises(RuntimeError): content.export_world(self.prefix, '../outside', self.root / 'outside.mcworld')

    def test_signed_in_worlds_use_latest_account_but_packs_are_shared(self):
        account = self.shared.parents[2] / '12345/games/com.mojang'
        (account / 'minecraftpe').mkdir(parents=True)
        options = account / 'minecraftpe/options.txt'
        options.write_text('gfx_vsync:0')
        os.utime(options, ns=(2_000_000_000_000_000_000, 2_000_000_000_000_000_000))
        self.assertEqual(content.active_content(self.prefix), account)
        self.assertEqual(content.content_destination(self.prefix, 'minecraftWorlds'), account / 'minecraftWorlds')
        self.assertEqual(content.content_destination(self.prefix, 'resource_packs'), self.shared / 'resource_packs')

    def test_unsafe_archives_leave_no_imported_content(self):
        for name in ('../outside', '/absolute', 'C:/drive', 'back\\slash', 'folder/../../outside'):
            with self.subTest(name=name):
                archive = self.archive('bad.mcworld', [(name, 'bad')])
                with self.assertRaises(RuntimeError): content.import_content(self.prefix, archive)
        link = zipfile.ZipInfo('link'); link.create_system = 3; link.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive = self.archive('link.mcworld', [(link, '/outside')])
        with self.assertRaises(RuntimeError): content.import_content(self.prefix, archive)
        self.assertEqual([p.name for p in (self.shared / 'minecraftWorlds').iterdir()], ['original'])
        self.assertFalse(any(self.shared.glob('.import-*')))

    def test_case_collisions_and_size_budget_rejected(self):
        archive = self.archive('duplicate.mcworld', [('Name', 'a'), ('name', 'b')])
        with self.assertRaises(RuntimeError): content.import_content(self.prefix, archive)
        archive = self.archive('large.mcworld', [('level.dat', 'large')])
        with patch.object(content, 'MAX_ARCHIVE_BYTES', 1):
            with self.assertRaises(RuntimeError): content.import_content(self.prefix, archive)

    def test_nested_addon_pack_is_classified(self):
        manifest = {'header': {'name': 'Example'}, 'modules': [{'type': 'data'}]}
        pack = self.archive('inside.mcpack', [('manifest.json', json.dumps(manifest)), ('functions/test.mcfunction', 'say hello')])
        addon = self.archive('example.mcaddon', [('inside.mcpack', pack.read_bytes())])
        output = content.import_content(self.prefix, addon)
        self.assertEqual(Path(output[0]).parent, self.shared / 'behavior_packs')
        self.assertTrue((Path(output[0]) / 'functions/test.mcfunction').is_file())

    def test_commented_pack_import_listing_and_duplicate_detection(self):
        manifest = {'header': {'name': 'Developer Art', 'uuid': 'commented-pack',
                               'description': 'https://example.com/pack /* literal */ "quoted" \\path'},
                    'modules': [{'type': 'resources'}], 'subpacks': []}
        text = json.dumps(manifest, ensure_ascii=False, indent=2).replace(
            '"subpacks": []', '"subpacks": [\n// {"folder_name": "disabled"},\n]')
        data = ('\ufeff/* Pack author comment */\n' + text + '\n// End of manifest').replace('\n', '\r\n').encode('utf-8')
        source = self.archive('commented.mcpack', [('manifest.json', data), ('textures/example.txt', 'texture')])
        destination = Path(content.import_content(self.prefix, source)[0])
        self.assertEqual(destination.parent, self.shared / 'resource_packs')
        self.assertEqual((destination / 'manifest.json').read_bytes(), data)
        pack = content.installed_packs(self.prefix)[0]
        self.assertEqual(pack['name'], manifest['header']['name'])
        self.assertEqual(pack['description'], manifest['header']['description'])
        self.assertEqual(pack['uuid'], 'commented-pack')
        with self.assertRaisesRegex(RuntimeError, 'UUID is already installed'):
            content.import_content(self.prefix, source)
        self.assertEqual(len(list(destination.parent.iterdir())), 1)
        content.remove_pack(self.prefix, str(destination), 'release')
        self.assertFalse(destination.exists())

    def test_nested_addon_accepts_comments_in_each_pack(self):
        resource = '{"header": {"name": "Resources"}, /* comment\nwith a newline */ "modules": [{"type": "resources"}]}'
        behavior = '{"header": {"name": "Behavior"}, // comment\n"modules": [{"type": "data"}]}'
        pack = self.archive('inside.mcpack', [('manifest.json', resource)])
        addon = self.archive('commented.mcaddon', [('inside.mcpack', pack.read_bytes()),
                                                  ('behavior/manifest.json', behavior)])
        paths = content.import_content(self.prefix, addon)
        self.assertEqual({Path(path).parent.name for path in paths}, {'resource_packs', 'behavior_packs'})
        self.assertEqual(len(content.installed_packs(self.prefix)), 2)

    def test_commented_world_template_is_classified(self):
        data = '{/* Template */ "header": {"name": "Template"}, "modules": [{"type": "world_template"}]}'
        source = self.archive('template.mcworld', [('manifest.json', data), ('level.dat', 'level'), ('db/data.ldb', 'db')])
        paths = content.import_content(self.prefix, source)
        self.assertEqual(Path(paths[0]).parent, self.shared / 'world_templates')

    def test_malformed_commented_manifest_does_not_partially_import_addon(self):
        good = '{"header": {"name": "Valid"}, "modules": [{"type": "resources"}]}'
        for bad in ('{/* unterminated', '{"header": /* comment */ }', '[]',
                    '{"header": {"name": "Bad"}, "modules": [1/* no token joining */2]}'):
            with self.subTest(manifest=bad):
                source = self.archive('invalid.mcaddon', [('good/manifest.json', good), ('bad/manifest.json', bad)])
                with self.assertRaisesRegex(RuntimeError, 'Invalid pack manifest.json'):
                    content.import_content(self.prefix, source)
                self.assertFalse((self.shared / 'resource_packs').exists())
                self.assertFalse(any(self.shared.glob('.import-*')))

    def test_invalid_manifest_reports_original_line_and_column(self):
        source = self.archive('invalid.mcpack', [('manifest.json', '{\n/* comment\nmore comment */\n"header": }')])
        with self.assertRaisesRegex(RuntimeError, 'manifest.json at line 4, column 11'):
            content.import_content(self.prefix, source)

    def test_invalid_second_pack_does_not_partially_import_addon(self):
        manifest = {'header': {'name': 'Example'}, 'modules': [{'type': 'resources'}]}
        addon = self.archive('mixed.mcaddon', [('good/manifest.json', json.dumps(manifest)), ('bad/manifest.json', '{}')])
        with self.assertRaises(RuntimeError): content.import_content(self.prefix, addon)
        self.assertFalse((self.shared / 'resource_packs').exists())

    def test_export_rejects_symlinks_and_output_inside_world(self):
        (self.world / 'linked').symlink_to(self.root / 'outside')
        with self.assertRaises(RuntimeError): content.export_world(self.prefix, 'original', self.root / 'bad.mcworld')
        alias = self.root / 'alias'; alias.symlink_to(self.world, target_is_directory=True)
        with self.assertRaises(RuntimeError): content.export_world(self.prefix, 'original', alias / 'bad.mcworld')
        self.assertFalse((self.root / 'bad.mcworld').exists())

    def test_pack_removal_is_scoped_and_keeps_recovery_files_and_worlds(self):
        manifest = {'header': {'name': 'Example', 'uuid': 'pack-id', 'version': [1, 0, 0]},
                    'modules': [{'type': 'resources'}]}
        source = self.archive('example.mcpack', [('manifest.json', json.dumps(manifest)), ('textures/example.txt', 'pack-data')])
        release = Path(content.import_content(self.prefix, source, 'release')[0])
        preview = Path(content.import_content(self.prefix, source, 'preview')[0])
        with self.assertRaises(RuntimeError): content.remove_pack(self.prefix, str(release), 'preview')
        with self.assertRaises(RuntimeError): content.remove_pack(self.root / 'other-profile', str(release), 'release')
        destination = Path(content.remove_pack(self.prefix, str(release), 'release'))
        self.assertFalse(release.exists())
        self.assertEqual((destination / release.name / 'textures/example.txt').read_text(), 'pack-data')
        self.assertEqual(json.loads((destination / 'removal.json').read_text())['edition'], 'release')
        self.assertTrue(preview.is_dir())
        self.assertEqual((self.world / 'level.dat').read_bytes(), b'level-fixture')
        self.assertEqual([p['path'] for p in content.installed_packs(self.prefix)], [str(preview)])
        with self.assertRaises(RuntimeError): content.remove_pack(self.prefix, str(release), 'release')

    def test_pack_removal_rejects_arbitrary_paths_and_symlinks(self):
        pack = self.shared / 'resource_packs/pack'
        pack.mkdir(parents=True)
        (pack / 'manifest.json').write_text(json.dumps({'header': {'name': 'Example'}}))
        outside = self.root / 'private.txt'; outside.write_text('keep')
        with self.assertRaises(RuntimeError): content.remove_pack(self.prefix, str(self.world), 'release')
        (pack / 'linked').symlink_to(outside)
        with self.assertRaises(RuntimeError): content.remove_pack(self.prefix, str(pack), 'release')
        self.assertTrue(pack.is_dir())
        self.assertEqual(outside.read_text(), 'keep')
        (pack / 'linked').unlink()
        (self.prefix / '.removed-packs').symlink_to(self.root)
        with self.assertRaises(RuntimeError): content.remove_pack(self.prefix, str(pack), 'release')
        self.assertTrue(pack.is_dir())


class ShortcutTests(unittest.TestCase):
    def test_shortcut_keeps_launcher_art_and_icon(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            template = root / 'Template.app'
            binary = template / 'Contents/MacOS/BedrockOnMacOS'
            binary.parent.mkdir(parents=True)
            binary.write_bytes(b'executable-fixture')
            resources = template / 'Contents/Resources'
            resources.mkdir()
            names = ('bedrock-icon.svg', 'Assets.car', 'minecraft-logo.svg', 'minecraft-preview.webp',
                     'minecraft-block.png', 'worlds-block.png', 'launcher-default-background.png',
                     'BedrockOnMacOS.icns')
            for name in names:
                (resources / name).write_bytes(name.encode())
            (template / 'Contents/Info.plist').write_bytes(plistlib.dumps({
                'CFBundleIconName': 'blockintosh', 'CFBundleShortVersionString': '0.6.0',
                'BlockintoshReleaseChannel': 'beta', 'LSMinimumSystemVersion': '26.4'}))
            (resources / 'Workspace.plist').write_bytes(plistlib.dumps({'Path': 'old workspace'}))
            (resources / 'DirectLaunch.plist').write_bytes(plistlib.dumps({'profile': 'old profile'}))
            destination = root / 'Minecraft.app'
            with patch('launcher_shortcuts.subprocess.run'):
                shortcuts.create_shortcut(template, destination, root / 'workspace', 'default', 'mcsoda-x64', root / 'game', True)
            for name in names:
                self.assertEqual((destination / 'Contents/Resources' / name).read_bytes(), (resources / name).read_bytes())
            info = plistlib.loads((destination / 'Contents/Info.plist').read_bytes())
            self.assertEqual(info['CFBundleIconFile'], 'BedrockOnMacOS.icns')
            self.assertEqual(info['CFBundleIconName'], 'blockintosh')
            self.assertEqual(info['BlockintoshReleaseChannel'], 'beta')
            self.assertEqual(info['LSMinimumSystemVersion'], '26.4')
            self.assertEqual(plistlib.loads((destination / 'Contents/Resources/Workspace.plist').read_bytes())['Path'], str(root / 'workspace'))
            self.assertEqual(plistlib.loads((destination / 'Contents/Resources/DirectLaunch.plist').read_bytes())['profile'], 'default')

    def test_shortcut_uses_plist_values_not_shell_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            template = root / 'Template.app'
            binary = template / 'Contents/MacOS/BedrockOnMacOS'
            binary.parent.mkdir(parents=True); binary.write_bytes(b'executable-fixture')
            destination = root / 'Minecraft.app'
            workspace = root / "space ' $ (folder)"
            with patch('launcher_shortcuts.subprocess.run') as run:
                shortcuts.create_shortcut(template, destination, workspace, 'default', 'mcsoda-x64', root / 'game', True)
                self.assertEqual(run.call_count, 2)
            config = plistlib.loads((destination / 'Contents/Resources/DirectLaunch.plist').read_bytes())
            self.assertEqual(config['profile'], 'default')
            self.assertEqual(config['gamePath'], str(root / 'game'))
            self.assertTrue(config['metalHUD'])
            self.assertEqual(config['graphicsBackend'], 'd3dmetal')
            recorded_root = plistlib.loads((destination / 'Contents/Resources/Workspace.plist').read_bytes())
            self.assertEqual(recorded_root['Path'], str(workspace))
            with self.assertRaises(RuntimeError):
                shortcuts.create_shortcut(template, destination, workspace, 'default', 'mcsoda-x64', root / 'game', True)


if __name__ == '__main__': unittest.main()
