"""The LeviMC mod library: version ranges, the catalogue, choosing a mod version and installing it as lip does."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_enhancements as enhancements
import launcher_levimc_mods as library

LL = 'github.com/LiteLDev/LeviLamina'


def zip_data(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return out.getvalue()


def version(number, ll_range, variant='', deps=None, prerelease=False, side='client'):
    return {'version': number, 'prerelease': prerelease,
            'variants': {variant: [{'side': side, 'platform': 'win-x64', 'deps': {LL: ll_range, **(deps or {})}}]}}


class RangeTests(unittest.TestCase):
    def test_ranges_as_lip_reads_them(self):
        cases = [('26.60.12', '>26.60.8 <26.61.0', True), ('26.60.8', '>26.60.8 <26.61.0', False),
                 ('26.60.5', '26.60.*', True), ('26.61.0', '26.60.*', False), ('26.60.12', '26.60.x', True),
                 ('26.60.12', '26.60.* || >26.60.6 <26.61.0', True), ('26.51.9', '>=26.60.8 <26.61.0 || 26.51.*', True),
                 ('26.60.12', '>=26.20.*', True), ('26.10.0', '>=26.20.*', False),
                 ('26.60.10', '26.60.10', True), ('26.60.12', '26.60.10', False), ('26.60.10', '=26.60.10', True),
                 ('26.60.12', '^26.60.0', True), ('27.0.0', '^26.60.0', False), ('0.3.5', '^0.3.1', True), ('0.4.0', '^0.3.1', False),
                 ('26.60.12', '~26.60.0', True), ('26.61.0', '~26.60.0', False),
                 ('1.3.0', '1.2.3 - 1.4', True), ('1.5.0', '1.2.3 - 1.4', False), ('26.60.12', '*', True), ('1.0.0', '', True),
                 ('26.61.0-rc.1', '<26.61.0', False), ('26.61.0-rc.2', '>=26.61.0-rc.1 <26.61.0', True),
                 ('26.60.12', 'not a range', False), ('banana', '*', False)]
        for version_, range_, expected in cases:
            with self.subTest(version=version_, range=range_):
                self.assertEqual(library.satisfies(version_, range_), expected)

    def test_levilamina_dependency_keys(self):
        self.assertTrue(library.is_levilamina('github.com/LiteLDev/LeviLamina#client'))
        self.assertTrue(library.is_levilamina('GITHUB.COM/liteldev/levilamina'))
        self.assertFalse(library.is_levilamina('github.com/LiteLDev/LeviLaminaPlus'))
        self.assertEqual(library.loader_range({LL + '#client': '26.51.*', LL: '26.60.*', 'github.com/a/b': '1.*'}),
                         '26.51.* || 26.60.*')


class CatalogueTests(unittest.TestCase):
    def catalogue(self):
        return {'url': 'https://levimc.org/mods/', 'mods': [
            {'id': 'github.com/LiteLDev/Arke', 'name': 'Arke', 'description': 'Shaders', 'owner': 'LiteLDev',
             'logo': 'https://levimc.org/a.webp', 'tags': ['visual', 'type:mod'], 'side': ['client'], 'platform': ['win-x64'],
             'gameVersions': ['1.26.60'], 'deps': {LL: '>26.60.8 <26.61.0'}, 'stars': 113},
            {'id': 'github.com/a/Footfall', 'name': 'Footfall', 'side': ['client'], 'platform': ['win-x64'],
             'gameVersions': ['1.26.60'], 'deps': {LL: '26.60.9'}},
            {'id': 'github.com/a/Old', 'name': 'Old', 'side': ['client'], 'platform': ['win-x64'],
             'gameVersions': ['1.26.60', '1.26.51'], 'deps': {LL: '26.51.*'}},
            {'id': 'github.com/a/Other', 'name': 'Other', 'side': ['client'], 'platform': ['win-x64'],
             'gameVersions': ['1.21.132'], 'deps': {LL: '1.9.*'}},
            {'id': 'github.com/a/ServerOnly', 'name': 'Server', 'side': ['server'], 'platform': ['win-x64'], 'deps': {LL: '*'}},
            {'id': 'github.com/a/Linux', 'name': 'Linux', 'side': ['client'], 'platform': ['linux-x64'], 'deps': {LL: '*'}}]}

    def test_the_library_lists_windows_client_mods_and_how_they_fit(self):
        result = library.library(self.catalogue(), '26.60.12', '1.26.60.5',
                                 {'arke': {'id': 'github.com/litelDev/arke', 'version': '0.1.6'}}, None,
                                 ['26.60.12', '26.60.10', '26.60.9', '26.60.5'])
        mods = {m['name']: m for m in result['mods']}
        self.assertEqual(list(mods), ['Arke', 'Footfall', 'Old', 'Other'])
        self.assertEqual(mods['Arke']['fits'], 'fits')
        self.assertEqual(mods['Arke']['tags'], ['visual'])
        self.assertEqual(mods['Arke']['installed'], {'folder': 'arke', 'version': '0.1.6', 'latest': None, 'updateAvailable': False})
        latest = library.latest_versions({'arke': {'id': 'github.com/LiteLDev/Arke', 'version': '0.1.6'}}, '26.60.12',
                                         lambda identifier: {'versions': [version('0.1.7', '>26.60.8 <26.61.0')]})
        self.assertEqual(latest, {'github.com/liteldev/arke': '0.1.7'})
        updated = library.library(self.catalogue(), '26.60.12', '1.26.60.5',
                                  {'arke': {'id': 'github.com/LiteLDev/Arke', 'version': '0.1.6'}}, latest=latest)
        self.assertTrue(updated['mods'][0]['installed']['updateAvailable'])
        self.assertEqual((mods['Footfall']['fits'], mods['Footfall']['loaderVersions']), ('switch', ['26.60.9']))
        self.assertEqual(mods['Old']['fits'], 'older')
        self.assertEqual(mods['Other']['fits'], 'other')
        self.assertIsNone(mods['Footfall']['installed'])

    def test_the_catalogue_is_kept_for_an_hour_and_kept_when_levimc_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder) / 'levimc-mods.json'
            with patch.object(library, 'cache_path', return_value=cache), \
                    patch.object(library, 'fetch', return_value=self.catalogue()) as fetch:
                data, error = library.load_catalogue()
                self.assertIsNone(error); self.assertEqual(len(data['mods']), 6)
                library.load_catalogue()
                self.assertEqual(fetch.call_count, 1)  # fresh: read from disk
                library.load_catalogue(now=time.time() + 2 * 3600)
                self.assertEqual(fetch.call_count, 2)
            with patch.object(library, 'cache_path', return_value=cache), \
                    patch.object(library, 'fetch', side_effect=RuntimeError('offline')):
                data, error = library.load_catalogue('force')
            self.assertEqual((error, len(data['mods'])), ('offline', 6))

    def test_only_levimc_org_is_asked(self):
        for url in ('http://levimc.org/api/v4/mods/index.json', 'https://evil.example/api/v4/mods/index.json',
                    'https://user@levimc.org/x'):
            with self.assertRaisesRegex(RuntimeError, 'Invalid LeviMC'):
                library.fetch(url)
        with self.assertRaisesRegex(RuntimeError, 'GitHub repositories only'):
            library.detail('gitlab.com/a/b')


class ChooseTests(unittest.TestCase):
    def test_the_newest_version_for_the_installed_levilamina(self):
        page = {'name': 'Mod', 'versions': [version('2.0.0', '26.61.*'), version('1.2.0-rc.1', '26.60.*', prerelease=True),
                                            version('1.1.0', '26.60.*', variant='client'), version('1.0.0', '26.51.*')]}
        chosen, variant, _ = library.choose_version(page, '26.60.12')
        self.assertEqual((chosen['version'], variant), ('1.1.0', 'client'))
        self.assertEqual(library.choose_version(page, '26.60.12', '1.2.0-rc.1')[0]['version'], '1.2.0-rc.1')
        self.assertEqual(library.choose_version(page, '26.51.9')[0]['version'], '1.0.0')
        with self.assertRaisesRegex(RuntimeError, r'no version for LeviLamina 26.40.6 \(the newest needs LeviLamina 26.61.\*\)'):
            library.choose_version(page, '26.40.6')
        with self.assertRaisesRegex(RuntimeError, 'no version 9.9.9'):
            library.choose_version(page, '26.60.12', '9.9.9')

    def test_a_version_without_a_client_build_or_levilamina_range_is_passed_over(self):
        page = {'name': 'Mod', 'versions': [version('3.0.0', '26.60.*', side='server'),
                                            {'version': '2.0.0', 'variants': {'': [{'side': 'client', 'platform': 'win-x64', 'deps': {}}]}},
                                            version('1.0.0', '26.60.*')]}
        self.assertEqual(library.choose_version(page, '26.60.12')[0]['version'], '1.0.0')


class InstallTests(unittest.TestCase):
    """Two mods as their repositories publish them: Viewer (lip.toml, an mcmod asset) depending on Core (tooth.json,
    a zip asset placed under mods/)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.levi = Path(folder.name) / 'levilamina'
        (self.levi / 'payload/mods/LeviLamina').mkdir(parents=True)
        self.viewer = zip_data({'manifest.json': json.dumps({'name': 'Viewer', 'entry': 'Viewer.dll', 'type': 'native',
                                                              'version': '1.1.0'}), 'Viewer.dll': b'viewer 1.1',
                                'config/config.json': b'{"default": true}', 'legacy.dll': b'only in 1.1'})
        self.core = zip_data({'Core/manifest.json': json.dumps({'name': 'Core', 'entry': 'Core.dll', 'type': 'native'}),
                              'Core/Core.dll': b'core', 'README.md': b'not placed'})
        self.pages = {
            'github.com/a/viewer': {'id': 'github.com/a/Viewer', 'name': 'Viewer', 'url': 'https://levimc.org/mods/github.com/a/Viewer/',
                                    'versions': [version('1.1.0', '>=26.60.5 <26.61.0', deps={'github.com/b/Core#client': '0.3.*'}),
                                                 version('1.0.0', '26.51.*')]},
            'github.com/b/core': {'id': 'github.com/b/Core', 'name': 'Core',
                                  'versions': [version('0.4.0', '26.60.*', variant='client'), version('0.3.2', '26.60.*', variant='client'),
                                               version('0.3.1', '26.51.*', variant='client')]}}
        self.files = {
            'https://raw.githubusercontent.com/a/Viewer/v1.1.0/lip.toml': (
                'format = 4\nid = "github.com/a/Viewer"\nversion = "1.1.0"\n[[variants.""]]\nside = "server"\nplatform = "win-x64"\n'
                '[[variants.""]]\nside = "client"\nplatform = "win-x64"\n[variants."".deps]\n"github.com/LiteLDev/LeviLamina" = ">=26.60.5 <26.61.0"\n'
                '[[variants."".assets]]\ntype = "mcmod"\nurls = ["https://{{id}}/releases/download/v{{version}}/Viewer.zip"]\n').encode(),
            'https://raw.githubusercontent.com/b/Core/v0.3.2/tooth.json': json.dumps({'format_version': 3, 'tooth': 'github.com/b/Core', 'version': '0.3.2', 'variants': [
                {'label': 'client', 'platform': 'win-x64', 'assets': [{'type': 'zip', 'urls': ['https://{{tooth}}/releases/download/v{{version}}/core.zip'],
                                                                        'placements': [{'type': 'dir', 'src': 'Core', 'dest': 'mods/Core'}]}]}]}).encode(),
            'https://github.com/a/Viewer/releases/download/v1.1.0/Viewer.zip': self.viewer,
            'https://github.com/b/Core/releases/download/v0.3.2/core.zip': self.core}
        self.digests = {('github.com/a/Viewer', '1.1.0'): {'https://github.com/a/Viewer/releases/download/v1.1.0/Viewer.zip': hashlib.sha256(self.viewer).hexdigest()},
                        ('github.com/b/Core', '0.3.2'): {'https://github.com/b/Core/releases/download/v0.3.2/core.zip': hashlib.sha256(self.core).hexdigest()}}
        self.requests = []

    def github(self, url, *args):
        self.requests.append(url)
        if url not in self.files:
            raise enhancements.NotFound(url)
        return self.files[url]

    def install(self, mod='github.com/a/Viewer', loader='26.60.12', requested=None):
        return library.install(self.levi, loader, mod, requested, github_fetch=self.github,
                               page_for=lambda identifier: self.pages[identifier.casefold()],
                               digests_for=lambda identifier, number: self.digests.get((identifier, number), {}))

    def test_a_mod_and_its_dependency_install_into_the_mods_folder(self):
        self.assertEqual(self.install(), [('Core', '0.3.2'), ('Viewer', '1.1.0')])
        mods = self.levi / 'payload/mods'
        self.assertEqual((mods / 'Viewer/Viewer.dll').read_bytes(), b'viewer 1.1')
        self.assertEqual((mods / 'Core/Core.dll').read_bytes(), b'core')
        self.assertFalse((mods / 'README.md').exists())
        records = library.read_records(self.levi)
        self.assertEqual((records['Viewer']['version'], records['Viewer']['leviLamina']), ('1.1.0', '>=26.60.5 <26.61.0'))
        self.assertEqual((records['Core']['id'], records['Core']['version'], records['Core']['variant']), ('github.com/b/Core', '0.3.2', 'client'))
        # every request is to the mods' own repositories on GitHub
        self.assertTrue(all(u.startswith(('https://raw.githubusercontent.com/a/Viewer/', 'https://raw.githubusercontent.com/b/Core/',
                                          'https://github.com/a/Viewer/releases/', 'https://github.com/b/Core/releases/')) for u in self.requests))

    def test_an_update_replaces_only_the_files_the_mod_installed(self):
        self.install()
        mods = self.levi / 'payload/mods'
        self.assertIn('legacy.dll', library.read_records(self.levi)['Viewer']['files'])
        (mods / 'Viewer/config/config.json').write_text('{"mine": true}')
        (mods / 'Viewer/data').mkdir(); (mods / 'Viewer/data/saved.txt').write_text('kept')
        (mods / 'Viewer/shaderpacks').mkdir(); (mods / 'Viewer/shaderpacks/pack.zip').write_bytes(b'player added')
        # Viewer 1.2.0: a new library, no legacy.dll, new default settings
        newer = zip_data({'manifest.json': json.dumps({'name': 'Viewer', 'entry': 'Viewer.dll', 'type': 'native'}),
                          'Viewer.dll': b'viewer 1.2', 'config/config.json': b'{"default": 2}'})
        self.pages['github.com/a/viewer']['versions'].insert(0, version('1.2.0', '>=26.60.5 <26.61.0', deps={'github.com/b/Core#client': '0.3.*'}))
        self.files['https://raw.githubusercontent.com/a/Viewer/v1.2.0/lip.toml'] = \
            self.files['https://raw.githubusercontent.com/a/Viewer/v1.1.0/lip.toml'].replace(b'version = "1.1.0"', b'version = "1.2.0"')
        self.files['https://github.com/a/Viewer/releases/download/v1.2.0/Viewer.zip'] = newer
        self.digests[('github.com/a/Viewer', '1.2.0')] = {'https://github.com/a/Viewer/releases/download/v1.2.0/Viewer.zip': hashlib.sha256(newer).hexdigest()}
        self.requests.clear()
        self.assertEqual(self.install(), [('Viewer', '1.2.0')])
        self.assertFalse(any('/b/Core/' in u for u in self.requests))  # Core 0.3.2 already satisfies 0.3.*
        self.assertEqual((mods / 'Viewer/Viewer.dll').read_bytes(), b'viewer 1.2')
        self.assertFalse((mods / 'Viewer/legacy.dll').exists())
        self.assertEqual((mods / 'Viewer/shaderpacks/pack.zip').read_bytes(), b'player added')
        self.assertEqual((mods / 'Viewer/config/config.json').read_text(), '{"mine": true}')
        self.assertEqual((mods / 'Viewer/data/saved.txt').read_text(), 'kept')
        self.assertEqual(library.read_records(self.levi)['Viewer']['version'], '1.2.0')
        self.assertEqual(sorted(p.name for p in mods.iterdir() if not p.name.startswith('.')), ['Core', 'LeviLamina', 'Viewer'])

    def test_nothing_is_installed_when_a_check_fails(self):
        cases = [
            ('digest', lambda: self.digests.update({('github.com/a/Viewer', '1.1.0'): {}}), 'publishes no SHA-256'),
            ('hash', lambda: self.files.update({'https://github.com/a/Viewer/releases/download/v1.1.0/Viewer.zip': b'tampered'}), 'SHA-256 check'),
            ('foreign', lambda: self.files.update({'https://raw.githubusercontent.com/a/Viewer/v1.1.0/lip.toml':
                self.files['https://raw.githubusercontent.com/a/Viewer/v1.1.0/lip.toml'].replace(b'https://{{id}}/', b'https://github.com/evil/x/')}), 'outside its own GitHub releases'),
            ('self', lambda: self.files.update({'https://raw.githubusercontent.com/a/Viewer/v1.1.0/lip.toml':
                self.files['https://raw.githubusercontent.com/a/Viewer/v1.1.0/lip.toml'].replace(b'"mcmod"', b'"self"')}), 'packaged as "self"'),
            ('outside', lambda: self.files.update({'https://raw.githubusercontent.com/b/Core/v0.3.2/tooth.json':
                self.files['https://raw.githubusercontent.com/b/Core/v0.3.2/tooth.json'].replace(b'mods/Core', b'Core')}), 'outside the mods folder'),
            ('into levilamina', lambda: self.files.update({'https://raw.githubusercontent.com/b/Core/v0.3.2/tooth.json':
                self.files['https://raw.githubusercontent.com/b/Core/v0.3.2/tooth.json'].replace(b'mods/Core', b'mods/LeviLamina')}), 'writes into LeviLamina'),
            ('loader', None, 'no version for LeviLamina 26.40.6')]
        for name, change, message in cases:
            with self.subTest(name), patch.dict(self.files), patch.dict(self.digests):
                if change:
                    change()
                with self.assertRaisesRegex(RuntimeError, message):
                    self.install(loader='26.40.6' if name == 'loader' else '26.60.12')
                self.assertEqual([p.name for p in (self.levi / 'payload/mods').iterdir()], ['LeviLamina'])
                self.assertEqual(library.read_records(self.levi), {})


class InstalledModTests(unittest.TestCase):
    def test_installed_mods_show_their_library_version_and_whether_they_fit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve(); prefix, game = root / 'prefix', root / 'game'
            levi = enhancements.root_for(prefix, game, 'levilamina')
            (levi / 'payload/mods/Viewer').mkdir(parents=True); (levi / 'payload/mods/Manual').mkdir()
            (levi / 'receipt.json').write_text(json.dumps({'version': '26.60.12'}))
            for name in ('Viewer', 'Manual'):
                (levi / 'payload/mods' / name / 'manifest.json').write_text(json.dumps({'name': name, 'entry': 'x.dll', 'type': 'native'}))
            library.write_records(levi, {'Viewer': {'id': 'github.com/a/Viewer', 'version': '1.1.0', 'leviLamina': '26.60.9'}})
            mods = {m['folder']: m for m in enhancements.installed_mods(prefix, game)}
            self.assertEqual((mods['Viewer']['libraryId'], mods['Viewer']['libraryVersion'], mods['Viewer']['fitsLoader']),
                             ('github.com/a/Viewer', '1.1.0', False))
            self.assertIsNone(mods['Manual']['libraryId']); self.assertIsNone(mods['Manual']['fitsLoader'])
            enhancements.remove_mod(prefix, game, 'Viewer')
            self.assertEqual(library.read_records(levi), {})


if __name__ == '__main__':
    unittest.main()
