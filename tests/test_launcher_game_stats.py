"""Achievements and playtime for Dungeons, Dungeons II and Legends: Xbox's answers and Steam's localconfig.vdf."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_game_stats as stats

HISTORY = {'titles': [
    {'titleId': '1739947436', 'name': 'Minecraft', 'achievement': {'currentAchievements': 3}},
    {'titleId': '2042136007', 'name': 'Minecraft Dungeons II', 'achievement': {'currentAchievements': 1, 'totalAchievements': 40}},
    {'titleId': '1795469580', 'name': 'Minecraft Dungeons', 'displayImage': 'https://store-images.s-microsoft.com/x.png',
     'titleHistory': {'lastTimePlayed': '2026-11-20T10:00:00Z'},
     'achievement': {'currentAchievements': 12, 'totalAchievements': 70, 'currentGamerscore': 180, 'totalGamerscore': 1000,
                     'progressPercentage': 17.0}},
    {'titleId': '1814329437', 'name': 'Minecraft Legends', 'displayImage': 'https://images-eds-ssl.xboxlive.com/image?url=a',
     'achievement': {'currentAchievements': 0, 'totalAchievements': 50}}]}
UNLOCKED = {'achievements': [
    {'name': 'Hero', 'description': 'Defeat the Arch-Illager', 'progression': {'timeUnlocked': '2026-11-01T10:00:00Z'},
     'mediaAssets': [{'type': 'Icon', 'url': 'https://images-eds-ssl.xboxlive.com/image?url=hero'}],
     'rewards': [{'type': 'Gamerscore', 'value': '50'}]},
    {'name': 'First steps', 'description': 'Start\x00 an adventure', 'progression': {'timeUnlocked': '2026-11-19T10:00:00Z'},
     'mediaAssets': [{'type': 'Icon', 'url': 'http://evil.example/icon.png'}], 'rewards': []}]}
USERSTATS = {'statlistscollection': [{'arrangebyfield': 'xuid', 'stats': [{'name': 'MinutesPlayed', 'value': '754'}]}]}


class FakeXbox:
    def __init__(self, answers):
        self.answers, self.requests = answers, []

    def open(self, request, timeout=None):
        self.requests.append(request)
        for prefix, answer in self.answers.items():
            if request.full_url.startswith(prefix):
                if isinstance(answer, Exception):
                    raise answer
                return io.BytesIO(json.dumps(answer).encode())
        raise urllib.error.HTTPError(request.full_url, 404, 'not found', {}, None)


class XboxTests(unittest.TestCase):
    def test_titles_by_id_then_by_name(self):
        titles = HISTORY['titles']
        self.assertEqual(stats.match_title(titles, 'dungeons')['titleId'], '1795469580')
        self.assertEqual(stats.match_title(titles, 'dungeons2')['titleId'], '2042136007')
        self.assertEqual(stats.match_title(titles, 'legends')['titleId'], '1814329437')
        self.assertEqual(stats.match_title(titles, 'legends', title_id=2042136007)['name'], 'Minecraft Dungeons II')
        self.assertIsNone(stats.match_title([{'titleId': '1', 'name': 'Minecraft Dungeons II'}], 'dungeons'))
        self.assertEqual(stats.match_title([{'titleId': '1', 'name': 'Minecraft Dungeons: Ultimate Edition'}], 'dungeons')['titleId'], '1')

    def test_the_cards_data_from_xbox(self):
        xbox = FakeXbox({'https://titlehub.xboxlive.com/': HISTORY, 'https://achievements.xboxlive.com/': UNLOCKED,
                         'https://userstats.xboxlive.com/batch': USERSTATS})
        result = stats.xbox_stats('default', 'dungeons', None, xbox, ('token', 'uhs', '2533274800000000'))
        self.assertEqual((result['state'], result['titleId'], result['minutes']), ('ready', 1795469580, 754))
        self.assertEqual(result['achievements'], {'current': 12, 'total': 70, 'gamerscore': 180, 'totalGamerscore': 1000, 'percent': 17.0})
        self.assertIsNone(result['image'])  # not an Xbox host
        self.assertEqual([a['name'] for a in result['recent']], ['First steps', 'Hero'])
        self.assertEqual(result['recent'][0]['description'], 'Start  an adventure')
        self.assertIsNone(result['recent'][0]['icon'])
        self.assertEqual((result['recent'][1]['icon'], result['recent'][1]['gamerscore']), ('https://images-eds-ssl.xboxlive.com/image?url=hero', 50))
        body = json.loads(xbox.requests[2].data)
        self.assertEqual(body['stats'], [{'name': 'MinutesPlayed', 'titleid': '1795469580'}])
        self.assertTrue(all(r.get_header('Authorization') == 'XBL3.0 x=uhs;token' for r in xbox.requests))
        self.assertNotIn('token', json.dumps(result))

    def test_partial_and_missing_answers(self):
        xbox = FakeXbox({'https://titlehub.xboxlive.com/': HISTORY, 'https://achievements.xboxlive.com/': OSError('down'),
                         'https://userstats.xboxlive.com/batch': urllib.error.HTTPError('u', 500, 'x', {}, None)})
        result = stats.xbox_stats('default', 'legends', None, xbox, ('t', 'u', '1'))
        self.assertEqual((result['state'], result['recent'], result['minutes'], result['achievements']['current']), ('ready', [], None, 0))
        self.assertEqual(stats.xbox_stats('default', 'dungeons', None, FakeXbox({'https://titlehub.xboxlive.com/': {'titles': []}}),
                                          ('t', 'u', '1'))['state'], 'none')
        self.assertEqual(stats.xbox_stats('default', 'dungeons', None, FakeXbox({'https://titlehub.xboxlive.com/':
                                          urllib.error.HTTPError('u', 403, 'x', {}, None)}), ('t', 'u', '1'))['state'], 'unavailable')
        self.assertEqual(stats.xbox_stats('default', 'dungeons', None, FakeXbox({}), False)['state'], 'offline')


class SteamTests(unittest.TestCase):
    def test_playtime_from_the_most_recent_local_account(self):
        with tempfile.TemporaryDirectory() as folder:
            steam = Path(folder) / 'Steam'
            for account, minutes, last in (('111', '30', '1700000000'), ('222', '1234', '1790000000')):
                config = steam / 'userdata' / account / 'config'
                config.mkdir(parents=True)
                (config / 'localconfig.vdf').write_text(
                    '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
                    '\t\t\t\t"apps"\n\t\t\t\t{\n\t\t\t\t\t"1672970"\n\t\t\t\t\t{\n\t\t\t\t\t\t"LastPlayed"\t\t"%s"\n'
                    '\t\t\t\t\t\t"Playtime"\t\t"%s"\n\t\t\t\t\t\t"cloud"\n\t\t\t\t\t\t{\n\t\t\t\t\t\t\t"last_sync_state"\t\t"synchronized"\n'
                    '\t\t\t\t\t\t}\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n' % (last, minutes))
            found = stats.steam_playtime(steam / 'steam.exe', '1672970')
            self.assertEqual(found['minutes'], 1234)
            self.assertTrue(found['lastPlayed'].startswith('2026-'))
            self.assertIsNone(stats.steam_playtime(steam, '1928870'))
            self.assertIsNone(stats.steam_playtime(None, '1672970'))
            self.assertIsNone(stats.steam_playtime(steam, '../x'))

    def test_vdf_keeps_escaped_quotes_and_nesting(self):
        parsed = stats.parse_vdf('"a" { "b" "say \\"hi\\"" "c" { "d" "1" } }')
        self.assertEqual(parsed, {'a': {'b': 'say \\"hi\\"', 'c': {'d': '1'}}})


if __name__ == '__main__':
    unittest.main()
