"""A LeviLamina release index on disk for tests, so nothing reads the launcher's own copy or asks GitHub."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_levilamina as levilamina


def release(version, game_runtime, prerelease=False, sha='a' * 64, deps=None):
    """An index entry like build_index makes: game_runtime is its client bedrock-runtime-data version."""
    url = ('https://github.com/LiteLDev/LeviLamina/releases/download/v' + version + '/levilamina-v' + version +
           '-client-release-windows-x64.zip')
    return {'version': version, 'tag': 'v' + version, 'published': '2026-11-01', 'prerelease': prerelease,
            'url': 'https://github.com/LiteLDev/LeviLamina/releases/tag/v' + version, 'manifest': 'tooth.json',
            'gameVersion': levilamina.game_for_runtime_data(game_runtime), 'runtimeData': game_runtime,
            'serverVersion': None, 'dependencies': deps if deps is not None else
            {'github.com/LiteLDev/bedrock-runtime-data': game_runtime},
            'asset': {'name': url.rsplit('/', 1)[-1], 'url': url, 'available': True, 'sha256': sha}}


DEFAULT = [release('26.60.12', '26.60.5-client.20'), release('26.60.5', '26.60.5-client.12'),
           release('26.51.9', '26.51.1-client.12'), release('1.9.9', '1.21.132-client.11'),
           release('1.8.0-rc.2', '1.21.124-client.3', prerelease=True)]


@contextmanager
def offline_index(releases=None, fetched=None):
    """The shipped index replaced by these releases, fetched now (so nothing refreshes), and no launcher copy."""
    with tempfile.TemporaryDirectory() as folder:
        snapshot = Path(folder) / 'snapshot.json'
        snapshot.write_text(json.dumps({'schema': levilamina.SCHEMA, 'fetched': time.time() if fetched is None else fetched,
                                        'releases': DEFAULT if releases is None else releases}))
        with patch.object(levilamina, 'snapshot_path', return_value=snapshot), \
                patch.object(levilamina, 'cache_path', return_value=Path(folder) / 'cache.json'):
            yield Path(folder)
