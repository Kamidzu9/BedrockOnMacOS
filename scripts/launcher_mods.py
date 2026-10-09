"""Prism-compatible CurseForge browsing and inspected Bedrock imports.

Uses the existing Prism proxy, not an embedded CurseForge API key. Files are
classified by launcher_content using level.dat/db and manifest modules.
"""
import hashlib
from html.parser import HTMLParser
import json
import re
from pathlib import Path
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from launcher_content import import_content, content_roots
from launcher_profiles import atomic_json

BASE = 'https://cf-proxy.djkiid-mason.workers.dev'
TYPES = ('addons', 'maps', 'texturepacks', 'scripts', 'skins')
SORTS = (1, 2, 3, 6)
MAX_DOWNLOAD = 512 * 1024 * 1024


def website_url(value):
    try:
        parsed = urllib.parse.urlsplit(value or '')
        return value if (parsed.scheme == 'https' and not parsed.username and not parsed.password
                         and parsed.port in (None, 443)
                         and parsed.hostname in ('www.curseforge.com', 'curseforge.com')) else None
    except ValueError:
        return None


class DescriptionText(HTMLParser):
    """Render author HTML as native text, without executing or loading embeds."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'iframe'):
            self.hidden += 1
        if self.hidden:
            return
        if tag in ('p', 'div', 'br', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'blockquote'):
            self.parts.append('\n')
        if tag == 'li':
            self.parts.append('• ')
        if tag in ('td', 'th'):
            self.parts.append('  ')
        if tag == 'a':
            url = dict(attrs).get('href', '')
            self.links.append(url if url.startswith(('https://', 'http://')) else '')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'iframe'):
            self.hidden = max(0, self.hidden - 1)
        elif not self.hidden and tag in ('p', 'div', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'blockquote'):
            self.parts.append('\n')
        elif not self.hidden and tag == 'a' and self.links:
            url = self.links.pop()
            if url:
                self.parts.append(' (' + url + ')')

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def text(self):
        return re.sub(r'\n[ \t\r\n]*\n', '\n\n', ''.join(self.parts)).strip()[:100000]


def project_detail(project):
    if project <= 0:
        raise RuntimeError('Invalid CurseForge project.')
    payload = api('project/' + str(project))
    detail = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(detail, dict) or detail.get('gameId') != 78022 or detail.get('id') != project:
        raise RuntimeError('This project is not Minecraft Bedrock content.')
    return detail


def details(project):
    detail = project_detail(project)
    description = ''
    description_error = None
    try:
        payload = api(f'project/{project}/description')
        html = payload.get('data', '') if isinstance(payload, dict) else payload
        if isinstance(html, dict):
            html = html.get('description', '')
        if isinstance(html, str):
            parser = DescriptionText()
            parser.feed(html)
            description = parser.text()
    except RuntimeError as error:
        # Metadata and screenshots remain useful if the description endpoint fails.
        description_error = str(error)
    return {'id': project, 'name': detail.get('name', ''), 'summary': detail.get('summary', ''),
            'authors': [author.get('name', '') for author in detail.get('authors') or []],
            'description': description, 'descriptionError': description_error,
            'logoUrl': (detail.get('logo') or {}).get('url'),
            'screenshots': [{'id': item['id'], 'url': item.get('url'),
                             'title': item.get('title', '')} for item in detail.get('screenshots') or [] if 'id' in item],
            'categories': [item.get('name', '') for item in detail.get('categories') or []],
            'downloadCount': detail.get('downloadCount', 0), 'dateModified': detail.get('dateModified'),
            'distributionAllowed': detail.get('allowModDistribution') is not False,
            'websiteUrl': website_url((detail.get('links') or {}).get('websiteUrl'))}


def api(path, **query):
    url = BASE + '/' + path
    if query:
        url += '?' + urllib.parse.urlencode(query)
    try:
        request = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'BedrockOnMacOS/0.5'})
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(8 * 1024 * 1024 + 1)
        if len(data) > 8 * 1024 * 1024:
            raise RuntimeError('The CurseForge response was too large.')
        return json.loads(data)
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise RuntimeError('CurseForge is busy. Try again in a moment.') from None
        raise RuntimeError('CurseForge could not load this content (HTTP ' + str(error.code) + ').') from None
    except (OSError, ValueError):
        raise RuntimeError('Could not reach CurseForge. Check your connection and try again.') from None


def search(query='', kind='addons', sort=2, page=0):
    if kind not in TYPES or sort not in SORTS or not 0 <= page <= 500:
        raise RuntimeError('Invalid CurseForge search filter.')
    payload = api('search', q=query[:200], type=kind, sortField=sort,
                  sortOrder='desc', page=page, pageSize=20)
    if not isinstance(payload, dict) or not isinstance(payload.get('results'), list):
        raise RuntimeError('CurseForge returned an invalid catalog.')
    return payload


def files(project, page=0):
    if project <= 0 or not 0 <= page <= 500:
        raise RuntimeError('Invalid CurseForge project.')
    payload = api('project/' + str(project) + '/files', page=page, pageSize=50)
    if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
        raise RuntimeError('CurseForge returned an invalid file list.')
    detail = project_detail(project)
    payload['distributionAllowed'] = detail.get('allowModDistribution') is not False
    payload['websiteUrl'] = website_url((detail.get('links') or {}).get('websiteUrl'))
    return payload


def download_host(url):
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or '').lower()
    if (parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443)
            or not any(host == suffix or host.endswith('.' + suffix)
                       for suffix in ('forgecdn.net', 'curseforge.com'))):
        raise RuntimeError('This file has an unsupported download address. Open its CurseForge page instead.')
    return url


class CDNRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        download_host(newurl)
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def resolve_download(project, file):
    url = file.get('downloadUrl')
    if isinstance(url, str) and url:
        return download_host(url)
    for path in (f'project/{project}/files/{file["id"]}/download-url',
                 f'project/{project}/files/{file["id"]}/downloadUrl',
                 f'file/{file["id"]}/download-url', f'mods/{project}/files/{file["id"]}/download-url'):
        try:
            value = api(path)
        except RuntimeError:
            continue
        if isinstance(value, dict):
            value = value.get('data') or value.get('downloadUrl') or value.get('url')
            if isinstance(value, dict):
                value = value.get('downloadUrl') or value.get('url')
        if isinstance(value, str) and value.startswith('https://'):
            return download_host(value)
    raise RuntimeError('The author has not made this file available for launcher downloads. Open CurseForge to download it manually.')


def install(prefix, project, file_id, page=0, edition='release'):
    payload = files(project, page)
    if not payload['distributionAllowed']:
        raise RuntimeError('The author requires downloading from CurseForge. Use Open CurseForge, then Import File.')
    selected = next((file for file in payload['data'] if file.get('id') == file_id), None)
    if selected is None or selected.get('isAvailable') is False:
        raise RuntimeError('This file is no longer available. Refresh the file list.')
    if selected.get('gameId') != 78022:
        raise RuntimeError('This file is not Minecraft Bedrock content.')
    for root in content_roots(prefix, edition):
        for receipt in root.glob('*/*/.bom-source.json'):
            try:
                record = json.loads(receipt.read_text())
                if record.get('project') == project and record.get('file') == file_id:
                    raise RuntimeError('This CurseForge file is already installed in this edition.')
            except (OSError, ValueError):
                continue
    url = resolve_download(project, selected)
    expected_length = selected.get('fileLength')
    if isinstance(expected_length, int) and expected_length > MAX_DOWNLOAD:
        raise RuntimeError('This file exceeds the 512 MB download limit. Import it from a local file instead.')
    opener = urllib.request.build_opener(CDNRedirect())
    with tempfile.TemporaryDirectory(prefix='bedrock-mod-') as temporary:
        # Always inspect the contents: extension/filename hints are not trusted.
        archive = Path(temporary) / 'download.zip'
        digests = {1: hashlib.sha1(), 2: hashlib.md5()}
        length = 0
        print('Downloading ' + str(selected.get('displayName') or selected.get('fileName') or file_id), flush=True)
        try:
            with opener.open(url, timeout=30) as response, archive.open('wb') as output:
                download_host(response.geturl())
                while chunk := response.read(1024 * 1024):
                    length += len(chunk)
                    if length > MAX_DOWNLOAD:
                        raise RuntimeError('This download exceeds the 512 MB limit.')
                    output.write(chunk)
                    for digest in digests.values():
                        digest.update(chunk)
        except OSError:
            raise RuntimeError('The download failed. Try again.') from None
        if isinstance(expected_length, int) and expected_length > 0 and length != expected_length:
            raise RuntimeError('The download is incomplete. Nothing was imported.')
        for entry in selected.get('hashes') or []:
            if entry.get('algo') in digests and entry.get('value'):
                if digests[entry['algo']].hexdigest().lower() != entry['value'].lower():
                    raise RuntimeError('The downloaded file failed its integrity check. Nothing was imported.')
        paths = import_content(prefix, archive, edition)
        for path in paths:
            atomic_json(Path(path) / '.bom-source.json', {'provider': 'curseforge', 'project': project,
                                                        'file': file_id, 'fileName': selected.get('fileName')})
            print('Imported: ' + path, flush=True)
        print('Import complete. Enable packs in Minecraft’s world settings.', flush=True)
