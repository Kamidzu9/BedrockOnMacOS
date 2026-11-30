"""Achievements and playtime for Minecraft Dungeons, Dungeons II and Legends, read-only; credentials never enter output.

Xbox: the game's title in the account's title history (titlehub, with its achievement totals), its most recently
unlocked achievements (achievements v2) and its MinutesPlayed statistic (userstats). The title is the one a GDK build's
MicrosoftGame.config names; a Steam build has none, so the title history is searched by the game's name.
Steam: the playtime Steam keeps for the game's app in each local account's localconfig.vdf, beside the Steam client
the installation uses. Steam and Xbox count separately; both are shown where both exist.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import urllib.error
import urllib.request

TITLEHUB = 'https://titlehub.xboxlive.com/users/xuid(%s)/titles/titlehistory/decoration/achievement,image'
ACHIEVEMENTS = ('https://achievements.xboxlive.com/users/xuid(%s)/achievements?titleId=%d&maxItems=%d'
                '&unlockedOnly=true&orderBy=UnlockTime')
USERSTATS = 'https://userstats.xboxlive.com/batch'
# the names a title history gives each game, compared ignoring case
NAMES = {'dungeons': ('minecraft dungeons',), 'dungeons2': ('minecraft dungeons ii', 'minecraft dungeons 2'),
         'legends': ('minecraft legends',)}
MAX_RESPONSE = 4 * 1024 * 1024
RECENT = 4


def text(value, limit=160):
    return re.sub(r'[\x00-\x1f\x7f]', ' ', str(value or '')).strip()[:limit]


def xbox_image(url):
    """An https image on Xbox's own hosts, or None."""
    url = str(url or '')
    match = re.match(r'https://([A-Za-z0-9.-]+)/', url)
    return url[:1000] if match and (match.group(1).endswith('.xboxlive.com') or match.group(1).endswith('.xbox.com')) else None


def credentials(profile):
    """(token, uhs, xuid) of the profile's Xbox account, read as launcher_friends reads it, or None."""
    import launcher_accounts as accounts
    import launcher_xbox as xbox
    identifier = accounts.resolve(profile)
    if identifier is None:
        return None
    payload = xbox.preauth._load_online_preauth(xbox.account_folder(identifier) / 'winegdk-preauth/device.json')
    if not isinstance(payload, dict):
        return None
    token, uhs, xuid = (payload.get(key) for key in ('xbl_token', 'xbl_uhs', 'xbl_xuid'))
    if (not all(isinstance(value, str) and value and '\n' not in value and '\r' not in value for value in (token, uhs, xuid))
            or not xuid.isascii() or not xuid.isdigit() or len(xuid) > 20 or len(token) > 32767 or len(uhs) > 100):
        return None
    try:
        expiry = datetime.fromisoformat(payload.get('xbl_token_expiry', '').replace('Z', '+00:00'))
    except ValueError:
        return None
    return (token, uhs, xuid) if expiry > datetime.now(timezone.utc) else None


def _request(opener, url, token, uhs, version, body=None):
    headers = {'Authorization': 'XBL3.0 x=' + uhs + ';' + token, 'x-xbl-contract-version': version,
               'Accept': 'application/json', 'Accept-Language': 'en-US', 'User-Agent': 'BedrockOnMacOS/0.7'}
    if body is not None:
        headers['Content-Type'] = 'application/json'
    request = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    with opener.open(request, timeout=8) as response:
        raw = response.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise ValueError('response too large')
    return json.loads(raw)


def match_title(titles, game, title_id=None):
    """The game's entry in a title history: by its title ID when known, else by its name."""
    titles = [t for t in titles or [] if isinstance(t, dict)]
    if title_id is not None:
        found = next((t for t in titles if str(t.get('titleId')) == str(title_id)), None)
        if found:
            return found
    names = NAMES.get(game, ())
    exact = [t for t in titles if text(t.get('name')).casefold() in names]
    if exact:
        return exact[0]
    if game == 'dungeons':
        # "Minecraft Dungeons: …" editions, not Dungeons II
        return next((t for t in titles if text(t.get('name')).casefold().startswith('minecraft dungeons')
                     and not re.match(r'minecraft dungeons\s*(ii|2)\b', text(t.get('name')).casefold())), None)
    return next((t for t in titles if any(text(t.get('name')).casefold().startswith(n) for n in names)), None)


def achievement_summary(title):
    """The title history's achievement totals for a title."""
    found = title.get('achievement') if isinstance(title.get('achievement'), dict) else {}
    def number(key):
        value = found.get(key)
        return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    return {'current': number('currentAchievements'), 'total': number('totalAchievements'),
            'gamerscore': number('currentGamerscore'), 'totalGamerscore': number('totalGamerscore'),
            'percent': float(found['progressPercentage']) if isinstance(found.get('progressPercentage'), (int, float)) else None}


def recent_achievements(payload):
    """The most recently unlocked achievements, newest first: name, description, icon and when."""
    output = []
    for item in (payload or {}).get('achievements') or []:
        if not isinstance(item, dict):
            continue
        unlocked = ((item.get('progression') or {}).get('timeUnlocked') or '')
        icon = next((xbox_image(m.get('url')) for m in item.get('mediaAssets') or []
                     if isinstance(m, dict) and str(m.get('type', '')).lower() == 'icon'), None)
        output.append({'name': text(item.get('name'), 120), 'description': text(item.get('description'), 240),
                       'icon': icon, 'unlocked': text(unlocked, 40) or None,
                       'gamerscore': next((int(r.get('value')) for r in item.get('rewards') or []
                                           if isinstance(r, dict) and r.get('type') == 'Gamerscore'
                                           and str(r.get('value', '')).isdigit()), None)})
    output.sort(key=lambda a: a['unlocked'] or '', reverse=True)
    return output[:RECENT]


def minutes_played(payload):
    """MinutesPlayed from a userstats batch answer, or None."""
    for collection in (payload or {}).get('statlistscollection') or []:
        for stat in (collection or {}).get('stats') or []:
            if isinstance(stat, dict) and str(stat.get('name', '')).lower() == 'minutesplayed':
                value = str(stat.get('value', ''))
                if value.isdigit():
                    return int(value)
    return None


def xbox_stats(profile, game, title_id=None, opener=None, found_credentials=None):
    """The account's Xbox record of the game: {titleId, name, image, lastPlayed, achievements, recent, minutes}, or
    a dict with only 'state' and 'message' when it can't be read."""
    found = found_credentials if found_credentials is not None else credentials(profile)
    if not found:
        return {'state': 'offline', 'message': 'Select a signed-in Xbox account to see achievements and playtime.'}
    token, uhs, xuid = found
    opener = opener or urllib.request.build_opener()
    try:
        history = _request(opener, TITLEHUB % xuid, token, uhs, '2')
    except urllib.error.HTTPError as error:
        return {'state': 'unavailable', 'message': 'Xbox answered HTTP %d for your games.' % error.code}
    except (OSError, ValueError) as error:
        return {'state': 'unavailable', 'message': 'Couldn’t reach Xbox for your games (' + type(error).__name__ + ').'}
    title = match_title((history or {}).get('titles'), game, title_id)
    if title is None:
        return {'state': 'none', 'message': 'This Xbox account hasn’t played it yet.'}
    try:
        number = int(str(title.get('titleId')))
    except ValueError:
        return {'state': 'none', 'message': 'This Xbox account hasn’t played it yet.'}
    result = {'state': 'ready', 'titleId': number, 'name': text(title.get('name'), 120),
              'image': xbox_image(title.get('displayImage')),
              'lastPlayed': text((title.get('titleHistory') or {}).get('lastTimePlayed'), 40) or None,
              'achievements': achievement_summary(title), 'recent': [], 'minutes': None}
    try:
        result['recent'] = recent_achievements(_request(opener, ACHIEVEMENTS % (xuid, number, RECENT * 2), token, uhs, '2'))
    except (urllib.error.HTTPError, OSError, ValueError):
        pass
    try:
        result['minutes'] = minutes_played(_request(opener, USERSTATS, token, uhs, '2', {
            'arrangebyfield': 'xuid', 'xuids': [xuid], 'stats': [{'name': 'MinutesPlayed', 'titleid': str(number)}]}))
    except (urllib.error.HTTPError, OSError, ValueError):
        pass
    return result


# ---- Steam ----------------------------------------------------------------------------------------------------------

def parse_vdf(source):
    """Valve's text KeyValues (localconfig.vdf) as nested dicts; keys keep their case."""
    tokens = re.findall(r'"((?:[^"\\]|\\.)*)"|([{}])', source)
    stack, current, key = [], {}, None
    for quoted, brace in tokens:
        if brace == '{':
            child = {}
            if key is not None:
                current[key] = child
            stack.append(current)
            current, key = child, None
        elif brace == '}':
            if not stack:
                break
            current, key = stack.pop(), None
        elif key is None:
            key = quoted
        else:
            current[key] = quoted
            key = None
    return current


def _child(node, *names):
    for name in names:
        if not isinstance(node, dict):
            return None
        node = next((v for k, v in node.items() if k.casefold() == name.casefold()), None)
    return node


def steam_playtime(steam_client, app_id):
    """{'minutes', 'lastPlayed'} of the game in the Steam client's local accounts (the most recently played one), or
    None. steam_client: the Steam client's executable or folder."""
    if not steam_client or not str(app_id or '').isdigit():
        return None
    folder = Path(steam_client)
    folder = folder.parent if folder.suffix.lower() == '.exe' else folder
    best = None
    for config in sorted((folder / 'userdata').glob('*/config/localconfig.vdf')):
        try:
            if config.stat().st_size > 32 * 1024 * 1024:
                continue
            app = _child(parse_vdf(config.read_text(encoding='utf-8', errors='replace')),
                         'UserLocalConfigStore', 'Software', 'Valve', 'Steam', 'apps', str(app_id))
        except OSError:
            continue
        if not isinstance(app, dict):
            continue
        minutes = str(app.get('Playtime') or app.get('playtime') or '')
        last = str(app.get('LastPlayed') or app.get('lastplayed') or '')
        if not minutes.isdigit():
            continue
        entry = {'minutes': int(minutes),
                 'lastPlayed': datetime.fromtimestamp(int(last), timezone.utc).isoformat() if last.isdigit() and int(last) else None}
        if best is None or (entry['lastPlayed'] or '') > (best['lastPlayed'] or ''):
            best = entry
    return best


def stats(profile, game, record, opener=None):
    """What the game page's Achievements and Playtime cards show for an installation record (launcher_dungeons)."""
    import launcher_dungeons as dungeons
    record = record or {}
    title = dungeons.xbox_title(record['path']) if record.get('path') and not record.get('steam') else None
    steam = steam_playtime(record.get('steamClient'), record.get('steamAppId')) if record.get('steam') else None
    return {'game': game, 'xbox': xbox_stats(profile, game, title[1] if title else None, opener),
            'steam': steam, 'source': 'steam' if record.get('steam') else 'xbox' if record else None}
