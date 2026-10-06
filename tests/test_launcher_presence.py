import io
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import Mock, patch
import urllib.error
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_presence as presence


class EndAfterWait:
    done=False
    def is_set(self):return self.done
    def wait(self,timeout):self.done=True;return True
    def set(self):self.done=True


class PresenceTests(unittest.TestCase):
    def credentials(self):return presence.Credentials('PRIVATE-TOKEN','private-hash','1234',time.time()+3600)

    def test_only_own_account_and_token_title_are_published(self):
        response=Mock();response.__enter__=Mock(return_value=response);response.__exit__=Mock();response.status=200
        opener=Mock();opener.open.return_value=response
        self.assertEqual(presence.write_state(self.credentials(),'active',opener=opener),200)
        request=opener.open.call_args.args[0]
        self.assertEqual(json.loads(request.data),{'state':'active'})
        self.assertIn('/users/xuid(1234)/devices/current/titles/current',request.full_url)
        self.assertEqual(request.method,'POST')

    def test_session_goes_active_then_inactive_on_stop(self):
        writer=Mock(return_value=200);events=[]
        session=presence.Session(self.credentials(),events.append,writer);session.stopped=EndAfterWait()
        session.run()
        self.assertEqual([call.args[1] for call in writer.call_args_list],['active','inactive'])
        self.assertEqual(events,['Xbox presence: online as Minecraft.','Xbox presence cleared.'])
        self.assertNotIn('PRIVATE-TOKEN',json.dumps(events))

    def test_final_privacy_error_does_not_retry_or_fail_game(self):
        writer=Mock(return_value=403);events=[]
        session=presence.Session(self.credentials(),events.append,writer);session.run()
        self.assertEqual(writer.call_count,1);self.assertIn('gameplay continues',events[0])

    def test_rate_limit_is_backed_off_and_no_inactive_without_success(self):
        writer=Mock(return_value=429)
        session=presence.Session(self.credentials(),writer=writer);session.stopped=EndAfterWait();session.run()
        self.assertEqual(writer.call_count,1)

    def test_disabled_and_offline_never_publish(self):
        with patch.object(presence,'enabled',return_value=False),patch.object(presence,'credentials') as credential:
            session=presence.session('profile');session.start();session.stop()
            credential.assert_not_called();self.assertIsNone(session.thread)
        with patch.object(presence.accounts,'resolve',return_value=None),patch.object(presence.xbox.preauth,'_load_online_preauth') as load:
            self.assertIsNone(presence.credentials('offline'));load.assert_not_called()

    def test_expired_cache_and_wrong_account_cannot_publish(self):
        with patch.object(presence.accounts,'resolve',return_value='selected-account'),patch.object(presence.xbox,'account_folder',return_value=Path('/selected-account')) as folder,patch.object(presence.xbox.preauth,'_load_online_preauth',return_value={'xbl_token':'PRIVATE','xbl_uhs':'hash','xbl_xuid':'123','xbl_token_expiry':'2000-01-01T00:00:00Z'}):
            self.assertIsNone(presence.credentials('profile'));folder.assert_called_once_with('selected-account')

    def test_http_failures_never_return_service_body(self):
        opener=Mock();opener.open.side_effect=urllib.error.HTTPError('url',401,'PRIVATE-TOKEN',{},io.BytesIO(b'PRIVATE-TOKEN'))
        self.assertEqual(presence.write_state(self.credentials(),'active',opener=opener),401)

    def test_unreadable_cache_cannot_block_gameplay(self):
        events=[]
        with patch.object(presence,'enabled',return_value=True),patch.object(presence,'credentials',side_effect=OSError('PRIVATE')):
            session=presence.session('profile',events.append)
        self.assertIsNone(session.credential)
        self.assertEqual(events,['Xbox presence could not be prepared; gameplay continues.'])

    def test_close_during_first_heartbeat_still_clears_presence(self):
        import threading
        entered=threading.Event();release=threading.Event();states=[]
        def writer(credential,state,**kwargs):
            states.append(state)
            if state=='active':
                entered.set();release.wait(2)
            return 200
        session=presence.Session(self.credentials(),writer=writer);session.start()
        self.assertTrue(entered.wait(2))
        session.stopped.set();release.set();session.stop()
        self.assertEqual(states,['active','inactive']);self.assertFalse(session.thread.is_alive())
