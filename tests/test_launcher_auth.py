"""Unified broker transactions and real private-pipe transport, without accounts."""
import copy
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_auth as auth
import launcher_accounts as accounts
import launcher_xbox as xbox

STORE = {key: '{}' for key in auth.STORE_KEYS}
VALUE = {'version': 1, 'store': STORE, 'xboxRefresh': 'synthetic-refresh', 'xuid': '123'}


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def engine(self, body):
        engine = self.root / 'engine'
        script = self.root / 'engine.py'
        script.write_text(body)
        # A shebang cannot hold an interpreter path containing spaces.
        engine.write_text('#!/bin/sh\nexec ' + shlex.quote(sys.executable) + ' '
                          + shlex.quote(str(script)) + ' "$@"\n')
        engine.chmod(stat.S_IRWXU)
        return engine

    def test_large_snapshot_round_trip_stays_out_of_arguments_and_stdout(self):
        log = self.root / 'argv.json'
        engine = self.engine('import json,os,sys\n'
            'json.dump(sys.argv,open(' + repr(str(log)) + ',"w"))\n'
            'data=json.load(os.fdopen(int(os.environ["BLOCKINTOSH_STORE_INPUT_FD"])))\n'
            'json.dump(data,os.fdopen(int(os.environ["BLOCKINTOSH_STORE_OUTPUT_FD"]),"w"))\n'
            'print("safe-result")\n')
        store = {'user-DA': json.dumps({'secret': 'synthetic-' * 12000})}
        updated, raw = auth.run_engine(['synthetic'], store, capture=True, timeout=5, engine=engine)
        self.assertEqual(updated, store)
        self.assertEqual(raw, b'safe-result\n')
        self.assertNotIn('synthetic-', log.read_text())

    def test_missing_transport_is_an_error_without_any_vault_fallback(self):
        engine = self.engine('raise SystemExit(2)\n')
        with patch.object(auth, 'vault') as vault:
            with self.assertRaises(RuntimeError): auth.run_engine(['login'], {}, capture=True, timeout=5, engine=engine)
        vault.assert_not_called()

    def test_timeout_stops_the_child(self):
        engine = self.engine('import time\ntime.sleep(30)\n')
        real_popen = subprocess.Popen; processes = []
        def spawn(*args, **kwargs):
            process = real_popen(*args, **kwargs); processes.append(process); return process
        with patch.object(auth.subprocess, 'Popen', side_effect=spawn):
            with self.assertRaisesRegex(RuntimeError, 'timed out'):
                auth.run_engine(['login'], {}, capture=True, timeout=0.2, engine=engine)
        self.assertIsNotNone(processes[0].poll())
        with self.assertRaises(ProcessLookupError): os.kill(processes[0].pid, 0)

    def test_unknown_snapshot_entries_are_refused_before_start(self):
        with patch.object(auth.subprocess, 'Popen') as popen:
            with self.assertRaises(RuntimeError): auth.run_engine(['login'], {'unknown': '{}'})
        popen.assert_not_called()

    def test_link_callback_requires_matching_state(self):
        def engine(args, _store, **kwargs):
            os.write(kwargs['link_fd'], json.dumps({'status': 'code', 'code': 'synthetic-code', 'state': 'wrong'}).encode())
            return STORE, b''
        with patch.object(auth, 'run_engine', side_effect=engine):
            with self.assertRaisesRegex(RuntimeError, 'combined'): auth.sign_in_store()

    def test_link_callback_returns_code_and_verifier_privately(self):
        def engine(args, _store, **kwargs):
            state = args[args.index('--xbox-state') + 1]
            os.write(kwargs['link_fd'], json.dumps({'status': 'code', 'code': 'synthetic-code', 'state': state}).encode())
            return STORE, b''
        with patch.object(auth, 'run_engine', side_effect=engine):
            store, code, verifier, interactive = auth.sign_in_store()
        self.assertEqual(store, STORE); self.assertEqual(code, 'synthetic-code')
        self.assertGreaterEqual(len(verifier), 43); self.assertFalse(interactive)

    def test_identity_requires_numeric_xuid(self):
        for raw in (b'{}', b'{"xuid":null}', b'{"xuid":"abc"}', b'not json'):
            with self.subTest(raw=raw), patch.object(auth, 'run_engine', return_value=(STORE, raw)):
                with self.assertRaises(RuntimeError): auth.store_identity(STORE)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for module in (auth, xbox, accounts):
            p = patch.object(module, 'DATA', self.root); p.start(); self.addCleanup(p.stop)
        p = patch.object(accounts, 'state', return_value={'version': 1, 'accounts': [], 'profiles': {}, 'removed': []})
        p.start(); self.addCleanup(p.stop)

    def flow(self, *, xuid='123', prepared=True, prepare_error=None, publish_error=None, store_error=None, replace=None):
        events = []
        def prepare(identifier, refresh, access, emit):
            folder = xbox.account_folder(identifier); folder.mkdir(parents=True)
            (folder / 'synthetic-cache').write_text('synthetic')
            if prepare_error: raise prepare_error
        with patch.object(auth, 'capabilities'), \
             patch.object(auth, 'sign_in_store', side_effect=store_error, return_value=(STORE, 'synthetic-code', 'verifier', False)), \
             patch.object(auth, 'store_identity', return_value=(STORE, '123')), \
             patch.object(xbox, 'post_form', return_value={'refresh_token': 'synthetic-refresh', 'access_token': 'synthetic-access'}) as post, \
             patch.object(xbox, 'prepare_tokens', side_effect=prepare), \
             patch.object(accounts, 'metadata', return_value={'xuid': xuid, 'prepared': prepared}), \
             patch.object(auth, 'vault') as vault, \
             patch.object(auth, 'publish_account', side_effect=publish_error, return_value=None) as publish, \
             patch.object(xbox, 'sign_in') as old_sign_in:
            error = None; identifier = None
            try: identifier = auth.add_account(events.append, replace=replace)
            except BaseException as caught: error = caught
        return identifier, error, events, vault, publish, old_sign_in, post

    def test_only_verified_prepared_account_is_saved(self):
        identifier, error, events, vault, publish, old, _ = self.flow()
        self.assertIsNone(error)
        vault.assert_called_once_with('write', identifier, VALUE)
        publish.assert_called_once_with(identifier, '123')
        old.assert_not_called()
        self.assertEqual(events[-1]['type'], 'ready')
        self.assertNotIn('synthetic-code', json.dumps(events))
        self.assertNotIn('synthetic-refresh', json.dumps(events))

    def test_unknown_mismatched_or_unprepared_xbox_identity_is_not_saved(self):
        for kwargs in ({'xuid': None}, {'xuid': '456'}, {'prepared': False}):
            with self.subTest(kwargs=kwargs):
                _, error, events, vault, publish, _, _ = self.flow(**kwargs)
                self.assertIsInstance(error, RuntimeError)
                vault.assert_not_called(); publish.assert_not_called()
                self.assertFalse(any(e['type'] == 'ready' for e in events))
                self.assertEqual(list((self.root / 'accounts').iterdir()), [])

    def test_preparation_failure_or_cancellation_leaves_no_credentials_or_cache(self):
        for error in (RuntimeError('synthetic failure'), KeyboardInterrupt()):
            with self.subTest(error=type(error)):
                _, caught, _, vault, publish, _, _ = self.flow(prepare_error=error)
                self.assertIs(caught, error)
                vault.assert_not_called(); publish.assert_not_called()
                self.assertEqual(list((self.root / 'accounts').iterdir()), [])

    def test_failed_registry_commit_removes_the_staged_vault(self):
        _, error, _, vault, _, _, _ = self.flow(publish_error=RuntimeError('synthetic commit failure'))
        self.assertIsInstance(error, RuntimeError)
        self.assertEqual([c.args[0] for c in vault.call_args_list], ['write', 'delete'])
        self.assertEqual(list((self.root / 'accounts').iterdir()), [])

    def test_failed_shared_session_does_not_fall_back_to_device_code(self):
        _, error, _, vault, publish, old, _ = self.flow(store_error=RuntimeError('synthetic link failure'))
        self.assertIsInstance(error, RuntimeError)
        vault.assert_not_called(); publish.assert_not_called(); old.assert_not_called()

    def test_named_reauthorization_cannot_switch_identity(self):
        _, error, _, vault, publish, _, post = self.flow(xuid='456', replace='default')
        self.assertIsInstance(error, RuntimeError)
        vault.assert_not_called(); publish.assert_not_called(); post.assert_not_called()

    def test_existing_identity_adopts_new_store_scope_and_profile_bindings(self):
        old = '11111111-1111-4111-8111-111111111111'
        new = '22222222-2222-4222-8222-222222222222'
        value = {'version': 1, 'accounts': [{'id': old, 'storeScope': old}], 'selected': old,
                 'profiles': {'default': old}, 'storeGlobal': old,
                 'storeProfiles': {'default': old}, 'removed': []}
        with patch.object(accounts, 'state', return_value=copy.deepcopy(value)), \
             patch.object(accounts, 'accounts', return_value=[{'id': old, 'storeScope': old, 'xuid': '123'}]), \
             patch.object(accounts, 'save') as save:
            auth.publish_account(new, '123')
        saved = save.call_args.args[0]
        self.assertEqual(saved['selected'], new)
        self.assertEqual(saved['accounts'], [{'id': new, 'storeScope': new, 'authProvider': 'blockintosh-v1'}])
        self.assertEqual(saved['profiles']['default'], new)
        self.assertEqual(saved['storeProfiles']['default'], new)
        self.assertEqual(saved['storeGlobal'], new)
        self.assertIn(old, saved['removed'])

    def test_crash_recovery_removes_unpublished_vault_and_cache(self):
        identifier = '22222222-2222-4222-8222-222222222222'
        auth.atomic_json(auth.transaction_folder() / (identifier + '.json'), {'version': 1, 'id': identifier})
        folder = xbox.account_folder(identifier); folder.mkdir(parents=True)
        (folder / 'synthetic-cache').write_text('synthetic')
        with patch.object(auth, 'vault') as vault:
            auth.recover_pending()
        vault.assert_called_once_with('delete', identifier)
        self.assertFalse(folder.exists())
        self.assertEqual(list(auth.transaction_folder().iterdir()), [])

    def test_crash_recovery_preserves_published_credentials(self):
        identifier = '22222222-2222-4222-8222-222222222222'
        marker = auth.transaction_folder() / (identifier + '.json')
        auth.atomic_json(marker, {'version': 1, 'id': identifier})
        with patch.object(auth, 'published', return_value=True), patch.object(auth, 'vault') as vault:
            auth.recover_pending()
        vault.assert_not_called(); self.assertFalse(marker.exists())

    def test_recovery_failure_keeps_the_journal_for_retry(self):
        identifier = '22222222-2222-4222-8222-222222222222'
        marker = auth.transaction_folder() / (identifier + '.json')
        auth.atomic_json(marker, {'version': 1, 'id': identifier})
        with patch.object(auth, 'vault', side_effect=RuntimeError('synthetic vault failure')):
            with self.assertRaises(RuntimeError): auth.recover_pending()
        self.assertTrue(marker.exists())


class ModeTests(unittest.TestCase):
    def test_unified_add_and_reauthorization_never_start_device_codes(self):
        with patch.dict(os.environ, {'BOM_UNIFIED_AUTH': '1'}), \
             patch.object(auth, 'add_account') as add, patch.object(xbox, 'post_form') as post:
            xbox.add_account(lambda _: None)
            xbox.sign_in('default', lambda _: None)
        self.assertEqual(add.call_count, 2)
        self.assertEqual(add.call_args.kwargs['replace'], 'default')
        post.assert_not_called()

    def test_source_experiment_uses_separate_data_and_core(self):
        command = [sys.executable, '-B', '-c',
            'import sys,json;sys.path.insert(0,"scripts");import launcher_auth as a,launcher_service as s;'
            'print(json.dumps([a.enabled(),str(a.DATA),str(s.XODUS)]))']
        env = dict(os.environ, BOM_UNIFIED_AUTH='1', PYTHONDONTWRITEBYTECODE='1')
        env.pop('BOM_DATA_DIR', None)
        result = subprocess.run(command, env=env, cwd=auth.ROOT, capture_output=True, text=True, check=True)
        enabled, data, core = json.loads(result.stdout)
        self.assertTrue(enabled); self.assertTrue(data.endswith('/Blockintosh-UnifiedAuth-Test'))
        self.assertEqual(core, str(auth.core_path()))

    def test_compiled_engine_requires_private_credentials(self):
        if not auth.engine_path().is_file(): self.skipTest('Build the experimental engine first')
        self.assertEqual(auth.capabilities()['credentialTransport'], 'private-snapshot-v1')
        env = {k: v for k, v in os.environ.items() if not k.startswith('BLOCKINTOSH_STORE_')}
        result = subprocess.run([str(auth.engine_path()), 'login'], env=env, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'private credential transport', result.stderr)


class NativeValidationTests(unittest.TestCase):
    def test_native_vault_validates_without_keychain_access(self):
        helper = auth.helper_path()
        if not helper.is_file(): self.skipTest('Build the experimental native vault first')
        for value, valid in ((VALUE, True), ({**VALUE, 'xuid': ''}, False),
                             ({**VALUE, 'store': {}}, False), ({**VALUE, 'xboxRefresh': ''}, False)):
            with self.subTest(valid=valid, value_keys=list(value)):
                request = {'action': 'validate', 'account': 'default@0123456789abcdef', 'value': value}
                result = subprocess.run([str(helper)], input=json.dumps(request), capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, valid)
                if valid: self.assertTrue(json.loads(result.stdout)['valid'])
                self.assertNotIn('synthetic-refresh', result.stdout + result.stderr)


if __name__ == '__main__': unittest.main()
