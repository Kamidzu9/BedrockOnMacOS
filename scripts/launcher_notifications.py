"""Account-scoped Xbox RTA notifications. Only normalized events reach the UI.

Wire formats follow Microsoft's xbox-live-api sources:
  Source/Services/RealTimeActivityManager/real_time_activity_connection.cpp
  Source/Services/Notification/{notification_service.cpp,RTA/notification_subscription.cpp}
  Source/Services/Social/social_relationship_change_subscription.cpp

No invite is accepted here: WineGDK's invite/protocol services are unimplemented.
"""
from datetime import datetime
import base64
import hashlib
import json
import os
import signal
import threading
import time
import urllib.request
import uuid

import launcher_accounts as accounts
from launcher_friends import BEDROCK_TITLES, text
from launcher_pictures import NoRedirects
from launcher_presence import credentials

TITLES = {'release': 0x35760C07, 'preview': 0x717D695F}
# launcher_xbox.CLIENT (0000000048183522) authenticates as Minecraft Android.
# notify rejects the Windows title with this token (HTTP 400, errorCode 5),
# even though RTA accepts its subscription. Keep transport identity separate
# from the installed game's edition. See docs/xbox-invites.md.
NOTIFICATION_TITLE = 1739947436
RELEASE_TITLES = BEDROCK_TITLES - {TITLES['preview']}
RELEASE_SCID = '4fc10100-5f7a-4470-899b-280835760c07'
MAX_MESSAGE = 65536


def xuid(value):
    return isinstance(value, str) and value.isascii() and value.isdigit() and 0 < len(value) <= 20


def expiry(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return parsed.timestamp() if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def normalize_invite(data, owner, title, now=None):
    """Reject foreign/expired invites and never expose handles or connection strings."""
    now = time.time() if now is None else now
    if not isinstance(data, dict) or data.get('service') == 'achievements':
        return None
    invite = data.get('inviteHandle')
    if isinstance(invite, dict):
        info = invite.get('inviteInfo')
        attributes = invite.get('inviteAttributes')
        if not isinstance(info, dict) or not isinstance(attributes, dict):
            return None
        invited, sender = invite.get('invitedXuid'), invite.get('senderXuid')
        identity = invite.get('id')
        try:
            if str(uuid.UUID(identity)) != identity.lower():
                return None
            if attributes.get('titleId') is not None:
                invited_title = int(attributes['titleId'])
                compatible = RELEASE_TITLES if title == TITLES['release'] else {title}
                if invited_title not in compatible:
                    return None
        except (ValueError, TypeError, AttributeError):
            return None
        session = invite.get('sessionRef')
        if title == TITLES['release'] and isinstance(session, dict) and session.get('scid') is not None:
            if not isinstance(session['scid'], str) or session['scid'].lower() != RELEASE_SCID:
                return None
        name = text(info.get('senderUniqueModernGamertag') or info.get('sender'), 64)
        end = expiry(invite.get('expiration'))
    else:
        invite = data.get('notificationData')
        if not isinstance(invite, dict) or not isinstance(invite.get('sender'), dict):
            return None
        invited = invite.get('invitedUser')
        sender = invite['sender'].get('xuid')
        name = text(invite['sender'].get('uniqueModernGamertag') or invite['sender'].get('gamertag'), 64)
        end = expiry(invite.get('expirationTime'))
        # MPA doesn't include a title ID in its payload. Its caller must bind
        # it to the edition supported by the confirmed RTA subscription.
        connection = invite.get('connectionString')
        if not isinstance(connection, str) or not connection or len(connection) > 4096:
            return None
        identity = str(title) + ':' + str(sender) + ':' + str(end) + ':' + connection
    if invited != owner or not xuid(sender) or not name or end is None or end <= now:
        return None
    return {'id': 'invite-' + hashlib.sha256(identity.encode()).hexdigest(), 'kind': 'gameInvite',
            'title': name + ' invited you', 'message': 'Minecraft' + (' Preview' if title == TITLES['preview'] else '')
            + ' · Join from the Friends tab in Minecraft.', 'createdAt': now, 'expiresAt': end}


def normalize_social(data, now=None):
    if not isinstance(data, dict):
        return None
    now = time.time() if now is None else now
    kind = data.get('NotificationType')
    if kind == 'IncomingFriendRequestCountChanged':
        count = data.get('Count')
        if isinstance(count, bool) or not isinstance(count, int) or not 0 <= count <= 10000:
            return None
        return {'id': 'friend-requests', 'kind': 'friendRequest', 'title': 'Friend requests',
                'message': str(count) + (' pending friend request' if count == 1 else ' pending friend requests')
                + '. Review in the Xbox app.', 'createdAt': now, 'count': count}
    if kind in ('Added', 'Changed', 'Removed'):
        people = data.get('Xuids')
        if not isinstance(people, list) or not people or len(people) > 10000 or not all(xuid(p) for p in people):
            return None
        # A relationship change isn't necessarily a request or acceptance.
        # Refresh the real friends feed rather than inventing a social event.
        return {'type': 'friendsChanged'}
    return None


def sign_request(credential, method, path, body):
    # Same Xbox PoP wire format as xbox_preauth.py / DeviceAuth_SignRequest,
    # with this authenticated request's Authorization field included.
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    blob = base64.b64decode(credential.signing_blob, validate=True)
    if len(blob) != 104 or blob[:8] != bytes.fromhex('4543533220000000'):
        raise ValueError('Invalid signing key')
    key = ec.derive_private_key(int.from_bytes(blob[72:], 'big'), ec.SECP256R1())
    numbers = key.public_key().public_numbers()
    if numbers.x.to_bytes(32, 'big') + numbers.y.to_bytes(32, 'big') != blob[8:72]:
        raise ValueError('Invalid signing key')
    version = (1).to_bytes(4, 'big')
    timestamp = (int(time.time() * 10_000_000) + 116444736000000000).to_bytes(8, 'big')
    authorization = ('XBL3.0 x=' + credential.uhs + ';' + credential.token).encode()
    signed = b'\0'.join([version, timestamp, method.encode(), path.encode(), authorization, body]) + b'\0'
    signature = key.sign(signed, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(signature)
    return base64.b64encode(version + timestamp + r.to_bytes(32, 'big') + s.to_bytes(32, 'big')).decode()


def endpoint_request(credential, method, path='', body=None):
    data = json.dumps(body, separators=(',', ':')).encode() if body is not None else b''
    resource = '/system/notifications/endpoints' + path
    request = urllib.request.Request('https://notify.xboxlive.com/system/notifications/endpoints' + path,
        data=data if body is not None else None, method=method,
        headers={'Authorization': 'XBL3.0 x=' + credential.uhs + ';' + credential.token,
                 'x-xbl-contract-version': '1', 'Content-Type': 'application/json; charset=utf-8',
                 'Signature': sign_request(credential, method, resource, data),
                 'Accept': 'application/json', 'Accept-Language': 'en-US'})
    with urllib.request.build_opener(NoRedirects()).open(request, timeout=5) as response:
        raw = response.read(MAX_MESSAGE + 1)
    if len(raw) > MAX_MESSAGE:
        raise ValueError('Oversized notification response')
    return json.loads(raw) if raw else {}


def connection(profile, account, edition, emit, stopped, parent, websocket):
    credential = credentials(profile)
    if credential is None:
        emit({'type': 'status', 'state': 'signIn', 'message': 'Refresh Xbox sign-in to receive notifications.'})
        stopped.wait(60)
        return
    title = TITLES[edition]
    invites_supported = edition == 'release'
    resource = 'https://notify.xboxlive.com/users/xuid(' + credential.xuid + ')/deviceId/current/titleId/' + str(NOTIFICATION_TITLE)
    social = 'http://social.xboxlive.com/users/xuid(' + credential.xuid + ')/friends'
    socket = None
    endpoint = None
    try:
        emit({'type': 'status', 'state': 'connecting', 'message': 'Connecting to Xbox notifications…'})
        socket = websocket.create_connection('wss://rta.xboxlive.com/connect', timeout=8,
            header={'Authorization': 'XBL3.0 x=' + credential.uhs + ';' + credential.token},
            subprotocols=['rta.xboxlive.com.V2'], redirect_limit=0)
        socket.settimeout(1)
        if invites_supported:
            socket.send(json.dumps([1, 1, resource]))
        socket.send(json.dumps([1, 2, social]))
        subscriptions = {}
        confirmed = set()
        settled = set() if invites_supported else {1}
        started = time.monotonic()
        while not stopped.is_set() and os.getppid() == parent and accounts.resolve(profile) == account:
            if not credential.usable() or time.monotonic() - started > 5400:
                return  # Reconnect with fresh credentials before RTA's lifetime ends.
            if len(settled) < 2 and time.monotonic() - started > 20:
                raise TimeoutError('Subscription timed out')
            if len(settled) == 2 and len(confirmed) < 2 and time.monotonic() - started > 300:
                return
            try:
                raw = socket.recv()
            except websocket.WebSocketTimeoutException:
                continue
            if not raw or len(raw) > MAX_MESSAGE:
                raise ValueError('Invalid RTA message size')
            message = json.loads(raw)
            if not isinstance(message, list) or not message:
                continue
            if message[0] == 1 and len(message) == 5 and message[1] in ((1, 2) if invites_supported else (2,)):
                source = message[1]
                settled.add(source)
                if message[2] == 0 and isinstance(message[3], int):
                    subscriptions[message[3]] = source
                    confirmed.add(source)
                    if source == 1 and endpoint is None:
                        try:
                            result = endpoint_request(credential, 'POST', body={
                                'systemId': str(uuid.uuid4()), 'endpointUri': resource,
                                'platform': 'Win32', 'transport': 'RTA', 'locale': 'en-US', 'titleId': str(NOTIFICATION_TITLE),
                                'filters': [{'action': 'Include', 'source': 6, 'type': n} for n in (1, 8)]})
                            endpoint = result.get('endpointId')
                            if not isinstance(endpoint, str) or not endpoint or len(endpoint) > 100 or any(c not in '0123456789abcdefABCDEF-' for c in endpoint):
                                endpoint = None
                                raise ValueError('Invalid notification endpoint')
                        except Exception:
                            confirmed.discard(1)
                if len(settled) == 2:
                    if not confirmed:
                        raise ValueError('Subscriptions rejected')
                    status = 'connected' if len(confirmed) == 2 else 'partial'
                    detail = ('Friend request updates are active. Game invites currently support Minecraft release only.' if not invites_supported else
                              'Listening for Xbox invites and friend requests.' if len(confirmed) == 2 else
                              'Friend request updates are active. Game invites are unavailable; retrying automatically.' if 2 in confirmed else
                              'Game invites are active. Friend request updates are unavailable; retrying automatically.')
                    emit({'type': 'status', 'state': status, 'message': detail})
                # Some service revisions include initial social state.
                initial = normalize_social(message[4]) if source == 2 and 2 in confirmed else None
                if initial:
                    emit(initial if 'type' in initial else {'type': 'notification', 'notification': initial})
            elif message[0] == 3 and len(message) == 3:
                source = subscriptions.get(message[1])
                item = (normalize_invite(message[2], credential.xuid, title) if source == 1 and 1 in confirmed
                        else normalize_social(message[2]) if source == 2 and 2 in confirmed else None)
                if item:
                    emit(item if 'type' in item else {'type': 'notification', 'notification': item})
            elif message[0] == 4:
                emit({'type': 'friendsChanged'})
                return
    finally:
        if socket is not None:
            try:
                socket.close(timeout=1)
            except Exception:
                pass
        if endpoint:
            try:
                endpoint_request(credential, 'DELETE', '/' + endpoint)
            except Exception:
                pass  # Never print authenticated HTTP exceptions or bodies.


def watch(profile, account, edition, emit):
    """One worker per selected account/title; graceful stop and bounded reconnects."""
    parent = os.getppid()
    stopped = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stopped.set())
    try:
        import websocket
    except ImportError:
        emit({'accountID': account, 'type': 'status', 'state': 'unavailable',
              'message': 'Notification support needs setup. Run scripts/prepare-launcher-auth.py.'})
        return
    attempt = 0
    def send(event):
        emit({'accountID': account, **event})
    while not stopped.is_set() and os.getppid() == parent and accounts.resolve(profile) == account:
        try:
            connection(profile, account, edition, send, stopped, parent, websocket)
            attempt = 0
        except Exception:
            # Exceptions can embed auth headers, invitation handles or service
            # bodies. UI sees only this stable, redacted status.
            send({'type': 'status', 'state': 'unavailable',
                  'message': 'Xbox notifications are unavailable. Retrying automatically.'})
            attempt = min(attempt + 1, 6)
        stopped.wait(min(300, 5 * 2 ** attempt))
