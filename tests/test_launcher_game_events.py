"""Local Xbox game-event recording: opt-in, private, exact, never uploaded."""
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_game_events as events

ACCOUNT = '11111111-1111-4111-8111-111111111111'


def record(name='BlockBroken', **extra):
    value = {'version': 1, 'time': '2026-11-27T12:00:00.000Z', 'xuid': '2533274800000000',
             'scid': '4fc10100-5f7a-4470-899b-280835760c07', 'playSessionId': 'session',
             'name': name, 'dimensions': '{"BlockType":1,\n"Secret":"world detail"}', 'measurements': '{}'}
    value.update(extra)
    return json.dumps(value) + '\n'


class GameEventTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        p = patch.object(events, 'DATA', self.root); p.start(); self.addCleanup(p.stop)

    def test_off_by_default_and_offline_sessions_record_nothing(self):
        env = {events.ENVIRONMENT: 'stale'}
        self.assertFalse(events.prepare(env, ACCOUNT, environ={}).active)
        self.assertNotIn(events.ENVIRONMENT, env)
        self.assertFalse(events.prepare(env, None, environ={'BOM_GAME_EVENTS': 'record'}).active)
        self.assertFalse(events.prepare(env, ACCOUNT, environ={'BOM_GAME_EVENTS': 'upload'}).active)
        self.assertFalse((self.root / 'accounts').exists())

    def test_recording_uses_a_private_per_session_file(self):
        env = {}
        session = events.prepare(env, ACCOUNT, environ={'BOM_GAME_EVENTS': 'record'})
        self.assertTrue(session.active)
        self.assertEqual(stat.S_IMODE(session.path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(session.path.parent.stat().st_mode), 0o700)
        self.assertTrue(env[events.ENVIRONMENT].startswith('Z:\\'))
        self.assertTrue(env[events.ENVIRONMENT].endswith(session.path.name))

    def test_only_recent_sessions_are_kept(self):
        for _ in range(events.KEEP_SESSIONS + 3):
            events.prepare({}, ACCOUNT, environ={'BOM_GAME_EVENTS': 'record'})
        self.assertEqual(len(list(events.folder(ACCOUNT).glob('session-*.jsonl'))), events.KEEP_SESSIONS)

    def test_records_are_read_exactly_and_partial_lines_skipped(self):
        session = events.prepare({}, ACCOUNT, environ={'BOM_GAME_EVENTS': 'record'})
        session.path.write_text(record() + 'not json\n' + record('ItemCrafted') + record('Partial')[:-12])
        records = session.records()
        self.assertEqual([r['name'] for r in records], ['BlockBroken', 'ItemCrafted'])
        # The title's property bag is the exact string it passed, line break included.
        self.assertEqual(records[0]['dimensions'], '{"BlockType":1,\n"Secret":"world detail"}')

    def test_malformed_records_are_ignored(self):
        session = events.prepare({}, ACCOUNT, environ={'BOM_GAME_EVENTS': 'record'})
        session.path.write_text(record(xuid='not-a-number') + record(version=2) + record(name=''))
        self.assertEqual(session.records(), [])

    def test_summary_names_events_but_never_their_contents(self):
        session = events.prepare({}, ACCOUNT, environ={'BOM_GAME_EVENTS': 'record'})
        session.path.write_text(record() + record() + record('AwardAchievement'))
        lines = []
        events.finish(session, emit=lines.append)
        self.assertIn('3 recorded', lines[0])
        self.assertIn('AwardAchievement x1, BlockBroken x2', lines[0])
        self.assertNotIn('world detail', lines[0])
        self.assertNotIn('2533274800000000', lines[0])

    def test_finish_never_raises(self):
        class Broken(events.Session):
            def summary(self): raise OSError('synthetic')
        events.finish(Broken(Path('/nonexistent')), emit=lambda line: None)

    def test_symlinked_account_storage_is_refused(self):
        target = self.root / 'elsewhere'; target.mkdir()
        (self.root / 'accounts').mkdir()
        os.symlink(target, self.root / 'accounts' / ACCOUNT)
        with self.assertRaises(RuntimeError):
            events.prepare({}, ACCOUNT, environ={'BOM_GAME_EVENTS': 'record'})


if __name__ == '__main__':
    unittest.main()
