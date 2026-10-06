"""Account-bound pictures, exact skin selection, and safe optional downloads."""
import base64
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_pictures as pictures
import launcher_accounts as accounts
import launcher_profiles as profiles

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jC9sAAAAASUVORK5CYII=')
PACK = '18c711de-4e7c-af8a-2fe7-54546bb044d2'


class PictureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder = self.root / 'accounts/default'
        self.folder.mkdir(parents=True)
        self.payload = {'xbl_xuid': '12345', 'xbl_uhs': 'user-hash', 'xbl_token': 'private-token',
                        'xbl_token_expiry': '2099-01-01T00:00:00Z'}

    @contextmanager
    def responses(self, picture_url='https://images-eds.xboxlive.com/image?format=png', image=PNG):
        profile = Mock()
        profile.__enter__ = Mock(return_value=profile); profile.__exit__ = Mock(return_value=False)
        profile.read.return_value = json.dumps({'profileUsers': [{'id': '12345', 'settings': [
            {'id': 'GameDisplayPicRaw', 'value': picture_url}]}]}).encode()
        photo = Mock()
        photo.__enter__ = Mock(return_value=photo); photo.__exit__ = Mock(return_value=False)
        photo.read.return_value = image
        first, second = Mock(), Mock()
        first.open.return_value = profile; second.open.return_value = photo
        with patch.object(pictures.urllib.request, 'build_opener', side_effect=[first, second]) as factory:
            yield first, second, factory

    def test_authorization_is_only_sent_to_profile_and_cache_is_identity_bound(self):
        with self.responses() as (profile, photo, _):
            self.assertTrue(pictures.fetch_gamerpic(self.folder, self.payload))
        self.assertEqual(profile.open.call_args.args[0].get_header('Authorization'), 'XBL3.0 x=user-hash;private-token')
        self.assertIsNone(photo.open.call_args.args[0].get_header('Authorization'))
        self.assertEqual((self.folder / 'gamerpic.png').read_bytes(), PNG)
        self.assertEqual(pictures.cached_gamerpic(self.folder, xuid='12345'), str(self.folder / 'gamerpic.png'))
        self.assertIsNone(pictures.cached_gamerpic(self.folder, xuid='98765'))
        self.assertIsNone(pictures.cached_gamerpic(self.folder, linked=False))
        self.assertNotIn('private-token', (self.folder / 'gamerpic.json').read_text())
        self.assertEqual((self.folder / 'gamerpic.png').stat().st_mode & 0o777, 0o600)

    def test_wrong_identity_and_untrusted_image_host_are_not_downloaded(self):
        self.payload['xbl_xuid'] = '98765'
        with self.responses() as (_, photo, _):
            self.assertFalse(pictures.fetch_gamerpic(self.folder, self.payload))
            photo.open.assert_not_called()
        self.payload['xbl_xuid'] = '12345'
        with self.responses(picture_url='https://example.com/photo.png') as (_, photo, _):
            self.assertFalse(pictures.fetch_gamerpic(self.folder, self.payload))
            photo.open.assert_not_called()
        self.assertFalse((self.folder / 'gamerpic.png').exists())

    def test_expired_token_and_invalid_urls_never_download_images(self):
        self.payload['xbl_token_expiry'] = '2000-01-01T00:00:00Z'
        with patch.object(pictures.urllib.request, 'build_opener') as factory:
            self.assertFalse(pictures.fetch_gamerpic(self.folder, self.payload)); factory.assert_not_called()
        for url in ['https://example.com/a.png', 'https://images-eds.xboxlive.com.evil.test/a',
                    'https://user:secret@images-eds.xboxlive.com/a', 'file:///etc/passwd',
                    'https://images-eds.xboxlive.com:444/a', 'https://images-eds.xboxlive.com/a#fragment']:
            with self.assertRaises(ValueError): pictures.image_url(url)
        self.assertEqual(pictures.image_url('http://images-eds.xboxlive.com/a'), 'https://images-eds.xboxlive.com/a')
        self.assertEqual(pictures.image_url('https://images-eds-ssl.xboxlive.com/a'), 'https://images-eds-ssl.xboxlive.com/a')

    def test_failed_or_oversized_refresh_keeps_previous_image(self):
        with self.responses(): self.assertTrue(pictures.fetch_gamerpic(self.folder, self.payload))
        for value in [b'not an image', PNG + bytes(pictures.MAX_IMAGE)]:
            with self.responses(image=value): self.assertFalse(pictures.fetch_gamerpic(self.folder, self.payload, force=True))
            self.assertEqual((self.folder / 'gamerpic.png').read_bytes(), PNG)
        with patch.object(pictures.urllib.request, 'build_opener', side_effect=OSError('private-token')):
            self.assertFalse(pictures.fetch_gamerpic(self.folder, self.payload, force=True))
        with patch.object(pictures.urllib.request, 'build_opener') as factory:
            self.assertTrue(pictures.fetch_gamerpic(self.folder, self.payload)); factory.assert_not_called()

    def test_status_returns_local_path_without_network_or_token_reads(self):
        with self.responses(): pictures.fetch_gamerpic(self.folder, self.payload)
        profiles.atomic_json(self.folder / 'account.json', {'linked': True, 'xuid': '12345', 'gamertag': 'Player'})
        with patch.object(accounts, 'DATA', self.root), patch.object(pictures.urllib.request, 'build_opener') as network:
            result = accounts.metadata('default'); network.assert_not_called()
        self.assertEqual(result['avatarPath'], str(self.folder / 'gamerpic.png'))
        self.assertNotIn('private-token', json.dumps(result))

    def selected_pack(self, user='12345'):
        content = self.root / ('drive_c/users/player/AppData/Roaming/Minecraft Bedrock/Users/' + user + '/games/com.mojang')
        options = content / 'minecraftpe/options.txt'; options.parent.mkdir(parents=True, exist_ok=True)
        options.write_text('game_skintypefull:' + PACK + '_chosen\n')
        folder = content / 'skin_packs/pack'; folder.mkdir(parents=True, exist_ok=True)
        (folder / 'manifest.json').write_text(json.dumps({'header': {'uuid': PACK}}))
        (folder / 'skins.json').write_text(json.dumps({'skins': [
            {'localization_name': 'other', 'texture': 'other.png'},
            {'localization_name': 'chosen', 'texture': 'chosen.png'}]}))
        (folder / 'chosen.png').write_bytes(PNG)
        return folder

    def test_skin_matches_exact_account_pack_and_selected_texture(self):
        folder = self.selected_pack()
        self.assertEqual(pictures.selected_skin(self.root, '12345'), str(folder / 'chosen.png'))
        self.assertIsNone(pictures.selected_skin(self.root, '99999'))
        self.assertIsNone(pictures.selected_skin(self.root))
        shared = self.selected_pack('Shared')
        self.assertEqual(pictures.selected_skin(self.root), str(shared / 'chosen.png'))

    def test_local_user_directory_is_bound_by_bedrocks_last_xuid(self):
        folder = self.selected_pack('local-user-id')
        options = folder.parent.parent / 'minecraftpe/options.txt'
        options.write_text(options.read_text() + 'last_xuid:12345\n')
        self.assertEqual(pictures.selected_skin(self.root, '12345'), str(folder / 'chosen.png'))
        self.assertIsNone(pictures.selected_skin(self.root, '99999'))
        # The folder alone must not override a contradictory account marker.
        numbered = self.selected_pack('99999')
        (numbered.parent.parent / 'minecraftpe/options.txt').write_text('last_xuid:12345\ngame_skintypefull:' + PACK + '_chosen\n')
        self.assertIsNone(pictures.selected_skin(self.root, '99999'))

    def test_skin_path_traversal_symlinks_and_missing_selection_fail_closed(self):
        folder = self.selected_pack()
        skins = folder / 'skins.json'
        for texture in ['../../chosen.png', '/chosen.png', 'a\\chosen.png']:
            skins.write_text(json.dumps({'skins': [{'localization_name': 'chosen', 'texture': texture}]}))
            self.assertIsNone(pictures.selected_skin(self.root, '12345'))
        skins.write_text(json.dumps({'skins': [{'localization_name': 'chosen', 'texture': 'link.png'}]}))
        (folder / 'link.png').symlink_to(folder / 'chosen.png')
        self.assertIsNone(pictures.selected_skin(self.root, '12345'))
        skins.write_text(json.dumps({'skins': [{'localization_name': 'other', 'texture': 'chosen.png'}]}))
        self.assertIsNone(pictures.selected_skin(self.root, '12345'))


if __name__ == '__main__': unittest.main()
