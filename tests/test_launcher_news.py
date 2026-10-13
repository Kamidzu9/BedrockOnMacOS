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
    def test_beta_news_keeps_first_release_below_current_changes(self):
        article = json.loads((Path(__file__).resolve().parents[1] / 'news/launcher.json').read_text())
        blocks = article['blocks']
        first_release = next(index for index, block in enumerate(blocks)
                             if block['text'] == '0.6.0-beta — First release')
        release = json.loads((Path(__file__).resolve().parents[1] / 'release.json').read_text())
        self.assertIn(release['version'], article['title'])
        self.assertTrue(any('Discord Rich Presence' in block['text'] for block in blocks[:first_release]))
        self.assertTrue(any('Repair' in block['text'] for block in blocks[:first_release]))
        history = blocks[first_release + 1:]
        self.assertTrue(any(block['text'].startswith('Welcome to the first Blockintosh beta.')
                            for block in history))
        self.assertEqual([block['text'] for block in history if block['kind'] == 'heading'], [
            'Play and manage your builds', 'Accounts and friends', 'Profiles and recovery',
            'Worlds and add-ons', 'Home, settings and activity', 'Included runtime and local storage',
            'First beta boundaries'])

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

    def test_invalid_channel_never_fetches(self):
        with patch.object(news, 'fetch_articles') as fetch:
            with self.assertRaises(RuntimeError): news.latest('java')
            fetch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
