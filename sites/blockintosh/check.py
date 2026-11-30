"""Validate every public page and local navigation target before packaging."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parent / 'dist'
class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path, self.ids, self.refs, self.headings = path, set(), [], 0
        self.feed(path.read_text())
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            assert attrs['id'] not in self.ids, f'Duplicate ID: {self.path}: {attrs["id"]}'
            self.ids.add(attrs['id'])
        if tag == 'h1': self.headings += 1
        for name in ('src', 'href'):
            if name in attrs: self.refs.append(attrs[name])

pages = {path: Page(path) for path in ROOT.glob('*.html')}
for path, page in pages.items():
    assert page.headings == 1, f'Expected one page heading: {path}'
    for ref in page.refs:
        url = urlsplit(ref)
        public_feed = ref == 'https://raw.githubusercontent.com/multision/blockintosh-releases/main/updates/appcast.xml'
        public_feed = public_feed or ref == 'https://github.com/multision/BedrockOnMacOS'  # the public source repository
        public_feed = public_feed or ref.startswith('https://github.com/multision/blockintosh-releases/')  # the public releases repository (the forum's topics)
        assert 'github' not in url.netloc.lower() or public_feed, f'Private repository link: {path}: {ref}'
        if url.scheme or url.netloc: continue
        target = (path.parent / unquote(url.path)).resolve() if url.path else path
        if url.path == 'updates/appcast.xml': continue  # Published separately, never fabricate a feed.
        assert target.is_file(), f'Missing target: {path}: {ref}'
        if url.fragment and target in pages:
            assert url.fragment in pages[target].ids, f'Missing anchor: {path}: {ref}'
    assert 'data-tab=' not in path.read_text(), f'Interactive mock launcher remains in {path}'
print(f'Validated {len(pages)} pages: local links, anchors, assets, headings, and private-repository exclusions.')
