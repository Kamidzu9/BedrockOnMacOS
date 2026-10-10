"""Publish the selected account's Minecraft presence during its game session.

Adapted from pinned BedrockOnLinux bol/presence.py (MIT); see
licenses/BedrockOnLinux-MIT.txt. The Xbox token determines the title. No title
or session is invented, and this does not advertise a joinable world.
"""
from datetime import datetime, timezone
import json
import threading
import time
import urllib.error
import urllib.request

import launcher_accounts as accounts
import launcher_graphics as graphics
import launcher_profiles as profiles
import launcher_xbox as xbox
from launcher_pictures import NoRedirects

HEARTBEAT_SECONDS = 240
RETRY_SECONDS = 30


def enabled(profile):
    path = graphics.settings_path(profile)
    if not path.exists():
        return True
    if path.is_symlink() or path.stat().st_size > 16384:
        raise RuntimeError('The profile launch settings are invalid.')
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise RuntimeError('The profile launch settings are invalid.')
    return value.get('xboxPresence', True) is not False


def save(profile, value):
    path = graphics.settings_path(profile)
    if path.is_symlink() or path.parent.is_symlink() or path.exists() and path.stat().st_size > 16384:
        raise RuntimeError('The profile launch settings are invalid.')
    settings = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(settings, dict):
        raise RuntimeError('The profile launch settings are invalid.')
    settings.setdefault('graphicsBackend', graphics.DEFAULT)
    profiles.atomic_json(path, {**settings, 'xboxPresence': bool(value)})


class Credentials:
    # No repr containing the authorization token.
    def __init__(self, token, uhs, xuid, expiry, signing_blob=None):
        self.token, self.uhs, self.xuid, self.expiry = token, uhs, xuid, expiry
        self.signing_blob = signing_blob

    def usable(self):
        return self.expiry > time.time() + 60


def credentials(profile):
    identifier = accounts.resolve(profile)
    if identifier is None:
        return None
    payload = xbox.preauth._load_online_preauth(xbox.account_folder(identifier) / 'winegdk-preauth/device.json')
    if not isinstance(payload, dict):
        return None
    try:
        token, uhs, xuid = (payload.get(key) for key in ('xbl_token', 'xbl_uhs', 'xbl_xuid'))
        if (not all(isinstance(value, str) and value and '\n' not in value and '\r' not in value for value in (token, uhs, xuid))
                or not xuid.isascii() or not xuid.isdigit() or len(xuid) > 20 or len(token) > 32767 or len(uhs) > 100):
            return None
        expiry = datetime.fromisoformat(payload.get('xbl_token_expiry', '').replace('Z', '+00:00'))
        if expiry.tzinfo is None:
            return None
        result = Credentials(token, uhs, xuid, expiry.timestamp(), payload.get('ecc_private_blob_b64'))
        return result if result.usable() else None
    except (ValueError, TypeError, AttributeError):
        return None


def write_state(credential, state, timeout=8, opener=None):
    if state not in ('active', 'inactive'):
        raise ValueError('Unknown Xbox presence state')
    request = urllib.request.Request(
        'https://userpresence.xboxlive.com/users/xuid(' + credential.xuid + ')/devices/current/titles/current',
        data=json.dumps({'state': state}).encode(), method='POST',
        headers={'Authorization': 'XBL3.0 x=' + credential.uhs + ';' + credential.token,
                 'x-xbl-contract-version': '3', 'Content-Type': 'application/json',
                 'Accept': 'application/json', 'Accept-Language': 'en-US'})
    try:
        with (opener or urllib.request.build_opener(NoRedirects())).open(request, timeout=timeout) as response:
            response.read(4096)
            return response.status
    except urllib.error.HTTPError as error:
        code = error.code
        error.close()
        return code
    except (OSError, ValueError):
        return None


class Session:
    def __init__(self, credential=None, emit=lambda message: None, writer=write_state):
        self.credential = credential
        self.emit, self.writer = emit, writer
        self.stopped = threading.Event()
        self.thread = None

    def start(self):
        if self.credential is None or self.thread is not None:
            return
        self.thread = threading.Thread(target=self.run, name='xbox-presence', daemon=True)
        try:
            self.thread.start()
        except RuntimeError:
            self.thread = None
            self.emit('Xbox presence could not be started; gameplay continues.')

    def stop(self):
        self.stopped.set()
        if self.thread is not None:
            # Allow the bounded active request (8s) and final clear (3s) to
            # finish even when the game closes during the first heartbeat.
            self.thread.join(timeout=12)

    def run(self):
        published = False
        backoff = RETRY_SECONDS
        try:
            while not self.stopped.is_set() and self.credential.usable():
                code = self.writer(self.credential, 'active')
                if code == 200:
                    if not published:
                        self.emit('Xbox presence: online as Minecraft.')
                    published = True
                    backoff = RETRY_SECONDS
                    if self.stopped.wait(HEARTBEAT_SECONDS):
                        break
                elif code is not None and 400 <= code < 500 and code != 429:
                    self.emit('Xbox presence unavailable (HTTP ' + str(code) + '); gameplay continues.')
                    break
                else:
                    if self.stopped.wait(backoff):
                        break
                    backoff = min(backoff * 2, HEARTBEAT_SECONDS)
        except Exception:
            self.emit('Xbox presence could not be updated; gameplay continues.')
        finally:
            if published:
                try:
                    code = self.writer(self.credential, 'inactive', timeout=3)
                    self.emit('Xbox presence cleared.' if code == 200 else
                              'Xbox presence will expire after its last heartbeat.')
                except Exception:
                    self.emit('Xbox presence will expire after its last heartbeat.')


def session(profile, emit=lambda message: None):
    try:
        if not enabled(profile):
            return Session()
        credential = credentials(profile)
        if credential is None:
            emit('Xbox presence has no usable credentials; gameplay continues.')
        return Session(credential, emit)
    except (OSError, ValueError, TypeError, RuntimeError):
        emit('Xbox presence could not be prepared; gameplay continues.')
        return Session()
