"""Local classic-skin discovery and bounded Xbox gamerpic caching.

Status polling only returns local paths. Authenticated requests happen during
sign-in or an explicit picture refresh; bearer tokens never leave the backend.
"""
import json
from pathlib import Path, PurePosixPath
import re
import struct
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

from launcher_content import options_files, shared_content, managed_path
from launcher_profiles import atomic_json

MAX_IMAGE = 4 * 1024 * 1024
IMAGE_HOSTS = {'images-eds.xboxlive.com', 'images-eds-ssl.xboxlive.com', 'images.xboxlive.com',
               'store-images.s-microsoft.com', 'avatar-ssl.xboxlive.com'}


def local_image(path, root):
    path, root = Path(path), Path(root)
    try:
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            return None
        if path.is_file() and 0 < path.stat().st_size <= MAX_IMAGE:
            return str(path)
    except OSError:
        pass
    return None


def cached_gamerpic(folder, linked=True, xuid=None):
    if not linked or Path(folder).is_symlink():
        return None
    try:
        marker = read_json(Path(folder) / 'gamerpic.json')
        if xuid is not None and marker.get('xuid') != xuid:
            return None
    except (OSError, ValueError, TypeError):
        return None
    return local_image(Path(folder) / 'gamerpic.png', folder)


def read_json(path):
    if path.is_symlink() or path.stat().st_size > 1024 * 1024:
        raise ValueError
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError
    return value


def selected_skin(prefix, xuid=None, game_dirs=()):
    """Resolve the exact selected skin in its account's readable local packs.

    Character Creator, encrypted Marketplace packs, and unidentified textures
    deliberately have no result. Never select an arbitrary skin from a pack.
    """
    try:
        candidates = []
        for path in options_files(prefix):
            boundary = path.parent.parent if managed_path(path, prefix) else prefix
            if not local_image(path, boundary):
                continue
            values = dict(line.split(':', 1) for line in path.read_text().splitlines() if ':' in line)
            # Modern Bedrock directory names may be local user IDs rather than
            # XUIDs. Its own last_xuid setting supplies the account binding.
            matches = (values.get('last_xuid') == str(xuid) or
                       ('last_xuid' not in values and path.parents[3].name == str(xuid))) if xuid else path.parents[3].name == 'Shared'
            if matches:
                candidates.append((path, values))
        if not candidates:
            return None
        options, values = max(candidates, key=lambda candidate: candidate[0].stat().st_mtime_ns)
        selected = values.get('game_skintypefull', '')
        match = re.fullmatch(r'([0-9a-fA-F-]{36})_(.{1,200})', selected)
        if not match:
            return None
        pack_id, skin_id = str(uuid.UUID(match[1])), match[2]
        content = options.parent.parent
        roots = [content / 'skin_packs', content / 'custom_skins',
                 shared_content(prefix) / 'skin_packs', shared_content(prefix) / 'custom_skins']
        roots += [Path(game) / 'data/skin_packs' for game in game_dirs]
        for root in dict.fromkeys(roots):
            if root.is_symlink():
                continue
            folders = [root] + list(root.glob('*'))[:500]
            for folder in folders:
                if folder.is_symlink() or not folder.is_dir():
                    continue
                try:
                    manifest = read_json(folder / 'manifest.json')
                    if str(uuid.UUID(manifest['header']['uuid'])) != pack_id:
                        continue
                    skins = read_json(folder / 'skins.json').get('skins', [])
                    for skin in skins:
                        if not isinstance(skin, dict) or skin.get('localization_name') != skin_id:
                            continue
                        texture = skin.get('texture')
                        if not isinstance(texture, str) or '\\' in texture:
                            continue
                        relative = PurePosixPath(texture)
                        if relative.is_absolute() or '..' in relative.parts or relative.suffix.lower() != '.png':
                            continue
                        path = folder.joinpath(*relative.parts)
                        result = local_image(path, folder)
                        if result:
                            return result
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    continue
    except (OSError, ValueError, TypeError, RuntimeError):
        pass
    return None


def image_url(value):
    if not isinstance(value, str) or len(value) > 8192:
        raise ValueError
    parsed = urllib.parse.urlsplit(value)
    # Some Xbox profile responses still advertise http. Use TLS for images.
    if (parsed.scheme not in ('http', 'https') or parsed.hostname not in IMAGE_HOSTS
            or parsed.username or parsed.password or parsed.port not in (None, 443)
            or parsed.fragment):
        raise ValueError
    return urllib.parse.urlunsplit(('https', parsed.netloc, parsed.path, parsed.query, ''))


class ImageRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return super().redirect_request(request, fp, code, msg, headers, image_url(newurl))


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise ValueError('Profile service redirected.')


def fetch_gamerpic(folder, payload, force=False):
    """Best effort: picture failures must never interrupt Xbox sign-in/play."""
    if not isinstance(payload, dict):
        return False
    folder = Path(folder)
    existing = cached_gamerpic(folder, xuid=payload.get('xbl_xuid'))
    try:
        if existing and not force and time.time() - Path(existing).stat().st_mtime < 86400:
            return True
        token, uhs, xuid = (payload.get(k) for k in ('xbl_token', 'xbl_uhs', 'xbl_xuid'))
        if (not all(isinstance(v, str) and v and '\n' not in v and '\r' not in v for v in (token, uhs, xuid))
                or not xuid.isdigit() or len(xuid) > 20 or len(token) > 32767 or len(uhs) > 100):
            return False
        expiry = datetime.fromisoformat(payload.get('xbl_token_expiry', '').replace('Z', '+00:00'))
        if expiry <= datetime.now(timezone.utc):
            return False
        request = urllib.request.Request(
            'https://profile.xboxlive.com/users/xuid(' + xuid + ')/profile/settings?settings=GameDisplayPicRaw',
            headers={'Authorization': 'XBL3.0 x=' + uhs + ';' + token,
                     'x-xbl-contract-version': '2', 'Accept': 'application/json',
                     'User-Agent': 'BedrockOnMacOS/0.5'})
        with urllib.request.build_opener(NoRedirects()).open(request, timeout=8) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            return False
        users = json.loads(raw).get('profileUsers', [])
        user = next((u for u in users if str(u.get('id')) == xuid), {})
        settings = user.get('settings', [])
        url = image_url(next(s.get('value') for s in settings if s.get('id') == 'GameDisplayPicRaw'))
        # Do not forward Authorization to the image service or its redirects.
        with urllib.request.build_opener(ImageRedirects()).open(
                urllib.request.Request(url, headers={'User-Agent': 'BedrockOnMacOS/0.5'}), timeout=8) as response:
            image = response.read(MAX_IMAGE + 1)
        # Ask Xbox for a PNG; also accept JPEG gamerpics. Native ImageIO performs
        # full decode and size checks before showing it.
        if not 0 < len(image) <= MAX_IMAGE or not (image.startswith(b'\x89PNG\r\n\x1a\n') or image.startswith(b'\xff\xd8\xff')):
            return False
        if image.startswith(b'\x89PNG'):
            if len(image) < 24:
                return False
            width, height = struct.unpack('>II', image[16:24])
            if not 0 < width <= 4096 or not 0 < height <= 4096:
                return False
        if folder.is_symlink() or (folder / 'gamerpic.png').is_symlink():
            return False
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile(dir=folder, prefix='.gamerpic-', delete=False) as output:
            staged = Path(output.name)
            output.write(image)
        try:
            staged.chmod(0o600)
            staged.replace(folder / 'gamerpic.png')
            atomic_json(folder / 'gamerpic.json', {'xuid': xuid})
        finally:
            staged.unlink(missing_ok=True)
        return True
    except (OSError, ValueError, TypeError, AttributeError, KeyError, StopIteration):
        return False
