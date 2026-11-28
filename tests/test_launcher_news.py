"""Channel selection, native article conversion and offline news behavior."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_news as news


class NewsTests(unittest.TestCase):
    def test_beta_news_contains_current_release_notes(self):
        article = json.loads((Path(__file__).resolve().parents[1] / 'news/launcher.json').read_text())
        blocks = article['blocks']
        release = json.loads((Path(__file__).resolve().parents[1] / 'release.json').read_text())
        self.assertIn(release['version'], article['title'])
        headings = [block['text'] for block in blocks if block['kind'] == 'heading']
        self.assertTrue(any(heading == 'Bug fixes' or heading.startswith(('What’s new', "What's new"))
                            for heading in headings))
        # Release notes can have multiple sections and change between builds.
        # Validate the native renderer's contract rather than old release prose.
        self.assertTrue(article['summary'].strip())
        self.assertTrue(blocks)
        for block in blocks:
            self.assertIn(block['kind'], ('heading', 'paragraph', 'bullet'))
            self.assertTrue(isinstance(block['text'], str) and block['text'].strip())
        self.assertFalse(any('Earlier release notes below' in block['text'] for block in blocks))

    def article(self, id=1, title='Minecraft: Bedrock Edition 26.52', date='2026-10-01T12:00:00Z', **values):
        return {'id': id, 'title': title, 'created_at': date, 'body': '<h2>Fixes</h2><p>A changelog paragraph with more than fifty characters of information.</p><ul><li>Fixed a crash.</li></ul>', **values}

    def test_latest_release_excludes_java_drafts_and_outdated(self):
        articles = [self.article(), self.article(2, title='Minecraft Java Edition 99.0', date='2026-10-09'),
                    self.article(3, date='2026-10-08', draft=True), self.article(4, date='2026-10-09', outdated=True),
                    self.article(5, date='2026-10-02T12:00:00Z')]
        with patch.object(news, 'fetch_articles', return_value=articles) as fetch:
            result = news.minecraft_article('release')
        fetch.assert_called_once_with('release')
        self.assertEqual(result['id'], 'minecraft-5')
        self.assertEqual(result['sourceUrl'], news.BASE + '/hc/en-us/articles/5')

    def test_preview_filters_unrelated_articles(self):
        with patch.object(news, 'fetch_articles', return_value=[self.article(), self.article(2, 'Minecraft Beta & Preview - 26.60.30')]):
            self.assertEqual(news.minecraft_article('preview')['id'], 'minecraft-2')

    def test_html_retains_structure_and_never_active_embeds(self):
        parser = news.ArticleText()
        parser.feed('<h2>Changes &amp; fixes</h2><p>Hello <strong>world</strong>.</p><ul><li>A fix</li></ul><script>bad()</script><style>hidden</style><iframe>embedded</iframe>')
        parser.flush()
        self.assertEqual(parser.blocks, [{'kind': 'heading', 'text': 'Changes & fixes'}, {'kind': 'paragraph', 'text': 'Hello world.'}, {'kind': 'bullet', 'text': 'A fix'}])

    def test_default_release_cache_and_force_refresh(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(news, 'minecraft_article', return_value={'id': 'release', 'blocks': [{'kind': 'paragraph', 'text': 'Saved'}]}) as fetch:
            first = news.latest(cache_dir=directory)
            self.assertEqual(news.latest(cache_dir=directory)['minecraft'], first['minecraft'])
            fetch.assert_called_once_with('release')
            news.latest(force=True, cache_dir=directory)
            self.assertEqual(fetch.call_count, 2)

    def test_offline_cache_is_channel_specific(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / 'release.json'
            cache.write_text(json.dumps({'fetchedAt': 0, 'article': {'id': 'release', 'blocks': [{'text': 'Saved'}]}}))
            with patch.object(news, 'minecraft_article', side_effect=OSError('Offline')):
                release = news.latest(cache_dir=directory)
                preview = news.latest('preview', cache_dir=directory)
            self.assertTrue(release['stale'])
            self.assertEqual(release['minecraft']['id'], 'release')
            self.assertIsNone(preview['minecraft'])
            self.assertFalse(preview['stale'])
            self.assertTrue(preview['launcher']['blocks'])

    def test_corrupt_cache_and_empty_feed_leave_launcher_news_available(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'release.json').write_text('broken')
            with patch.object(news, 'fetch_articles', return_value=[]):
                result = news.latest(cache_dir=directory)
            self.assertIsNone(result['minecraft'])
            self.assertIsNotNone(result['message'])
            self.assertTrue(result['launcher']['title'])

    def test_windows_10_builds_get_their_own_versions_changelog(self):
        self.assertEqual(news.version_key('1.21.51.1'), '1.21.51')
        self.assertEqual(news.version_key('0.16.1.0'), '0.16.1')
        for bad in ('', '1.21', 'latest', '1.2.3.4.5'):
            with self.assertRaises(RuntimeError): news.version_key(bad)
        release, beta = news.SECTIONS['release'], news.SECTIONS['preview']
        results = [self.article(1, 'Minecraft - 1.21.510 (Bedrock)', section_id=release),
                   self.article(2, 'Minecraft Beta & Preview - 1.21.51.20', section_id=beta),
                   self.article(3, 'Minecraft - 1.21.51 (Java)', section_id=release),
                   self.article(4, 'Minecraft - 1.21.51 (Bedrock)', section_id=release),
                   self.article(5, 'Minecraft - 1.21.51 (Bedrock)', section_id=360002267532)]
        with patch.object(news, 'fetch_json', return_value=results):
            self.assertEqual(news.uwp_article('1.21.51.1')['id'], 'minecraft-4')
        old = [self.article(6, 'MCPE Android Beta - 0.16 build 1', section_id=beta),
               self.article(7, 'MCPE/WIN 10/Gear VR - 0.16.1', section_id=beta)]
        with patch.object(news, 'fetch_json', return_value=old):
            self.assertEqual(news.uwp_article('0.16.1.0')['id'], 'minecraft-7')

    def test_windows_10_version_without_a_changelog_says_so(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(news, 'fetch_json', return_value=[]):
                result = news.latest('uwp', cache_dir=directory, version='0.14.2.1')
            self.assertEqual(result['minecraft']['title'], 'Minecraft for Windows 10 0.14.2')
            self.assertTrue(result['minecraft']['sourceUrl'].startswith(news.BASE + '/'))
            self.assertIsNone(result['message'])
            self.assertFalse(result['stale'])
            self.assertTrue(result['launcher'])
            with patch.object(news, 'uwp_article', return_value={'id': 'v', 'blocks': [{'kind': 'paragraph', 'text': 'x'}]}):
                news.latest('uwp', cache_dir=directory, version='1.21.51.1')
            self.assertTrue((Path(directory) / 'uwp-1.21.51.json').is_file())

    def test_invalid_channel_never_fetches(self):
        with patch.object(news, 'fetch_articles') as fetch:
            with self.assertRaises(RuntimeError): news.latest('java')
            fetch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
