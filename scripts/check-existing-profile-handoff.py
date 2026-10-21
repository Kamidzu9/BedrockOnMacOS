#!/usr/bin/env python3
"""Check a packaged launcher's existing profiles using isolated, fake accounts.

Does not launch Wine, read real credentials, sign in, or access player data.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid


def verify(app):
    backend = Path(app).resolve() / 'Contents/Resources/backend'
    with tempfile.TemporaryDirectory(prefix='blockintosh-existing-', dir='/private/tmp') as temporary:
        root = Path(temporary)
        data = root / 'data'
        profile, account = str(uuid.uuid4()), str(uuid.uuid4())

        def put(path, value):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value))

        record = data / 'profiles' / profile / 'profile.json'
        put(record, {'id': profile, 'name': 'Existing profile fixture'})
        parent = record.parent / 'prefixes'
        legacy = parent / 'gamehub-x64'
        legacy.mkdir(parents=True)
        (legacy / 'existing-data.marker').write_text('existing world data')
        put(data / 'accounts' / account / 'account.json',
            {'linked': True, 'prepared': False, 'gamertag': 'Fixture'})
        selection = data / 'account-selection.json'
        put(selection, {'version': 1, 'accounts': [{'id': account, 'storeScope': account}],
                        'selected': account, 'profiles': {profile: account}, 'removed': []})
        before = {path: path.read_bytes() for path in (selection, record)}
        game = data / 'games/release/existing'
        game.mkdir(parents=True)
        (game / 'appxmanifest.xml').write_text(
            '<Package><Identity Name="Microsoft.MinecraftUWP" Version="1.21.0.0"/></Package>')
        (game / 'Minecraft.Windows.exe').write_bytes(b'fixture; never executed')
        (game / '.xodus-streaming.msixvc').write_bytes(b'fixture')
        helper = root / 'credentials'
        helper.write_text('#!/bin/sh\ncat >/dev/null\nprintf \'{"saved":true,"available":true}\\n\'\n')
        helper.chmod(0o700)
        python = backend / 'python/Python.framework/Versions/Current/bin/python3'
        env = dict(os.environ, BOM_DATA_DIR=str(data), BOM_CREDENTIAL_HELPER=str(helper),
                   PYTHONHOME=str(python.parent.parent), PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
                   SSL_CERT_FILE=str(backend / 'python/cert.pem'))
        for key in ('PYTHONPATH', 'VIRTUAL_ENV', 'BOM_ROOT'):
            env.pop(key, None)
        missing = str(uuid.uuid4())
        def command(selected, *arguments):
            return subprocess.run([str(python), '-u', '-B', str(backend / 'scripts/launcher_service.py'),
                                   '--profile', selected, *arguments], cwd=backend, env=env,
                                  capture_output=True, text=True, timeout=40)
        discovered = command(missing, 'profile-list')
        if discovered.returncode:
            raise RuntimeError(discovered.stderr)
        assert {p['id'] for p in json.loads(discovered.stdout)['profiles']} == {'default', profile}
        assert (legacy / 'existing-data.marker').is_file(), 'Discovery must not migrate prefixes.'
        rejected = command(missing, 'status')
        assert rejected.returncode and 'profile no longer exists' in rejected.stderr
        for runtime in ('mcsoda-x64', 'gamehub-x64'):
            result = subprocess.run([str(python), '-u', '-B', str(backend / 'scripts/launcher_service.py'),
                                     '--profile', profile, '--runtime', runtime, 'status'],
                                    cwd=backend, env=env, capture_output=True, text=True, timeout=40)
            if result.returncode:
                raise RuntimeError(result.stderr or 'Packaged status failed.')
            state = json.loads(result.stdout)
            assert len(state['profiles']) == 2 and len(state['installed']) == 1
            assert state['selectedProfile'] == profile and state['effectiveAccount'] == account
            assert state['xbox']['linked'] and state['store'] == {'saved': True, 'available': True}
            assert Path(state['prefix']) == parent / 'mcsoda-x64'
            assert (Path(state['prefix']) / 'existing-data.marker').read_text() == 'existing world data'
            assert all(path.read_bytes() == content for path, content in before.items())
        created = command(missing, 'profile-create', '--name', 'Recovery fixture')
        if created.returncode:
            raise RuntimeError(created.stderr)
        assert json.loads(created.stdout)['name'] == 'Recovery fixture'
        assert all(path.read_bytes() == content for path, content in before.items())
        return {'app': str(Path(app).resolve()), 'runtime_aliases': 'passed',
                'missing_selection_discovery_and_creation': 'passed; invalid selected status remains rejected',
                'existing_profiles_and_installed_builds': 'passed',
                'existing_account_and_store_scope': 'passed (synthetic credentials)',
                'legacy_prefix_data_preservation': 'passed', 'profile_and_account_records': 'unchanged'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = json.dumps(verify(args.app), indent=2) + '\n'
    if args.output:
        args.output.write_text(report)
    print(report, end='')
