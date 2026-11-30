"""Nexus Mods for Minecraft Dungeons II (game domain minecraftdungeons2, game ID 10391).

Catalog, project and file listings come from Nexus' public GraphQL API (api.nexusmods.com/v2/graphql), which needs no
key. Downloads follow Nexus' rules (https://help.nexusmods.com/article/114-api-acceptable-use-policy):

- The player's own personal API key, entered in the launcher, is kept in macOS Keychain by BedrockCredentials (service
  "Blockintosh Nexus Mods") and read only for a download the player starts. It is never logged or passed as an argument.
- Premium members get download links from the v1 API (download_link.json).
- Everyone else downloads on the website: "Mod Manager Download" there opens an nxm:// link in Blockintosh, whose
  key and expiry let the v1 API give that one file's link (as Vortex does). Without that link there's no download.
- Adult-content mods are left out of the catalog.

Every request names the app (Application-Name/Application-Version). A publicly released build must be registered with
Nexus Mods (support@nexusmods.com) first; an SSO application slug for key-free sign-in is issued by Nexus staff.
"""
import html
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from launcher_paths import DATA, ROOT

DOMAIN = 'minecraftdungeons2'
GAME_ID = 10391
GRAPHQL = 'https://api.nexusmods.com/v2/graphql'
API = 'https://api.nexusmods.com/v1'
WEBSITE = 'https://www.nexusmods.com/' + DOMAIN
ACCOUNT = DATA / 'dungeons' / 'mods' / 'nexus-account.json'
SORTS = {'popular': 'endorsements', 'downloads': 'downloads', 'updated': 'updatedAt', 'newest': 'createdAt'}
PAGE_SIZE = 20
IMAGE_HOSTS = ('staticdelivery.nexusmods.com',)
DOWNLOAD_HOSTS = ('nexus-cdn.com', 'nexusmods.com')
# File categories Nexus lists on a mod's Files tab; archived and removed files can't be downloaded
LISTED = {'MAIN': 'Main', 'UPDATE': 'Update', 'OPTIONAL': 'Optional', 'MISCELLANEOUS': 'Miscellaneous',
          'OLD_VERSION': 'Old version'}


def application_headers():
    try:
        version = json.loads((ROOT / 'release.json').read_text())['version']
    except (OSError, ValueError, KeyError):
        version = '0'
    return {'Application-Name': 'Blockintosh', 'Application-Version': str(version), 'User-Agent': 'Blockintosh/' + str(version)}


def _request(url, *, data=None, headers=None):
    request = urllib.request.Request(url, data=data, headers={'Accept': 'application/json', **application_headers(),
                                                              **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = response.read(8 * 1024 * 1024 + 1)
        if len(body) > 8 * 1024 * 1024:
            raise RuntimeError('The Nexus Mods response was too large.')
        return json.loads(body)
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise RuntimeError('Nexus Mods is limiting requests right now. Try again later.') from None
        if error.code == 401:
            raise RuntimeError('Nexus Mods didn\'t accept your API key. Enter it again in the Mods tab.') from None
        if error.code in (403, 410):
            raise RuntimeError('Nexus Mods didn\'t allow this download. Premium members can install from the '
                               'launcher; otherwise use Mod Manager Download on the mod\'s Files page, and use the '
                               'link soon after (they expire).') from None
        raise RuntimeError('Nexus Mods could not load this (HTTP ' + str(error.code) + ').') from None
    except (OSError, ValueError):
        raise RuntimeError('Could not reach Nexus Mods. Check your connection and try again.') from None


def graphql(query, variables=None):
    payload = _request(GRAPHQL, data=json.dumps({'query': query, 'variables': variables or {}}).encode(),
                       headers={'Content-Type': 'application/json'})
    if not isinstance(payload, dict) or payload.get('errors') or not isinstance(payload.get('data'), dict):
        raise RuntimeError('Nexus Mods returned an invalid response.')
    return payload['data']


def image_url(value):
    from launcher_dungeons_mods import https_host
    return https_host(value, IMAGE_HOSTS) if isinstance(value, str) else None


def project_url(mod_id, file_id=None):
    url = WEBSITE + '/mods/' + str(int(mod_id))
    return url + '?tab=files&file_id=' + str(int(file_id)) + '&nmm=1' if file_id is not None else url


MOD_FIELDS = ('modId name summary author uploader { name } thumbnailUrl pictureUrl downloads endorsements updatedAt '
              'createdAt version adultContent')


def _project(node):
    return {'id': node.get('modId'), 'name': node.get('name') or '', 'summary': node.get('summary') or '',
            'author': node.get('author') or (node.get('uploader') or {}).get('name') or '',
            'thumbnailUrl': image_url(node.get('thumbnailUrl')), 'downloads': node.get('downloads'),
            'updatedAt': node.get('updatedAt')}


def search(query='', sort='popular', page=0):
    if sort not in SORTS or not 0 <= page <= 500:
        raise RuntimeError('Invalid Nexus Mods search filter.')
    filters = {'gameDomainName': [{'value': DOMAIN}], 'adultContent': [{'value': False}]}
    if query.strip():
        filters['name'] = [{'value': query.strip()[:100], 'op': 'WILDCARD'}]
    data = graphql('query($filter: ModsFilter, $sort: [ModsSort!], $offset: Int, $count: Int) { mods(filter: $filter, '
                   'sort: $sort, offset: $offset, count: $count) { totalCount nodes { ' + MOD_FIELDS + ' } } }',
                   {'filter': filters, 'sort': [{SORTS[sort]: {'direction': 'DESC'}}], 'offset': page * PAGE_SIZE,
                    'count': PAGE_SIZE})
    mods = data.get('mods') or {}
    nodes = [node for node in mods.get('nodes') or [] if isinstance(node, dict) and not node.get('adultContent')]
    return {'results': [_project(node) for node in nodes], 'total': int(mods.get('totalCount') or 0),
            'page': page, 'pageSize': PAGE_SIZE}


def bbcode_text(value):
    """Nexus descriptions (BBCode with <br />) as plain text, keeping link addresses, without images or embeds."""
    text = re.sub(r'<br\s*/?>', '\n', str(value or ''), flags=re.I)
    text = re.sub(r'\[(img|youtube|video|spoiler-img)[^\]]*\].*?\[/\1\]', '', text, flags=re.I | re.S)
    text = re.sub(r'\[url=([^\]]+)\](.*?)\[/url\]', lambda match: match.group(2) + (
        ' (' + match.group(1).strip('"\'') + ')' if match.group(1).strip('"\'').startswith(('https://', 'http://')) else ''),
        text, flags=re.I | re.S)
    text = re.sub(r'\[\*\]', '• ', text)
    text = re.sub(r'\[/?[a-z]+(=[^\]]*)?\]', '', text, flags=re.I)
    text = re.sub(r'<[^>]+>', '', text)
    text = html.unescape(text)
    return re.sub(r'\n[ \t\r]*\n[ \t\r\n]*', '\n\n', text).strip()[:100000]


def details(mod_id):
    if mod_id <= 0:
        raise RuntimeError('Invalid Nexus Mods project.')
    data = graphql('query($ids: [CompositeIdInput!]!) { legacyMods(ids: $ids) { nodes { ' + MOD_FIELDS +
                   ' description gameId modCategory { name } modRequirements { nexusRequirements { nodes { modId '
                   'modName gameId notes externalRequirement url } } } } } }',
                   {'ids': [{'gameId': GAME_ID, 'modId': mod_id}]})
    nodes = (data.get('legacyMods') or {}).get('nodes') or []
    node = nodes[0] if nodes and isinstance(nodes[0], dict) else None
    if node is None or node.get('modId') != mod_id or str(node.get('gameId', GAME_ID)) != str(GAME_ID):
        raise RuntimeError('This project is not a Minecraft Dungeons II mod on Nexus Mods.')
    if node.get('adultContent'):
        raise RuntimeError('This mod is marked as adult content, which Blockintosh doesn\'t show.')
    requirements = []
    for item in ((node.get('modRequirements') or {}).get('nexusRequirements') or {}).get('nodes') or []:
        same_game = str(item.get('gameId')) == str(GAME_ID) and str(item.get('modId', '')).isdigit()
        requirements.append({'name': item.get('modName') or 'Another mod', 'notes': item.get('notes') or '',
                             'project': int(item['modId']) if same_game and not item.get('externalRequirement') else None})
    project = _project(node)
    picture = image_url(node.get('pictureUrl'))
    return {'id': mod_id, 'name': project['name'], 'summary': project['summary'], 'authors': [project['author']],
            'description': bbcode_text(node.get('description')), 'descriptionError': None,
            'logoUrl': project['thumbnailUrl'], 'screenshots': [{'id': 0, 'url': picture, 'title': ''}] if picture else [],
            'categories': [(node.get('modCategory') or {}).get('name')] if (node.get('modCategory') or {}).get('name') else [],
            'downloadCount': node.get('downloads') or 0, 'endorsements': node.get('endorsements'),
            'dateModified': node.get('updatedAt'), 'version': node.get('version'),
            'distributionAllowed': True, 'websiteUrl': project_url(mod_id), 'requirements': requirements}


def _files(mod_id):
    data = graphql('query($mod: ID!, $game: ID!) { modFiles(modId: $mod, gameId: $game) { fileId name version category '
                   'detectedFileExtension sizeInBytes date description primary } }',
                   {'mod': str(mod_id), 'game': str(GAME_ID)})
    return [item for item in data.get('modFiles') or [] if isinstance(item, dict)]


def files(mod_id):
    """The mod's downloadable files, newest first, and how this player can download them."""
    from datetime import datetime, timezone
    from launcher_dungeons_mods import ARCHIVE_SUFFIXES, PAK_SUFFIXES
    if mod_id <= 0:
        raise RuntimeError('Invalid Nexus Mods project.')
    listed = []
    for item in sorted(_files(mod_id), key=lambda item: item.get('date') or 0, reverse=True):
        if item.get('category') not in LISTED:
            continue
        extension = '.' + str(item.get('detectedFileExtension') or '').lower().lstrip('.')
        installable = extension in ARCHIVE_SUFFIXES + PAK_SUFFIXES
        date = item.get('date')
        listed.append({'id': item.get('fileId'), 'name': item.get('name') or 'File', 'version': item.get('version'),
                       'fileName': None, 'format': extension.lstrip('.').upper(),
                       'size': int(item['sizeInBytes']) if str(item.get('sizeInBytes', '')).isdigit() else None,
                       'date': datetime.fromtimestamp(date, timezone.utc).isoformat() if isinstance(date, int) else None,
                       'label': LISTED[item['category']], 'description': bbcode_text(item.get('description')),
                       'primary': bool(item.get('primary')), 'installable': installable,
                       'note': None if installable else 'Installers (' + extension.lstrip('.') + ') aren\'t mods Blockintosh can add',
                       'websiteUrl': project_url(mod_id, item.get('fileId'))})
    account = status()
    return {'files': listed, 'websiteUrl': project_url(mod_id), 'distributionAllowed': True, 'hasNext': False,
            'download': 'direct' if account.get('premium') else 'website', 'account': account}


# The player's personal API key (Keychain) and what Nexus says about it

def _helper():
    return Path(os.environ.get('BOM_CREDENTIAL_HELPER', ROOT / 'artifacts/BedrockOnMacOS.app/Contents/MacOS/BedrockCredentials'))


def _keychain(action):
    helper = _helper()
    if not helper.is_file():
        raise RuntimeError('Rebuild the native launcher to keep a Nexus Mods key in Keychain.')
    try:
        result = subprocess.run([str(helper)], input=json.dumps({'action': 'nexus-' + action, 'account': 'personal'}),
                                capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError('The Keychain operation did not complete. Try again.') from None
    if result.returncode:
        # never surface the helper's input or output
        raise RuntimeError('Could not access the Nexus Mods Keychain entry. Allow access in the Keychain prompt and try again.')
    try:
        payload = json.loads(result.stdout)
    except ValueError:
        raise RuntimeError('The Keychain helper returned an invalid response.') from None
    return payload.get('value') if isinstance(payload, dict) else None


def api_key():
    key = _keychain('read')
    if not key:
        raise RuntimeError('Add your Nexus Mods personal API key in the Mods tab first.')
    return key


def status():
    """What the last check of the player's key said (name, premium), without reading Keychain."""
    try:
        value = json.loads(ACCOUNT.read_text())
    except (OSError, ValueError):
        return {'configured': False}
    if not isinstance(value, dict):
        return {'configured': False}
    return {'configured': True, 'name': value.get('name'), 'premium': bool(value.get('premium')),
            'supporter': bool(value.get('supporter'))}


def validate():
    """Check the key in Keychain with Nexus and remember who it belongs to (not the key)."""
    from launcher_profiles import atomic_json
    user = _request(API + '/users/validate.json', headers={'apikey': api_key()})
    if not isinstance(user, dict) or not user.get('name'):
        raise RuntimeError('Nexus Mods returned an invalid account.')
    atomic_json(ACCOUNT, {'name': user.get('name'), 'userId': user.get('user_id'),
                          'premium': bool(user.get('is_premium')), 'supporter': bool(user.get('is_supporter'))})
    return status()


def forget():
    _keychain('delete')
    ACCOUNT.unlink(missing_ok=True)
    return status()


def parse_nxm(url):
    """An nxm:// link from Mod Manager Download: (mod, file, {'key', 'expires'}), for Dungeons II only."""
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        raise RuntimeError('That isn\'t a Nexus Mods download link.') from None
    match = re.fullmatch(r'/mods/(\d{1,9})/files/(\d{1,12})', parsed.path or '')
    if parsed.scheme != 'nxm' or not match:
        raise RuntimeError('That isn\'t a Nexus Mods download link.')
    if (parsed.hostname or '').lower() != DOMAIN:
        raise RuntimeError('That Nexus Mods link is for another game. Blockintosh installs Minecraft Dungeons II mods.')
    query = dict(urllib.parse.parse_qsl(parsed.query))
    key, expires = query.get('key', ''), query.get('expires', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,200}', key) or not expires.isdigit():
        raise RuntimeError('That Nexus Mods link is incomplete. Use Mod Manager Download on the Files page again.')
    return int(match.group(1)), int(match.group(2)), {'key': key, 'expires': expires}


def download_links(mod_id, file_id, grant=None):
    """The file's CDN links: premium members' with the key alone, everyone's with an nxm link's grant."""
    url = API + '/games/' + DOMAIN + '/mods/' + str(mod_id) + '/files/' + str(file_id) + '/download_link.json'
    if grant:
        url += '?' + urllib.parse.urlencode({'key': grant['key'], 'expires': grant['expires']})
    elif not status().get('premium'):
        raise RuntimeError('Downloading in the launcher needs Nexus Mods Premium. Use Mod Manager Download on the '
                           'mod\'s Files page instead.')
    links = _request(url, headers={'apikey': api_key()})
    from launcher_dungeons_mods import https_host
    found = [item.get('URI') for item in links if isinstance(item, dict) and https_host(item.get('URI'), DOWNLOAD_HOSTS)] \
        if isinstance(links, list) else []
    if not found:
        raise RuntimeError('Nexus Mods didn\'t return a download for this file.')
    return found


def install(mod_id, file_id, grant=None):
    import launcher_dungeons_mods as mods
    mods.require_closed('dungeons2')
    if mods.installed_from('dungeons2', 'nexus', mod_id, file_id):
        raise RuntimeError('This file is already installed.')
    project = details(mod_id)
    selected = next((item for item in _files(mod_id) if item.get('fileId') == file_id), None)
    if selected is None or selected.get('category') not in LISTED:
        raise RuntimeError('This file is no longer available on Nexus Mods.')
    extension = '.' + str(selected.get('detectedFileExtension') or '').lower().lstrip('.')
    if extension not in mods.ARCHIVE_SUFFIXES + mods.PAK_SUFFIXES:
        raise RuntimeError('This file is an installer (' + extension.lstrip('.') + '), not a mod Blockintosh can add.')
    size = int(selected['sizeInBytes']) if str(selected.get('sizeInBytes', '')).isdigit() else None
    links = download_links(mod_id, file_id, grant)
    label = project['name'] + ' ' + str(selected.get('version') or '')
    print('Downloading ' + label.strip() + ' from Nexus Mods', flush=True)
    with tempfile.TemporaryDirectory(prefix='bom-nexus-') as temporary:
        archive = Path(temporary) / ('download' + extension)
        mods.download(links[0], archive, _download_host, expected_length=size,
                      headers=application_headers())
        mods.install_files('dungeons2', archive, {
            'provider': 'nexus', 'project': mod_id, 'file': file_id, 'name': project['name'],
            'version': selected.get('version'), 'fileName': selected.get('name'),
            'author': project['authors'][0] if project['authors'] else None, 'thumbnailUrl': project['logoUrl'],
            'websiteUrl': project['websiteUrl'],
            'requires': [item['name'] for item in project['requirements']]}, label=label.strip())
    if project['requirements']:
        print('This mod needs: ' + ', '.join(item['name'] for item in project['requirements']) +
              '. Install those too if you haven\'t.', flush=True)


def _download_host(url):
    from launcher_dungeons_mods import https_host
    if not https_host(url, DOWNLOAD_HOSTS):
        raise RuntimeError('Nexus Mods returned an unsupported download address.')
    return url


def install_link(url):
    mod_id, file_id, grant = parse_nxm(url)
    install(mod_id, file_id, grant)

