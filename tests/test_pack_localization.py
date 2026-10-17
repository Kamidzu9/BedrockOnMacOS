"""Resolve installed pack metadata using the pack's own English language file."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_content as content


class PackLocalizationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.prefix = Path(self.temporary.name).resolve() / 'prefix'

    def pack(self, kind='resource_packs', name='pack.name', description='pack.description', edition='release'):
        edition_folder = 'Minecraft Bedrock Preview' if edition == 'preview' else 'Minecraft Bedrock'
        folder = self.prefix / 'drive_c/users/player/AppData/Roaming' / edition_folder / 'Users/Shared/games/com.mojang' / kind / 'example'
        (folder / 'texts').mkdir(parents=True)
        (folder / 'manifest.json').write_text(json.dumps({'header': {
            'name': name, 'description': description, 'uuid': kind, 'version': [1, 2, 3]}}))
        return folder

    def test_each_pack_type_resolves_its_own_exact_english_name_and_description(self):
        kinds = ('behavior_packs', 'resource_packs', 'skin_packs', 'world_templates',
                 'development_behavior_packs', 'development_resource_packs')
        for edition in ('release', 'preview'):
            for kind in kinds:
                folder = self.pack(kind=kind, edition=edition)
                title = edition + ' ' + kind
                (folder / 'texts/en_US.lang').write_text(f'pack.name={title}\npack.description=About {title}\n')
        packs = content.installed_packs(self.prefix)
        self.assertEqual(len(packs), 12)
        for pack in packs:
            title = pack['edition'] + ' ' + pack['kind']
            self.assertEqual(pack['name'], title)
            self.assertEqual(pack['description'], 'About ' + title)
            self.assertEqual(pack['uuid'], pack['kind'])
            self.assertEqual(pack['version'], '1.2.3')
            self.assertTrue(Path(pack['path']).is_dir())

    def test_custom_keys_bom_crlf_comments_unicode_and_equals_in_values(self):
        folder = self.pack(name='custom.title', description='custom.about')
        text = ('\ufeff## custom.title=Wrong comment\r\n'
                'custom.title.extra=Wrong prefix\r\n'
                'custom.title=Créateur #1 = Builder\t### translator context\r\n'
                'custom.about=Explore = build\t# context\r\n'
                'not a translation\r\n')
        (folder / 'texts/en_US.lang').write_bytes(text.encode('utf-8'))
        pack = content.installed_packs(self.prefix)[0]
        self.assertEqual(pack['name'], 'Créateur #1 = Builder')
        self.assertEqual(pack['description'], 'Explore = build')

    def test_literal_name_survives_and_translated_description_is_displayed(self):
        folder = self.pack(name='WMicrocontrollers Behavior Pack')
        (folder / 'texts/en_US.lang').write_text('pack.name=Another title\npack.description=Translated description##context\n')
        pack = content.installed_packs(self.prefix)[0]
        self.assertEqual(pack['name'], 'WMicrocontrollers Behavior Pack')
        self.assertEqual(pack['description'], 'Translated description')

    def test_missing_empty_mismatched_and_invalid_language_files_keep_the_pack(self):
        folder = self.pack()
        path = folder / 'texts/en_US.lang'
        # Non-English translations must never substitute for en_US.
        (folder / 'texts/fr_FR.lang').write_text('pack.name=Autre nom\n')
        variants = [None, b'', b'pack.name.extra=Wrong\nPACK.NAME=Wrong case\n',
                    b'pack.name=   \t### only a comment\n', b'pack.name=\xff\xfe\n']
        for data in variants:
            with self.subTest(data=data):
                if data is not None:
                    path.write_bytes(data)
                pack = content.installed_packs(self.prefix)[0]
                self.assertEqual(pack['name'], 'pack.name')
                self.assertEqual(pack['description'], 'pack.description')

    def test_no_manifest_name_uses_folder_name(self):
        folder = self.pack(name=None)
        (folder / 'texts/en_US.lang').write_text('pack.name=A different title\n')
        self.assertEqual(content.installed_packs(self.prefix)[0]['name'], folder.name)

    def test_metadata_limits_and_language_size_fallback(self):
        folder = self.pack()
        (folder / 'texts/en_US.lang').write_text('pack.name=' + 'N' * 300 + '\npack.description=' + 'D' * 11000)
        pack = content.installed_packs(self.prefix)[0]
        self.assertEqual(len(pack['name']), 200)
        self.assertEqual(len(pack['description']), 10000)
        with patch.object(content, 'MAX_PACK_LANG_BYTES', 32):
            self.assertEqual(content.installed_packs(self.prefix)[0]['name'], 'pack.name')

    def test_language_symlink_outside_pack_is_not_used(self):
        folder = self.pack()
        outside = Path(self.temporary.name) / 'outside.lang'
        outside.write_text('pack.name=Outside data\n')
        (folder / 'texts/en_US.lang').symlink_to(outside)
        self.assertEqual(content.installed_packs(self.prefix)[0]['name'], 'pack.name')

    def test_refresh_picks_up_language_edits_without_modifying_manifest(self):
        folder = self.pack()
        manifest = (folder / 'manifest.json').read_bytes()
        path = folder / 'texts/en_US.lang'
        path.write_text('pack.name=First name\n')
        self.assertEqual(content.installed_packs(self.prefix)[0]['name'], 'First name')
        path.write_text('pack.name=Updated name\n')
        self.assertEqual(content.installed_packs(self.prefix)[0]['name'], 'Updated name')
        self.assertEqual((folder / 'manifest.json').read_bytes(), manifest)

    def test_linked_pack_is_listed_with_translated_metadata_and_link_path(self):
        original = self.pack()
        (original / 'texts/en_US.lang').write_text('pack.name=Linked English name\n')
        external = Path(self.temporary.name).resolve() / 'developer-source'
        original.rename(external)
        original.symlink_to(external, target_is_directory=True)
        record = content.installed_packs(self.prefix)[0]
        self.assertEqual(record['name'], 'Linked English name')
        self.assertEqual(record['path'], str(original))
        self.assertTrue(record['linked'])
        with self.assertRaisesRegex(RuntimeError, 'symbolic links'):
            content.remove_pack(self.prefix, record['id'], 'release')
        self.assertTrue((external / 'manifest.json').is_file())
        self.assertTrue(original.is_symlink())

    def test_linked_pack_directory_and_broken_links_do_not_hide_valid_packs(self):
        original = self.pack(kind='development_behavior_packs', edition='preview')
        container = original.parent
        external = Path(self.temporary.name).resolve() / 'development-packs'
        container.rename(external)
        container.symlink_to(external, target_is_directory=True)
        (container / 'broken').symlink_to(external / 'missing')
        record = content.installed_packs(self.prefix)[0]
        self.assertEqual(record['edition'], 'preview')
        self.assertEqual(record['path'], str(original))
        self.assertTrue(record['linked'])


if __name__ == '__main__':
    unittest.main()
