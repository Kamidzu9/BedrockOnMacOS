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

    def test_fex_enables_requirements_and_keeps_pending_notice_until_acknowledged(self):
        self.install_arke()
        first = self.prepare('fex-vkd3d')
        self.assertEqual([r['id'] for r in first['changes']], ['fexRayTracing', 'fexDLSS'])
        self.assertEqual(first['notice']['renderer'], 'VKD3D')
        second = self.prepare()
        self.assertEqual(second['changes'], [])
        self.assertEqual(second['notice']['id'], first['notice']['id'])
        self.assertEqual(second['notice']['renderer'], 'Mullion')
        arke.acknowledge(self.identifier, 'fex-mullion', first['notice']['id'])
        self.assertIsNone(self.prepare()['notice'])
        settings = graphics.read_settings(self.identifier)
        self.assertIs(settings['fexRayTracing'], True)
        self.assertIs(settings['fexDLSS'], True)
        self.assertNotIn('metal3Fallback', settings)

    def test_already_correct_preferences_do_not_show_a_popup_or_get_rewritten(self):
        self.install_arke(False)
        graphics.save_settings(self.identifier, {'fexRayTracing': True, 'fexDLSS': True, 'future': 'keep'})
        before = graphics.settings_path(self.identifier).read_bytes()
        self.assertIsNone(self.prepare()['notice'])
        self.assertEqual(graphics.settings_path(self.identifier).read_bytes(), before)

    def test_notice_lists_only_missing_requirements_and_conflicting_spatial_scaling(self):
        self.install_arke()
        graphics.save_settings(self.identifier, {'fexRayTracing': True, 'fexDLSS': False, 'fexMetalFXScale': '2'})
        result = self.prepare()
        # every sheet ends with Metal 3, which VKD3D-Proton and Mullion always run Arke on; spatial upscaling turns off
        # without a row of its own
        self.assertEqual([r['id'] for r in result['notice']['changes']], ['fexDLSS', 'metal3'])
        self.assertEqual(graphics.read_settings(self.identifier)['fexMetalFXScale'], 'off')

    def test_gptk4_gets_rtx_dlss_and_metal3_without_touching_other_renderers(self):
        self.install_arke()
        graphics.save_settings(self.identifier, {'metal3Fallback': False, 'gptkMetalFXScale': '1.75', 'future': 123})
        result = self.prepare('d3dmetal')
        self.assertEqual([r['id'] for r in result['changes']],
                         ['gptk4RayTracing', 'gptkDLSS', 'gptkMetalFXScale', 'metal3Fallback'])
        self.assertEqual([r['id'] for r in result['notice']['changes']], ['gptk4RayTracing', 'gptkDLSS', 'metal3Fallback'])
        settings = graphics.read_settings(self.identifier)
        self.assertIs(settings['gptk4RayTracing'], True)
        self.assertIs(settings['gptkDLSS'], True)
        self.assertEqual(settings['gptkMetalFXScale'], 'off')
        self.assertIs(settings['metal3Fallback'], True)
        self.assertNotIn('fexRayTracing', settings)
        self.assertNotIn('mullionRayTracing', settings)
        self.assertEqual(settings['future'], 123)

    def test_gptk3_and_rosetta_mullion_get_their_own_requirements(self):
        self.install_arke()
        gptk3 = self.prepare('d3dmetal-gptk3')
        self.assertEqual([r['id'] for r in gptk3['notice']['changes']], ['gptkDLSS', 'metal3'])
        self.assertEqual(gptk3['notice']['renderer'], 'GPTK 3')
        mullion = self.prepare('dxmt')
        self.assertEqual([r['id'] for r in mullion['notice']['changes']],
                         ['mullionRayTracing', 'mullionDLSS', 'metal3'])
        self.assertEqual(mullion['notice']['renderer'], 'Mullion')
        settings = graphics.read_settings(self.identifier)
        self.assertTrue(settings['mullionRayTracing'] and settings['mullionDLSS'])
        self.assertNotIn('fexRayTracing', settings)

    def test_gptk4_with_rtx_dlss_and_metal3_already_on_shows_no_notice(self):
        self.install_arke()
        graphics.save_settings(self.identifier, {'gptkDLSS': True, 'gptk4RayTracing': True})
        before = graphics.settings_path(self.identifier).read_bytes()
        with patch.object(graphics, 'default_metal3_fallback', return_value=True):
            self.assertIsNone(self.prepare('d3dmetal')['notice'])
        self.assertEqual(graphics.settings_path(self.identifier).read_bytes(), before)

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

    def test_requirements_are_reapplied_without_repeating_an_acknowledged_notice(self):
        self.install_arke()
        result = self.prepare()
        arke.acknowledge(self.identifier, 'fex-vkd3d', result['notice']['id'])
        graphics.save_settings(self.identifier, {'fexRayTracing': False, 'fexDLSS': False})
        result = self.prepare()
        self.assertEqual(len(result['changes']), 2)
        self.assertIsNone(result['notice'])
        self.assertTrue(graphics.read_settings(self.identifier)['fexDLSS'])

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
