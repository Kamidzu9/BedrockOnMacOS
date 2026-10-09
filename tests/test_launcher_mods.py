"""Project-detail boundaries and installed pack metadata for the add-ons UI."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_mods as mods
import launcher_content as content


class ModDetailTests(unittest.TestCase):
    def project(self, **overrides):
        return {'id': 123, 'gameId': 78022, 'name': 'Test pack', 'summary': 'Summary',
                'authors': [{'name': 'Creator'}], 'categories': [{'name': 'Adventure'}],
                'screenshots': [{'id': 7, 'url': 'https://media.forgecdn.net/preview.png', 'title': 'Preview'}],
                'links': {'websiteUrl': 'https://www.curseforge.com/minecraft-bedrock/addons/test'}, **overrides}

    def test_description_is_native_text_without_active_embeds(self):
        html = '<h2>Explore &amp; build</h2><p>Keep your worlds.</p><ul><li>First</li><li>Second</li></ul><script>bad()</script><iframe>hidden</iframe><style>body{}</style>'
        with patch.object(mods, 'api', side_effect=[{'data': self.project()}, {'data': html}]):
            detail = mods.details(123)
        self.assertEqual(detail['description'], 'Explore & build\n\nKeep your worlds.\n\n• First\n\n• Second')
        self.assertEqual(detail['authors'], ['Creator'])
        self.assertEqual(detail['screenshots'][0]['id'], 7)
        self.assertTrue(detail['distributionAllowed'])

    def test_description_failure_retains_metadata_and_retry_message(self):
        with patch.object(mods, 'api', side_effect=[{'data': self.project(allowModDistribution=False)}, RuntimeError('Offline')]):
            detail = mods.details(123)
        self.assertEqual(detail['name'], 'Test pack')
        self.assertEqual(detail['description'], '')
        self.assertEqual(detail['descriptionError'], 'Offline')
        self.assertFalse(detail['distributionAllowed'])

    def test_description_object_shape_and_size_bound(self):
        with patch.object(mods, 'api', side_effect=[{'data': self.project()}, {'data': {'description': 'x' * 110000}}]):
            self.assertEqual(len(mods.details(123)['description']), 100000)

    def test_description_preserves_setup_links_but_rejects_active_schemes(self):
        parser = mods.DescriptionText()
        parser.feed('<a href="https://example.com/setup">Setup guide</a><a href="javascript:bad()">Skip</a>')
        self.assertIn('Setup guide (https://example.com/setup)', parser.text())
        self.assertNotIn('javascript', parser.text())

    def test_wrong_game_or_project_never_loads_description(self):
        for detail in (self.project(gameId=432), self.project(id=124), None):
            with self.subTest(detail=detail), patch.object(mods, 'api', return_value={'data': detail}) as api:
                with self.assertRaisesRegex(RuntimeError, 'not Minecraft Bedrock'):
                    mods.details(123)
                self.assertEqual(api.call_count, 1)
        with patch.object(mods, 'api') as api:
            with self.assertRaises(RuntimeError): mods.details(0)
            api.assert_not_called()

    def test_external_project_links_are_validated(self):
        for value in ('file:///tmp/test', 'https://curseforge.com.evil.test/test',
                      'https://user:pass@curseforge.com/test', 'https://curseforge.com:8080/test',
                      'https://curseforge.com:invalid/test'):
            self.assertIsNone(mods.website_url(value))
        self.assertEqual(mods.website_url('https://curseforge.com/test'), 'https://curseforge.com/test')

    def test_files_preserve_author_distribution_restriction(self):
        with patch.object(mods, 'api', side_effect=[{'data': [{'id': 9}]}, {'data': self.project(allowModDistribution=False)}]):
            files = mods.files(123)
        self.assertFalse(files['distributionAllowed'])
        self.assertIn('curseforge.com', files['websiteUrl'])

    def test_installed_manifest_and_receipt_survive_bad_receipt(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack = root / 'behavior_packs/test'
            pack.mkdir(parents=True)
            (pack / 'manifest.json').write_text(json.dumps({'header': {'name': 'Test', 'version': [1, 2, 3],
                'description': 'Build your world', 'min_engine_version': [1, 21, 0], 'uuid': 'test-uuid'}}))
            (pack / '.bom-source.json').write_text(json.dumps({'provider': 'curseforge', 'project': 123, 'file': 9}))
            with patch.object(content, 'content_roots', return_value=[root]):
                record = content.installed_packs(root)[0]
                self.assertEqual(record['sourceProject'], 123)
                self.assertEqual(record['sourceFile'], 9)
                self.assertEqual(record['minimumGameVersion'], '1.21.0')
                self.assertEqual(record['description'], 'Build your world')
                (pack / '.bom-source.json').write_text('invalid json')
                self.assertIsNone(content.installed_packs(root)[0]['sourceProject'])
                self.assertEqual(content.installed_packs(root)[0]['name'], 'Test')


if __name__ == '__main__':
    unittest.main()
