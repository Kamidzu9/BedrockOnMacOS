"""Experimental Blockintosh account broker; never falls back to Xodus auth.

The forked Store engine sees only an in-memory Store snapshot on private pipes.
Only BlockintoshAuth touches the new Keychain service. Legacy credentials are
left in place until an account is deliberately reauthorized in this mode.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import uuid

from launcher_profiles import ROOT, DATA, atomic_json
from launcher_paths import PACKAGED_UNIFIED_AUTH

LIMIT = 1048576
STORE_KEYS = {'dev_license', 'device-tokens', 'user-tokens', 'user-DA'}
REDIRECT = 'https://login.live.com/oauth20_desktop.srf'


def enabled():
    return PACKAGED_UNIFIED_AUTH or os.environ.get('BOM_UNIFIED_AUTH') == '1'


def core_path():
    return ROOT / 'artifacts/unified-auth/blockintosh-core'


def engine_path():
    return ROOT / 'artifacts/unified-auth/blockintosh-engine'


def helper_path():
    return ROOT / 'artifacts/unified-auth/BlockintoshAuth'


def account_key(scope):
    from launcher_accounts import valid_id
    return valid_id(scope) + '@' + hashlib.sha256(str(DATA).encode()).hexdigest()[:16]


def vault(action, scope, value=None):
    request = {'action': action, 'account': account_key(scope)}
    if value is not None:
        request['value'] = value
    raw = json.dumps(request).encode()
    if len(raw) > LIMIT:
        raise RuntimeError('Account credentials exceed the storage limit.')
    try:
        result = subprocess.run([str(helper_path())], input=raw, capture_output=True, timeout=90)
        if result.returncode or len(result.stdout) > LIMIT:
            raise ValueError
        payload = json.loads(result.stdout)
        if not isinstance(payload, dict):
            raise ValueError
        return payload
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise RuntimeError('Blockintosh could not access its account vault. Check Keychain access and try again.') from None


def valid_store(value, complete=False):
    if not isinstance(value, dict) or not set(value).issubset(STORE_KEYS):
        return False
    if complete and set(value) != STORE_KEYS:
        return False
    for text in value.values():
        if not isinstance(text, str) or len(text.encode()) > 262144:
            return False
        try:
            if not isinstance(json.loads(text), dict): return False
        except (ValueError, TypeError):
            return False
    return len(json.dumps(value).encode()) <= LIMIT


def checked_vault(value):
    if (not isinstance(value, dict) or value.get('version') != 1
            or not valid_store(value.get('store'), complete=True)
            or not isinstance(value.get('xuid'), str) or not re.fullmatch(r'[0-9]{1,20}', value['xuid'])
            or not isinstance(value.get('xboxRefresh'), str) or not 0 < len(value['xboxRefresh']) < 32768
            or '\0' in value['xboxRefresh']):
        raise RuntimeError('This account needs unified Microsoft sign-in in Accounts.')
    return value


def capabilities(engine=None):
    try:
        result = subprocess.run([str(engine or engine_path()), 'capabilities'], capture_output=True, timeout=15)
        value = json.loads(result.stdout) if result.returncode == 0 and len(result.stdout) < 4096 else {}
        if (value.get('protocol') != 1 or value.get('credentialTransport') != 'private-snapshot-v1'
                or value.get('sharedSession') is not True): raise ValueError
        return value
    except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
        raise RuntimeError('The unified Microsoft engine is missing or incompatible. Build the experimental core first.') from None


def stop(process):
    if process.poll() is None:
        process.terminate()
        try: process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def run_engine(arguments, store, *, link_fd=None, capture=False, timeout=None, engine=None):
    """Run the internal fork with bounded private input and output snapshots."""
    if not valid_store(store):
        raise RuntimeError('Invalid Store credential snapshot.')
    input_r, input_w = os.pipe()
    output_r, output_w = os.pipe()
    raw = json.dumps(store).encode()
    env = dict(os.environ, BLOCKINTOSH_STORE_INPUT_FD=str(input_r), BLOCKINTOSH_STORE_OUTPUT_FD=str(output_w))
    # These variables belong to the old credential owner, not this fork.
    env.pop('BOM_XODUS_PROFILE', None)
    env.pop('XODUS_LOG', None)
    descriptors = (input_r, output_w) + (() if link_fd is None else (link_fd,))
    try:
        process = subprocess.Popen([str(engine or engine_path()), *arguments], env=env, pass_fds=descriptors,
                                   stdout=subprocess.PIPE if capture else None, stderr=subprocess.DEVNULL)
    except OSError:
        os.close(input_w); os.close(output_r)
        raise RuntimeError('The unified Microsoft engine could not start.') from None
    finally:
        os.close(input_r); os.close(output_w)
    output = {}; errors = []
    def feed():
        try:
            with os.fdopen(input_w, 'wb') as stream: stream.write(raw)
        except OSError: errors.append(True)
    def receive():
        try:
            with os.fdopen(output_r, 'rb') as stream: output['store'] = stream.read(LIMIT + 1)
        except OSError: errors.append(True)
    def read_stdout():
        try:
            with process.stdout: output['stdout'] = process.stdout.read(65537)
        except OSError: errors.append(True)
    threads = [threading.Thread(target=feed, daemon=True), threading.Thread(target=receive, daemon=True)]
    if capture: threads.append(threading.Thread(target=read_stdout, daemon=True))
    for thread in threads: thread.start()
    try:
        result = process.wait(timeout=timeout)
        for thread in threads: thread.join(timeout=5)
        if any(t.is_alive() for t in threads) or errors:
            raise RuntimeError('The private credential exchange did not finish.')
        snapshot = output.get('store', b'')
        stdout = output.get('stdout', b'')
        if len(snapshot) > LIMIT or len(stdout) > 65536:
            raise RuntimeError('The engine returned an oversized response.')
        # On a failed operation do not decode/publish arbitrary output or secrets.
        if result:
            raise RuntimeError('The Microsoft Store operation could not complete. Retry unified sign-in if needed.')
        try: updated = json.loads(snapshot)
        except (ValueError, TypeError): raise RuntimeError('The engine did not return a valid credential snapshot.') from None
        if not valid_store(updated): raise RuntimeError('The engine returned invalid Store credentials.')
        return updated, stdout
    except subprocess.TimeoutExpired:
        raise RuntimeError('Microsoft sign-in timed out. Start again when ready.') from None
    finally:
        stop(process)
        for thread in threads: thread.join(timeout=1)


def pkce_pair():
    def encoded(value): return base64.urlsafe_b64encode(value).rstrip(b'=').decode()
    verifier = encoded(os.urandom(48))
    return verifier, encoded(hashlib.sha256(verifier.encode()).digest()), encoded(os.urandom(32))


def sign_in_store():
    verifier, challenge, state = pkce_pair()
    read_fd, write_fd = os.pipe()
    result = {}; errors = []
    def receive():
        try:
            with os.fdopen(read_fd, 'rb') as stream: result['raw'] = stream.read(65537)
        except OSError: errors.append(True)
    reader = threading.Thread(target=receive, daemon=True)
    reader.start()
    try:
        store, _ = run_engine(['login', '--xbox-link-fd', str(write_fd), '--xbox-code-challenge', challenge,
                               '--xbox-state', state], {}, link_fd=write_fd, capture=True, timeout=900)
    finally:
        os.close(write_fd)
        reader.join(timeout=5)
    if errors or reader.is_alive(): raise RuntimeError('The Xbox sign-in handoff did not finish.')
    try:
        raw = result.get('raw', b'')
        if len(raw) > 65536: raise ValueError
        link = json.loads(raw)
        if (link.get('status') != 'code' or link.get('state') != state
                or not isinstance(link.get('code'), str) or not 0 < len(link['code']) <= 4096
                or '\0' in link['code']): raise ValueError
    except (ValueError, AttributeError, TypeError):
        raise RuntimeError('Microsoft could not finish the combined Store and Xbox sign-in. Try again in the Microsoft window.') from None
    if not valid_store(store, complete=True): raise RuntimeError('Microsoft Store sign-in did not complete.')
    return store, link['code'], verifier, link.get('interactive') is True


def store_identity(store):
    store, raw = run_engine(['xbox-identity'], store, capture=True, timeout=90)
    try:
        value = json.loads(raw)
        xuid = value.get('xuid')
        if not isinstance(xuid, str) or not re.fullmatch(r'[0-9]{1,20}', xuid): raise ValueError
    except (ValueError, AttributeError, TypeError):
        raise RuntimeError('The Store account identity could not be verified. No combined account was saved.') from None
    return store, xuid


def publish_account(identifier, xuid):
    """Publish the new verified scope and redirect existing bindings atomically."""
    import launcher_accounts as accounts
    value = accounts.state()
    existing = next((a for a in accounts.accounts() if a.get('xuid') == xuid), None)
    if existing:
        old = existing['id']; old_scope = existing['storeScope']
        value['accounts'] = [a for a in value['accounts'] if a['id'] != old]
        value['profiles'] = {p: identifier if a == old else a for p, a in value['profiles'].items()}
        value['storeProfiles'] = {p: identifier if s == old_scope else s for p, s in value.get('storeProfiles', {}).items()}
        if value.get('storeGlobal') == old_scope: value['storeGlobal'] = identifier
        value.setdefault('removed', []).append(old)
    value['accounts'].append({'id': identifier, 'storeScope': identifier, 'authProvider': 'blockintosh-v1'})
    value['selected'] = identifier
    value['storeGlobal'] = identifier
    accounts.save(value)
    return existing


def transaction_folder():
    folder = DATA / 'auth-transactions'
    if folder.is_symlink(): raise RuntimeError('Account transactions must be stored locally.')
    return folder


def published(identifier):
    import launcher_accounts as accounts
    value = accounts.state()
    return any(identifier in (a['id'], a['storeScope']) for a in value['accounts'])


def discard_cache(identifier):
    import launcher_xbox as xbox
    folder = xbox.account_folder(identifier)
    if folder.exists() and not folder.is_symlink(): shutil.rmtree(folder)


def recover_pending():
    """Called under the service operation lock, never by metadata polling."""
    folder = transaction_folder()
    for marker in sorted(folder.glob('*.json')):
        try:
            value = json.loads(marker.read_text()) if not marker.is_symlink() else None
            identifier = str(uuid.UUID(marker.stem))
            if identifier != marker.stem or value != {'version': 1, 'id': identifier}: raise ValueError
        except (OSError, ValueError, TypeError, AttributeError):
            raise RuntimeError('A pending account transaction needs review before signing in again.') from None
        if not published(identifier):
            vault('delete', identifier)
            discard_cache(identifier)
        marker.unlink()


def add_account(emit, *, replace=None):
    """Authorize both clients and publish only after a verified identity match."""
    import launcher_accounts as accounts
    import launcher_xbox as xbox
    capabilities()
    recover_pending()
    identifier = str(uuid.uuid4())
    marker = transaction_folder() / (identifier + '.json')
    atomic_json(marker, {'version': 1, 'id': identifier})
    committed = False
    vault_written = False
    try:
        emit({'type': 'progress', 'message': 'Opening Microsoft sign-in for Store and Xbox…'})
        store, code, verifier, interactive = sign_in_store()
        emit({'type': 'progress', 'message': 'Verifying the Microsoft Store account…'})
        store, store_xuid = store_identity(store)
        if replace is not None and accounts.metadata(replace).get('xuid') != store_xuid:
            raise RuntimeError('Use the Microsoft account already saved in this account entry.')
        response = xbox.post_form(xbox.TOKEN, {'client_id': xbox.CLIENT, 'scope': xbox.SCOPE,
                    'grant_type': 'authorization_code', 'code': code, 'redirect_uri': REDIRECT, 'code_verifier': verifier})
        refresh, access = xbox.token_response(response)
        # No reusable credential is persisted during preparation. Cache/metadata
        # live in an unpublished UUID and are removed on failure or cancellation.
        def preparing(event):
            if event.get('type') != 'ready': emit(event)
        xbox.prepare_tokens(identifier, refresh, access, preparing)
        metadata = accounts.metadata(identifier)
        if metadata.get('xuid') != store_xuid or not metadata.get('prepared'):
            raise RuntimeError('Store and Xbox identities could not be verified as the same account. No combined account was saved.')
        value = checked_vault({'version': 1, 'store': store, 'xboxRefresh': refresh, 'xuid': store_xuid})
        vault_written = True
        vault('write', identifier, value)
        existing = publish_account(identifier, store_xuid)
        committed = True
        # Legacy entries are intentionally retained for rollback; the new path
        # never reads them. Broker-owned replaced entries can be deleted safely.
        if existing and existing.get('authProvider') == 'blockintosh-v1':
            try: vault('delete', existing['storeScope'])
            except RuntimeError:
                emit({'type': 'progress', 'message': 'The new account is ready. Previous account vault cleanup needs a retry.'})
        if existing:
            # Account/profile references already point at the verified new scope.
            # Remove obsolete online caches without reading legacy Keychain items.
            xbox.preauth.DATA = xbox.account_folder(existing['id'])
            xbox.preauth._purge_account_preauth()
            atomic_json(xbox.account_folder(existing['id']) / 'account.json', {'linked': False, 'prepared': False})
        emit({'type': 'ready', 'message': 'Microsoft account saved for Store and Xbox.', 'interactive': interactive})
        return identifier
    finally:
        if vault_written and not committed:
            # A signal can arrive after atomic registry publication but before
            # publish_account returns. Never roll back a now-referenced vault.
            committed = published(identifier)
        if not committed:
            try:
                if vault_written: vault('delete', identifier)
            finally:
                discard_cache(identifier)
        marker.unlink(missing_ok=True)


def xbox_credential(action, identifier, value=None):
    import launcher_accounts as accounts
    scope = accounts.find_account(identifier)['storeScope']
    if action == 'delete':
        vault('delete', scope)
        return None
    account = checked_vault(vault('read', scope).get('value'))
    if action == 'read': return account['xboxRefresh']
    if action == 'write':
        account['xboxRefresh'] = value
        vault('write', scope, checked_vault(account))
        return None
    raise RuntimeError('Invalid account credential operation.')


def core_main():
    arguments = sys.argv[1:]
    try:
        if not arguments: raise RuntimeError('Choose a Store operation.')
        capabilities()
        if arguments[0] == 'capabilities':
            print(json.dumps(capabilities()))
            return 0
        if arguments[0] == 'verify-install':
            return subprocess.run([str(engine_path()), *arguments]).returncode
        if arguments[0] not in ('streaming', 'download', 'run', 'extract', 'license'):
            raise RuntimeError('Use unified Microsoft sign-in in Accounts before running Store operations.')
        scope = os.environ.get('BOM_AUTH_SCOPE')
        account = checked_vault(vault('read', scope).get('value'))
        updated, _ = run_engine(arguments, account['store'])
        account['store'] = updated
        vault('write', scope, checked_vault(account))
        return 0
    except (RuntimeError, KeyboardInterrupt) as error:
        print(str(error) if isinstance(error, RuntimeError) else 'Microsoft operation cancelled.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(core_main())
