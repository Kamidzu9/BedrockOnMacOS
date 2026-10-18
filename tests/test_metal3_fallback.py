"""The visible fallback is a per-profile Metal mode within the included GPTK."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_graphics as graphics
import launcher_profiles as profiles
import launcher_accounts as accounts
import launcher_profile_lifecycle as lifecycle
import launcher_service as service


class Metal3FallbackTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        for module in (profiles, accounts, service):
            scope = patch.object(module, 'DATA', self.root)
            scope.start(); self.addCleanup(scope.stop)
        self.profile = profiles.create_profile('Golden Gate')['id']

    def test_golden_gate_defaults_on_and_explicit_off_overrides_auto(self):
        with patch.object(graphics.platform, 'mac_ver', return_value=('27.0.1', (), 'arm64')):
            self.assertTrue(graphics.metal3_fallback(self.profile))
            automatic = graphics.runtime_plan('d3dmetal', self.root)
            disabled = graphics.runtime_plan('d3dmetal', self.root, metal3_fallback=False)
            self.assertEqual(automatic['environment']['D3DM_MTL4'], '0')
            self.assertEqual(disabled['environment']['D3DM_MTL4'], '1')
            self.assertEqual(automatic['components'], disabled['components'])
        with patch.object(graphics.platform, 'mac_ver', return_value=('26.5.2', (), 'arm64')):
            self.assertFalse(graphics.metal3_fallback(self.profile))
            self.assertEqual(graphics.runtime_plan('d3dmetal', metal3_fallback=True)['environment']['D3DM_MTL4'], '0')

    def test_preference_is_per_profile_preserves_hidpi_and_selected_renderer(self):
        other = profiles.create_profile('Other')['id']
        graphics.save_settings(self.profile, {'highDPI': True, 'future': 42, 'graphicsBackend': 'd3dmetal-gptk3'})
        graphics.save_metal3_fallback(self.profile, False)
        with patch.object(graphics, 'default_metal3_fallback', return_value=True):
            self.assertFalse(graphics.metal3_fallback(self.profile))
            self.assertTrue(graphics.metal3_fallback(other))
        self.assertEqual(graphics.read_backend(self.profile), 'd3dmetal-gptk3')
        self.assertEqual(graphics.read_settings(self.profile)['highDPI'], True)
        self.assertEqual(graphics.read_settings(self.profile)['future'], 42)
        with self.assertRaises(ValueError): graphics.save_metal3_fallback(self.profile, 1)

    def test_toggle_command_saves_for_the_selected_profile(self):
        with patch.object(service, 'game_running', return_value=False), \
                patch.object(sys, 'argv', ['launcher_service', '--profile', self.profile, 'metal3-setting', '--enabled', 'off']):
            service.main()
        self.assertFalse(graphics.metal3_fallback(self.profile))

    def test_archives_preserve_choice_and_missing_choice_keeps_auto_detection(self):
        graphics.save_metal3_fallback(self.profile, False)
        with patch.object(lifecycle, 'stop_profile'):
            archive = lifecycle.archive_profile(self.profile, self.root / 'settings.bomprofile')
        restored = lifecycle.restore_profile(archive)
        self.assertFalse(graphics.metal3_fallback(restored['id']))
        other = profiles.create_profile('Automatic')['id']
        with patch.object(lifecycle, 'stop_profile'):
            archive = lifecycle.archive_profile(other, self.root / 'automatic.bomprofile')
        restored = lifecycle.restore_profile(archive)
        with patch.object(graphics, 'default_metal3_fallback', return_value=True):
            self.assertTrue(graphics.metal3_fallback(restored['id']))

    def test_switch_restarts_only_the_selected_prefix_and_repeats_without_restart(self):
        prefix = self.root / 'prefix'
        env = {'WINEPREFIX': str(prefix), 'D3DM_MTL4': '0'}
        with patch.object(graphics.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0)) as run:
            graphics.prepare_session('/runtime/bin/wine', prefix, env, 'd3dmetal')
            run.reset_mock()
            graphics.prepare_session('/runtime/bin/wine', prefix, env, 'd3dmetal')
            run.assert_not_called()
            env['D3DM_MTL4'] = '1'
            graphics.prepare_session('/runtime/bin/wine', prefix, env, 'd3dmetal')
            self.assertEqual([call.args[0][-1] for call in run.call_args_list], ['-k', '-w'])
            self.assertTrue(all(call.kwargs['env'] is env for call in run.call_args_list))
        self.assertEqual(json.loads((prefix / '.blockintosh-graphics.json').read_text())['metalMode'], '1')
