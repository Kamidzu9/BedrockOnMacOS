"""Arke requirements stay profile-scoped and explain only actual setting changes."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_arke_settings as arke
import launcher_graphics as graphics
import launcher_profiles as profiles
import launcher_service as service


class ArkeSettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for module in (profiles, service):
            scope = patch.object(module, 'DATA', self.root); scope.start(); self.addCleanup(scope.stop)
        self.profile = profiles.create_profile('Shaders')
        self.identifier = self.profile['id']
        self.prefix = Path(self.profile['prefixes']['metalsharp-fex'])
        self.game = self.root / 'game'

    def install_arke(self, managed=True):
        if managed:
            base = arke.enhancements.root_for(self.prefix, self.game, 'levilamina')
            base.mkdir(parents=True); (base / 'receipt.json').write_text('{}')
            mod = base / 'payload/mods/arke/arke.dll'
        else:
            mod = self.game / 'mods/arke/arke.dll'
        mod.parent.mkdir(parents=True, exist_ok=True); mod.write_bytes(b'fixture')

    def prepare(self, backend='fex-mullion'):
        return arke.prepare(self.identifier, self.prefix, self.game, backend)

    def test_no_arke_leaves_all_preferences_untouched(self):
        self.assertFalse(self.prepare()['detected'])
        self.assertFalse(graphics.settings_path(self.identifier).exists())

    def test_fex_enables_requirements_and_shows_the_sheet_on_every_arke_launch(self):
        self.install_arke()
        first = self.prepare('fex-vkd3d')
        self.assertEqual([r['id'] for r in first['changes']], ['fexRayTracing', 'fexMetalFXScale', 'fexMetalFXSharpness'])
        self.assertEqual(first['notice']['renderer'], 'VKD3D')
        self.assertIs(first['notice']['updated'], True)
        arke.acknowledge(self.identifier, 'fex-vkd3d', first['notice']['id'])
        # switching to Mullion (or launching again) still says what Arke runs with, as already set
        second = self.prepare()
        self.assertEqual(second['changes'], [])
        self.assertEqual(second['notice']['renderer'], 'Mullion')
        self.assertIs(second['notice']['updated'], False)
        self.assertNotEqual(second['notice']['id'], first['notice']['id'])
        self.assertEqual([r['id'] for r in second['notice']['changes']], ['fexRayTracing', 'fexMetalFXScale', 'metal3'])
        settings = graphics.read_settings(self.identifier)
        self.assertIs(settings['fexRayTracing'], True)
        self.assertEqual((settings['fexMetalFXScale'], settings['fexMetalFXSharpness']), ('1.75', '0'))
        self.assertNotIn('metal3Fallback', settings)

    def test_already_correct_preferences_show_a_ready_sheet_and_stay_as_they_are(self):
        self.install_arke(False)
        graphics.save_settings(self.identifier, {'fexRayTracing': True, 'fexMetalFXScale': '1.75', 'fexMetalFXSharpness': '0',
                                                 'future': 'keep'})
        result = self.prepare()
        self.assertEqual(result['changes'], [])
        self.assertIs(result['notice']['updated'], False)
        settings = graphics.read_settings(self.identifier)
        self.assertEqual((settings['fexRayTracing'], settings['fexMetalFXScale'], settings['future']), (True, '1.75', 'keep'))

    def test_dlss_gives_way_to_metalfx_at_1_75_without_sharpening(self):
        self.install_arke()
        graphics.save_settings(self.identifier, {'fexRayTracing': True, 'fexDLSS': True, 'fexMetalFXScale': '2',
                                                 'fexMetalFXSharpness': '15'})
        result = self.prepare()
        self.assertEqual([r['id'] for r in result['changes']], ['fexDLSS', 'fexMetalFXScale', 'fexMetalFXSharpness'])
        # the sheet lists what Arke runs with, ending with Metal 3; DLSS and sharpening turn off without rows
        self.assertEqual([r['id'] for r in result['notice']['changes']], ['fexRayTracing', 'fexMetalFXScale', 'metal3'])
        settings = graphics.read_settings(self.identifier)
        self.assertEqual((settings['fexDLSS'], settings['fexMetalFXScale'], settings['fexMetalFXSharpness']), (False, '1.75', '0'))

    def test_gptk4_gets_rtx_metalfx_and_metal3_without_touching_other_renderers(self):
        self.install_arke()
        graphics.save_settings(self.identifier, {'metal3Fallback': False, 'gptkDLSS': True, 'future': 123})
        result = self.prepare('d3dmetal')
        self.assertEqual([r['id'] for r in result['changes']],
                         ['gptk4RayTracing', 'gptkDLSS', 'gptkMetalFXScale', 'gptkMetalFXSharpness', 'metal3Fallback'])
        self.assertEqual([r['id'] for r in result['notice']['changes']], ['gptk4RayTracing', 'gptkMetalFXScale', 'metal3Fallback'])
        self.assertIs(result['notice']['updated'], True)
        settings = graphics.read_settings(self.identifier)
        self.assertIs(settings['gptk4RayTracing'], True)
        self.assertIs(settings['gptkDLSS'], False)
        self.assertEqual((settings['gptkMetalFXScale'], settings['gptkMetalFXSharpness']), ('1.75', '0'))
        self.assertIs(settings['metal3Fallback'], True)
        self.assertNotIn('fexRayTracing', settings)
        self.assertNotIn('mullionRayTracing', settings)
        self.assertEqual(settings['future'], 123)

    def test_gptk3_and_rosetta_mullion_get_their_own_requirements(self):
        self.install_arke()
        gptk3 = self.prepare('d3dmetal-gptk3')
        self.assertEqual([r['id'] for r in gptk3['changes']], ['gptkMetalFXScale', 'gptkMetalFXSharpness'])
        self.assertEqual([r['id'] for r in gptk3['notice']['changes']], ['gptk3RayTracing', 'gptkMetalFXScale', 'metal3'])
        self.assertEqual(gptk3['notice']['renderer'], 'GPTK 3')
        mullion = self.prepare('dxmt')
        self.assertEqual([r['id'] for r in mullion['notice']['changes']],
                         ['mullionRayTracing', 'mullionMetalFXScale', 'metal3'])
        self.assertEqual(mullion['notice']['renderer'], 'Mullion')
        settings = graphics.read_settings(self.identifier)
        self.assertTrue(settings['mullionRayTracing'])
        self.assertEqual((settings['mullionMetalFXScale'], settings['mullionMetalFXSharpness']), ('1.75', '0'))
        self.assertNotIn('fexRayTracing', settings)

    def test_gptk4_already_set_up_shows_a_ready_sheet(self):
        self.install_arke()
        graphics.save_settings(self.identifier, {'gptk4RayTracing': True, 'gptkMetalFXScale': '1.75', 'gptkMetalFXSharpness': '0'})
        with patch.object(graphics, 'default_metal3_fallback', return_value=True):
            result = self.prepare('d3dmetal')
        self.assertEqual(result['changes'], [])
        self.assertIs(result['notice']['updated'], False)
        self.assertEqual([r['id'] for r in result['notice']['changes']], ['gptk4RayTracing', 'gptkMetalFXScale', 'metal3Fallback'])

    def test_notice_and_settings_are_isolated_from_other_profiles_and_renderer_families(self):
        self.install_arke()
        result = self.prepare()
        other = profiles.create_profile('Other')
        other_prefix = Path(other['prefixes']['metalsharp-fex'])
        self.assertFalse(arke.prepare(other['id'], other_prefix, self.game, 'fex-mullion')['detected'])
        self.assertFalse(graphics.settings_path(other['id']).exists())
        with self.assertRaises(RuntimeError):
            arke.acknowledge(other['id'], 'fex-mullion', result['notice']['id'])
        with self.assertRaises(RuntimeError):
            arke.acknowledge(self.identifier, 'd3dmetal', result['notice']['id'])

    def test_requirements_are_reapplied_and_the_sheet_says_so_again(self):
        self.install_arke()
        result = self.prepare()
        arke.acknowledge(self.identifier, 'fex-vkd3d', result['notice']['id'])
        graphics.save_settings(self.identifier, {'fexRayTracing': False, 'fexMetalFXScale': 'off'})
        result = self.prepare()
        self.assertEqual(len(result['changes']), 2)
        self.assertIs(result['notice']['updated'], True)
        self.assertEqual(graphics.read_settings(self.identifier)['fexMetalFXScale'], '1.75')

    def test_cli_uses_operation_lock_and_refuses_to_change_a_running_game(self):
        self.install_arke()
        arguments = ['launcher_service', '--profile', self.identifier, '--runtime', 'metalsharp-fex',
                     'arke-prepare', '--game-dir', str(self.game), '--graphics-backend', 'fex-mullion']
        with patch.object(sys, 'argv', arguments), patch.object(service, 'game_record', return_value={'path': str(self.game)}), \
                patch.object(service, 'game_running', return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'Close the current Minecraft'):
                service.main()
        self.assertFalse(graphics.settings_path(self.identifier).exists())
        with patch.object(sys, 'argv', arguments), patch.object(service, 'game_record', return_value={'path': str(self.game)}), \
                patch.object(service, 'game_running', return_value=False), contextlib.redirect_stdout(io.StringIO()) as output:
            service.main()
        self.assertIsNotNone(json.loads(output.getvalue())['notice'])
