"""Prism-compatible CurseForge browsing and inspected Bedrock imports.

Uses the existing Prism proxy, not an embedded CurseForge API key. Files are
classified by launcher_content using level.dat/db and manifest modules.
"""
import hashlib
import json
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
    detail = api('project/' + str(project)).get('data', {})
    if detail.get('gameId') != 78022:
        raise RuntimeError('This project is not Minecraft Bedrock content.')
    payload['distributionAllowed'] = detail.get('allowModDistribution') is not False
    website = detail.get('links', {}).get('websiteUrl')
    parsed = urllib.parse.urlsplit(website or '')
    payload['websiteUrl'] = website if parsed.scheme == 'https' and parsed.hostname in ('www.curseforge.com', 'curseforge.com') else None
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
