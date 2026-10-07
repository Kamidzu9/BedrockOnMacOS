"""Bounded, read-only Xbox presence; credentials never enter launcher output.

Request/response fields follow Microsoft's XSAPI PeopleHub implementation:
Source/Services/Social/Manager/peoplehub_service.cpp. Presence alone does not
establish session access or a supported Wine join path.
"""
from datetime import datetime, timezone
import json
import urllib.error
import urllib.request

import launcher_accounts as accounts
import launcher_xbox as xbox
from launcher_pictures import NoRedirects, image_url
from launcher_game_session import rich_activity

# Windows Release/Preview IDs from licensed MicrosoftGame.Config files.
# Mobile/Switch/PlayStation: gophertunnel's platform authentication configs:
# https://github.com/Sandertv/gophertunnel/blob/master/minecraft/auth/xbox.go
# Xbox One/Series: Bedrock's advertised Xbox activity gameTypes:
# https://github.com/MCXboxBroadcast/Broadcaster/issues/216
BEDROCK_TITLES = {
    0x35760C07,  # Windows
    0x717D695F,  # Preview
    1739947436,  # Android / mobile
    1810924247,  # iOS / iPadOS
    1828326430,  # Xbox One / Xbox Series
    2047319603,  # Nintendo Switch
    2044456598,  # PlayStation
}
MAX_RESPONSE = 4 * 1024 * 1024


def text(value, limit=160):
    if not isinstance(value, str):
        return ''
    return ''.join(c for c in value if c.isprintable())[:limit].strip()


def all_friends(payload):
    people = payload.get('people') if isinstance(payload, dict) else None
    if not isinstance(people, list) or len(people) > 10000:
        raise ValueError('Invalid friends response')
    output = {}
    for person in people:
        if not isinstance(person, dict) or person.get('isQuarantined') is True:
            continue
        identifier = person.get('xuid')
        tag = text(person.get('uniqueModernGamertag') or person.get('modernGamertag') or person.get('gamertag'), 64)
        if not isinstance(identifier, str) or not identifier.isascii() or not identifier.isdigit() or len(identifier) > 20 or not tag:
            continue
        # Never classify from a display name: Java Edition and other titles
        # can have similar names. Require an active, known Xbox title ID.
        bedrock = False
        online = person.get('presenceState') in ('Online', 'Away') and person.get('isCloaked') is not True
        details = person.get('presenceDetails')
        for detail in details if isinstance(details, list) else []:
            if (not online or not isinstance(detail, dict)
                    or str(detail.get('State', detail.get('state', ''))).lower() != 'active'):
                continue
            try:
                value = detail.get('TitleId', detail.get('titleId', ''))
                title_id = int(value, 16 if value.lower().startswith('0x') else 10) if isinstance(value, str) else int(value)
                bedrock |= title_id in BEDROCK_TITLES
            except (TypeError, ValueError, OverflowError):
                continue
        presence = 'Offline'
        if online:
            fallback = 'Playing Minecraft' if bedrock else 'Away' if person.get('presenceState') == 'Away' else 'Online'
            presence = text(person.get('presenceText')) or fallback
        try:
            avatar_url = image_url(person.get('displayPicRaw'))
        except (ValueError, TypeError):
            avatar_url = None
        output[identifier] = {'id': identifier, 'name': tag, 'bedrock': bedrock,
            'online': online, 'away': online and person.get('presenceState') == 'Away',
            'presence': presence, 'avatarURL': avatar_url,
            'joinable': False}
    return sorted(output.values(), key=lambda friend: (not friend['bedrock'], not friend['online'], friend['away'], friend['name'].casefold()))


def friends(profile, opener=None):
    identifier = accounts.resolve(profile)
    result = {'accountID': identifier, 'state': 'offline', 'friends': [], 'total': 0, 'selfState': None, 'selfActivity': None,
              'message': 'Select a signed-in Xbox account to see friends.'}
    if identifier is None:
        return result
    result['state'] = 'unavailable'
    result['message'] = 'Xbox friends are unavailable. Retrying automatically; sign in to Xbox again if this persists.'
    folder = xbox.account_folder(identifier)
    payload = xbox.preauth._load_online_preauth(folder / 'winegdk-preauth/device.json')
    if not isinstance(payload, dict):
        return result
    client = None
    try:
        token, uhs, xuid = (payload.get(key) for key in ('xbl_token', 'xbl_uhs', 'xbl_xuid'))
        if (not all(isinstance(value, str) and value and '\n' not in value and '\r' not in value for value in (token, uhs, xuid))
                or not xuid.isascii() or not xuid.isdigit() or len(xuid) > 20 or len(token) > 32767 or len(uhs) > 100):
            return result
        expiry = datetime.fromisoformat(payload.get('xbl_token_expiry', '').replace('Z', '+00:00'))
        if expiry <= datetime.now(timezone.utc):
            result['message'] = 'Xbox sign-in needs refreshing before presence is available.'
            return result
        client = opener or urllib.request.build_opener(NoRedirects())
        # Measured against the live service, matching the pinned Linux port.
        # /users/me binds ownership to the authenticated account, avoiding
        # backend-specific interpretation of an explicit owner XUID.
        request = urllib.request.Request(
            'https://peoplehub.xboxlive.com/users/me/people/social/decoration/multiplayer,presenceDetail',
            headers={'Authorization': 'XBL3.0 x=' + uhs + ';' + token,
                     'x-xbl-contract-version': '5', 'Accept': 'application/json',
                     'Content-Type': 'application/json', 'Accept-Language': 'en-US',
                     'User-Agent': 'BedrockOnMacOS/0.5'})
        with client.open(request, timeout=8) as response:
            raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            return result
        decoded = json.loads(raw)
        result['friends'] = all_friends(decoded)
        result['total'] = len(result['friends'])
        result['state'] = 'ready'
        result['message'] = 'Xbox friends update automatically.'
    except urllib.error.HTTPError as error:
        result['reason'] = 'http-' + str(error.code)
        if error.code == 403:
            result['message'] = 'Xbox privacy or account permissions prevent reading friends.'
        elif error.code == 429:
            result['message'] = 'Xbox asked us to wait. Friends will refresh automatically.'
    except (OSError, ValueError, TypeError, AttributeError) as error:
        result['reason'] = type(error).__name__
    if client is None:
        return result
    # Reading the owner's activity must not depend on friends privacy settings.
    try:
        own = urllib.request.Request('https://userpresence.xboxlive.com/users/me?level=all', headers={
            'Authorization': 'XBL3.0 x=' + uhs + ';' + token, 'x-xbl-contract-version': '3',
            'Accept': 'application/json', 'Accept-Language': 'en-US'})
        with client.open(own, timeout=8) as response:
            raw = response.read(65537)
        if len(raw) <= 65536:
            own_payload = json.loads(raw)
            state = str(own_payload.get('state', '')).capitalize()
            if state in ('Online', 'Away', 'Offline'):
                result['selfState'] = state
            result['selfActivity'] = rich_activity(own_payload)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return result
