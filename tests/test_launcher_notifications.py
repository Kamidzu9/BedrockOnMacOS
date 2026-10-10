import base64
import json
import os
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_notifications as notifications
from launcher_presence import Credentials


class NotificationTests(unittest.TestCase):
    def test_signed_registration_binds_method_path_authorization_and_body(self):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
        from cryptography.exceptions import InvalidSignature
        key = ec.generate_private_key(ec.SECP256R1())
        public = key.public_key().public_numbers()
        blob = bytes.fromhex('4543533220000000') + public.x.to_bytes(32, 'big') + public.y.to_bytes(32, 'big') + key.private_numbers().private_value.to_bytes(32, 'big')
        credential = Credentials('token', 'hash', '123', 9999999999, base64.b64encode(blob).decode())
        raw = base64.b64decode(notifications.sign_request(credential, 'POST', '/system/notifications/endpoints', b'{}'))
        self.assertEqual(len(raw), 76)
        signed = b'\0'.join([raw[:4], raw[4:12], b'POST', b'/system/notifications/endpoints', b'XBL3.0 x=hash;token', b'{}']) + b'\0'
        signature = encode_dss_signature(int.from_bytes(raw[12:44], 'big'), int.from_bytes(raw[44:], 'big'))
        key.public_key().verify(signature, signed, ec.ECDSA(hashes.SHA256()))
        with self.assertRaises(InvalidSignature):
            key.public_key().verify(signature, signed.replace(b'token', b'other'), ec.ECDSA(hashes.SHA256()))

    def invite(self):
        return {'inviteHandle': {'id': '00000000-0000-1234-5678-1234567890ab',
            'invitedXuid': '123', 'senderXuid': '456', 'expiration': '2099-01-01T00:00:00Z',
            'inviteAttributes': {'titleId': str(notifications.TITLES['release']), 'context': 'PRIVATE-CONTEXT'},
            'inviteInfo': {'senderUniqueModernGamertag': 'Friend#1234'},
            'inviteProtocol': 'PRIVATE-PROTOCOL', 'sessionRef': {'name': 'PRIVATE-SESSION'}}}

    def test_invite_deduplicated_without_exposing_handle_or_private_data(self):
        data = self.invite()
        one = notifications.normalize_invite(data, '123', notifications.TITLES['release'], now=100)
        two = notifications.normalize_invite(data, '123', notifications.TITLES['release'], now=200)
        self.assertEqual(one['id'], two['id'])
        self.assertEqual(one['title'], 'Friend#1234 invited you')
        self.assertNotIn('PRIVATE', json.dumps(one))
        self.assertNotIn(data['inviteHandle']['id'], json.dumps(one))

    def test_foreign_expired_and_wrong_title_invites_rejected(self):
        data = self.invite()
        self.assertIsNone(notifications.normalize_invite(data, '999', notifications.TITLES['release']))
        self.assertIsNone(notifications.normalize_invite(data, '123', notifications.TITLES['preview']))
        data['inviteHandle']['expiration'] = '2000-01-01T00:00:00Z'
        self.assertIsNone(notifications.normalize_invite(data, '123', notifications.TITLES['release']))
        for bad in (None, [], {}, {'inviteHandle': []}, {'inviteHandle': {'id': 12}}):
            self.assertIsNone(notifications.normalize_invite(bad, '123', notifications.TITLES['release']))

    def test_mpa_connection_string_redacted_and_recipient_checked(self):
        data = {'notificationData': {'invitedUser': '123', 'sender': {'xuid': '456', 'gamertag': 'Friend'},
            'connectionString': 'PRIVATE-CONNECTION', 'expirationTime': '2099-01-01T00:00:00Z'}}
        item = notifications.normalize_invite(data, '123', notifications.TITLES['preview'])
        self.assertIn('Preview', item['message'])
        self.assertNotIn('PRIVATE', json.dumps(item))
        self.assertIsNone(notifications.normalize_invite(data, '789', notifications.TITLES['preview']))

    def test_friend_request_zero_is_valid_but_malformed_counts_rejected(self):
        for count in (0, 1, 10000):
            item = notifications.normalize_social({'NotificationType': 'IncomingFriendRequestCountChanged', 'Count': count})
            self.assertEqual(item['count'], count)
            self.assertEqual(item['id'], 'friend-requests')
        for count in (True, -1, 10001, '2', None):
            self.assertIsNone(notifications.normalize_social({'NotificationType': 'IncomingFriendRequestCountChanged', 'Count': count}))

    def test_relationship_event_refreshes_friends_without_inventing_a_request(self):
        event = notifications.normalize_social({'NotificationType': 'Added', 'Xuids': ['123']})
        self.assertEqual(event, {'type': 'friendsChanged'})
        self.assertIsNone(notifications.normalize_social({'NotificationType': 'Added', 'Xuids': ['bad']}))
        self.assertIsNone(notifications.normalize_social({'NotificationType': 'Unknown', 'Xuids': ['123']}))

    def stream(self, frames, endpoint=None):
        stopped = threading.Event()
        socket = Mock()
        remaining = list(frames)
        def recv():
            value = remaining.pop(0)
            if not remaining:
                stopped.set()
            return json.dumps(value)
        socket.recv.side_effect = recv
        websocket = Mock()
        websocket.create_connection.return_value = socket
        credential = Mock(uhs='PRIVATE-HASH', token='PRIVATE-TOKEN', xuid='123')
        credential.usable.return_value = True
        output = []
        with patch.object(notifications, 'credentials', return_value=credential), \
             patch.object(notifications.accounts, 'resolve', return_value='account'), \
             patch.object(notifications, 'endpoint_request', side_effect=endpoint or [
                 {'endpointId': '00000000-0000-1234-5678-1234567890ab'}, {}]) as request:
            notifications.connection('profile', 'account', 'release', output.append, stopped, os.getppid(), websocket)
        return output, socket, websocket, request

    def test_subscription_handshake_events_and_registration_cleanup(self):
        output, socket, websocket, request = self.stream([
            [1, 1, 0, 10, {}], [1, 2, 0, 20, {}], [3, 999, self.invite()],
            [3, 10, self.invite()], [3, 20, {'NotificationType': 'IncomingFriendRequestCountChanged', 'Count': 2}]])
        self.assertEqual([e['notification']['kind'] for e in output if e['type'] == 'notification'], ['gameInvite', 'friendRequest'])
        self.assertEqual(output[1]['state'], 'connected')
        self.assertEqual(request.call_args_list[0].args[1], 'POST')
        self.assertEqual(request.call_args_list[1].args[1], 'DELETE')
        self.assertEqual(websocket.create_connection.call_args.kwargs['redirect_limit'], 0)
        self.assertNotIn('PRIVATE', json.dumps(output))
        socket.close.assert_called_once()

    def test_invite_registration_failure_keeps_friend_requests_live(self):
        output, _, _, _ = self.stream([[1, 1, 0, 10, {}], [1, 2, 0, 20, {}],
            [3, 20, {'NotificationType': 'IncomingFriendRequestCountChanged', 'Count': 1}]],
            endpoint=[OSError('PRIVATE-TOKEN')])
        self.assertEqual(output[1]['state'], 'partial')
        self.assertEqual(output[-1]['notification']['kind'], 'friendRequest')
        self.assertNotIn('PRIVATE', json.dumps(output))

    def test_social_subscription_rejection_keeps_invites_live(self):
        output, _, _, _ = self.stream([[1, 1, 0, 10, {}], [1, 2, 3, 0, {}], [3, 10, self.invite()]])
        self.assertEqual(output[1]['state'], 'partial')
        self.assertEqual(output[-1]['notification']['kind'], 'gameInvite')

    def test_missing_credentials_does_not_connect_or_prompt_for_keychain(self):
        websocket, stopped = Mock(), Mock()
        output = []
        with patch.object(notifications, 'credentials', return_value=None):
            notifications.connection('profile', 'account', 'release', output.append, stopped, os.getppid(), websocket)
        self.assertEqual(output[0]['state'], 'signIn')
        websocket.create_connection.assert_not_called()


if __name__ == '__main__':
    unittest.main()
