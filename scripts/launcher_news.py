"""Official Bedrock changelogs and the launcher's editable news feed."""
from html.parser import HTMLParser
import json
from pathlib import Path
from launcher_paths import ARTIFACTS
import re
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = {'release': 360001186971, 'preview': 360001185332}
BASE = 'https://feedback.minecraft.net'
TTL = 15 * 60


class ArticleText(HTMLParser):
    """Keep headings, paragraphs and lists; never execute publisher HTML."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks = []
        self.parts = []
        self.kind = 'paragraph'
        self.hidden = 0

    def flush(self):
        text = re.sub(r'\s+', ' ', ''.join(self.parts)).strip()
        if text:
            self.blocks.append({'kind': self.kind, 'text': text})
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'iframe'):
            self.hidden += 1
        if self.hidden:
            return
        if tag in ('p', 'div', 'li', 'h1', 'h2', 'h3', 'h4', 'blockquote'):
            self.flush()
            self.kind = 'heading' if tag.startswith('h') else 'bullet' if tag == 'li' else 'paragraph'
        elif tag == 'br':
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'iframe'):
            self.hidden = max(0, self.hidden - 1)
        elif not self.hidden and tag in ('p', 'div', 'li', 'h1', 'h2', 'h3', 'h4', 'blockquote'):
            self.flush()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def fetch_articles(edition):
    url = (f'{BASE}/api/v2/help_center/en-us/sections/{SECTIONS[edition]}/articles.json'
           '?sort_by=created_at&sort_order=desc&per_page=30')
    request = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'BedrockOnMacOS/0.5'})
    with urllib.request.urlopen(request, timeout=20) as response:
        data = response.read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024:
        raise ValueError('News response too large')
    articles = json.loads(data)['articles']
    if not isinstance(articles, list) or not all(isinstance(article, dict) for article in articles):
        raise ValueError('Invalid article list')
    return articles


def minecraft_article(edition):
    articles = fetch_articles(edition)
    candidates = [a for a in articles if not a.get('draft') and not a.get('outdated')
                  and re.search(r'\d+\.\d+', a.get('title', ''))
                  and (('preview' in a['title'].lower() or 'beta' in a['title'].lower())
                       if edition == 'preview' else 'bedrock' in a['title'].lower())]
    if not candidates:
        raise ValueError('No Bedrock changelog found')
    article = max(candidates, key=lambda a: a.get('created_at', ''))
    parser = ArticleText()
    parser.feed(article.get('body') or '')
    parser.flush()
    if not parser.blocks:
        raise ValueError('Empty changelog')
    # Article IDs come from Mojang; construct the source URL on the official host.
    identifier = int(article['id'])
    summary = next((b['text'] for b in parser.blocks if b['kind'] == 'paragraph'
                    and len(b['text']) > 50 and not b['text'].startswith(('Posted:', 'Information on'))), '')
    return {'id': f'minecraft-{identifier}', 'title': article['title'],
            'summary': summary[:220] or 'Read the latest changes, fixes and features from Mojang Studios.',
            'publishedAt': article.get('created_at', ''), 'source': 'Mojang Studios',
            'sourceUrl': f'{BASE}/hc/en-us/articles/{identifier}', 'blocks': parser.blocks}


def latest(edition='release', force=False, cache_dir=None):
    if edition not in SECTIONS:
        raise RuntimeError('Invalid news edition.')
    cache = (Path(cache_dir) if cache_dir else ARTIFACTS / 'launcher/news') / f'{edition}.json'
    saved = None
    try:
        saved = json.loads(cache.read_text())
        if not isinstance(saved.get('article'), dict) or not saved['article'].get('blocks'):
            saved = None
        if saved and not isinstance(saved.get('fetchedAt'), (int, float)):
            saved = None
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    stale = False
    message = None
    if saved and not force and time.time() - saved.get('fetchedAt', 0) < TTL:
        article = saved['article']
    else:
        try:
            article = minecraft_article(edition)
        except (OSError, ValueError, KeyError, TypeError):
            article = saved['article'] if saved else None
            stale = saved is not None
            message = ('Showing saved changelog. Could not check for newer news.' if stale
                       else 'Could not load Minecraft news. Check your connection and try again.')
        else:
            try:
                cache.parent.mkdir(parents=True, exist_ok=True)
                # Unique temporary file, then atomic replace: simultaneous views cannot truncate the cache.
                from tempfile import NamedTemporaryFile
                with NamedTemporaryFile(mode='w', dir=cache.parent, delete=False) as output:
                    json.dump({'fetchedAt': time.time(), 'article': article}, output)
                    temporary = Path(output.name)
                temporary.replace(cache)
            except OSError:
                pass  # News remains readable when the cache is unwritable.
    launcher = json.loads((ROOT / 'news/launcher.json').read_text())
    return {'minecraft': article, 'launcher': launcher, 'stale': stale, 'message': message}
