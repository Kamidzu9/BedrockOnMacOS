import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
import urllib.error
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_friends as friends


class FriendsTests(unittest.TestCase):
    def person(self, identifier, name, title='0', state='Online', active='Active'):
        return {'xuid': identifier, 'gamertag': name, 'presenceState': state,
                'presenceText': 'Playing', 'presenceDetails': [{'TitleId': title, 'State': active}]}

    def test_active_bedrock_first_and_offline_friends_retained(self):
        result = friends.all_friends({'people': [self.person('1', 'Other'),
            self.person('2', 'Minecraft', str(0x35760C07)),
            self.person('3', 'Preview', str(0x717D695F)),
            self.person('4', 'Offline', str(0x35760C07), 'Offline'),
            self.person('5', 'Stale', str(0x35760C07), active='Inactive'),
            self.person('6', 'Minecraft Java')]})
        self.assertEqual([p['id'] for p in result][:2], ['2', '3'])
        self.assertIn('4', [p['id'] for p in result])
        self.assertFalse(next(p for p in result if p['id'] == '4')['online'])
        self.assertEqual(sum(p['bedrock'] for p in result), 2)
        self.assertTrue(all(not p['joinable'] for p in result))

    def test_offline_does_not_read_any_credentials(self):
        with patch.object(friends.accounts, 'resolve', return_value=None), patch.object(friends.xbox.preauth, '_load_online_preauth') as load:
            self.assertEqual(friends.friends('profile')['state'], 'offline')
            load.assert_not_called()

    def test_owner_verified_ios_bedrock_is_in_minecraft_tab(self):
        ios=self.person('1','Mobile friend','1810924247')
        ios['presenceDetails'][0]['Device']='iOS'
        other=self.person('2','Other game','1234')
        other['presenceText']='Minecraft - In the Minecraft Menus'
        result=friends.all_friends({'people':[other,ios]})
        self.assertEqual(result[0]['id'],'1');self.assertTrue(result[0]['bedrock'])
        self.assertFalse(result[1]['bedrock'])

    def test_selected_account_scope_redaction_and_verified_request(self):
        cache = {'xbl_token': 'PRIVATE-TOKEN', 'xbl_uhs': 'user-hash', 'xbl_xuid': '1234',
                 'xbl_token_expiry': '2099-01-01T00:00:00Z'}
        response = io.BytesIO(json.dumps({'people': [self.person('1', 'Friend')]}).encode())
        opener = Mock(); opener.open.side_effect = [response, io.BytesIO(b'{"state":"Offline"}')]
        with patch.object(friends.accounts, 'resolve', return_value='account-b'), patch.object(friends.xbox, 'account_folder', return_value=Path('/account-b')) as folder, patch.object(friends.xbox.preauth, '_load_online_preauth', return_value=cache):
            result = friends.friends('pinned', opener)
        folder.assert_called_once_with('account-b')
        self.assertEqual(result['accountID'], 'account-b')
        self.assertEqual(result['state'], 'ready')
        self.assertEqual(opener.open.call_count, 2)
        self.assertIn('/users/me/people/social/decoration/multiplayer,presenceDetail', opener.open.call_args_list[0].args[0].full_url)
        self.assertEqual(opener.open.call_args_list[0].args[0].get_header('X-xbl-contract-version'), '5')
        self.assertNotIn('PRIVATE-TOKEN', json.dumps(result))
        self.assertNotIn('user-hash', json.dumps(result))

    def test_friends_privacy_error_still_reads_self_and_redacts_service_body(self):
        cache = {'xbl_token': 'PRIVATE', 'xbl_uhs': 'hash', 'xbl_xuid': '1234', 'xbl_token_expiry': '2099-01-01T00:00:00Z'}
        opener = Mock(); opener.open.side_effect = urllib.error.HTTPError('url',403,'PRIVATE',{},io.BytesIO(b'PRIVATE'))
        with patch.object(friends.accounts,'resolve',return_value='account'), patch.object(friends.xbox,'account_folder',return_value=Path('/account')), patch.object(friends.xbox.preauth,'_load_online_preauth',return_value=cache):
            result=friends.friends('profile',opener)
        self.assertEqual(result['state'],'unavailable');self.assertIn('permissions',result['message'])
        self.assertNotIn('PRIVATE',json.dumps(result));self.assertEqual(opener.open.call_count,2)
        self.assertIn('userpresence.xboxlive.com/users/me', opener.open.call_args_list[1].args[0].full_url)
