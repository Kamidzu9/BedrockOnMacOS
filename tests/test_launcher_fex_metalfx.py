"""Saved scales reach the selected renderer without changing game assets."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_fex_metalfx as metalfx
import launcher_graphics as graphics
import launcher_profiles as profiles
import launcher_service as service


class FEXMetalFXTests(unittest.TestCase):
    def test_input_scale_changes_restart_only_the_selected_prefix(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(graphics.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
            for value in ('off', '1.5', '1.5', '2', 'off'):
                graphics.prepare_session('/runtime/bin/wine', folder, {metalfx.ENVIRONMENT: value}, 'fex-mullion')
            self.assertEqual(run.call_count, 8)  # Initial backend + three scale changes; unchanged 1.5 stays warm.
            self.assertTrue(all(call.kwargs['env'][metalfx.ENVIRONMENT] in metalfx.SCALES for call in run.call_args_list))

    def test_cli_save_persists_per_profile_and_reaches_launch_environment(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(profiles, 'DATA', Path(folder)), \
                patch.object(service, 'DATA', Path(folder)), patch.object(service, 'game_running', return_value=False):
            identifier = profiles.create_profile('Upscaling')['id']
            other = profiles.create_profile('Other')['id']
            graphics.save_settings(identifier, {'graphicsBackend': 'dxmt', 'future': 42})
            with patch.object(sys, 'argv', ['launcher_service', '--profile', identifier, '--runtime', 'metalsharp-fex',
                                         'fex-metalfx-setting', '--scale', '1.75']), contextlib.redirect_stdout(io.StringIO()):
                service.main()
            env = {}
            metalfx.configure_launch(identifier, env)
            self.assertEqual(env[metalfx.ENVIRONMENT], '1.75')
            self.assertEqual(metalfx.scale(other), 'off')
            self.assertEqual(graphics.read_backend(identifier), 'dxmt')
            self.assertEqual(graphics.read_settings(identifier)['future'], 42)
            for invalid in ('1.25', '2x', 2, None):
                with self.assertRaises(ValueError):
                    metalfx.save(identifier, invalid)
            self.assertEqual(metalfx.scale(identifier), '1.75')

    def test_mullion_generates_both_api_configs_and_off_clears_inherited_enabling(self):
        for value in metalfx.SCALES:
            with self.subTest(scale=value), tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
                env = {metalfx.ENVIRONMENT: value, 'MULLION_CONFIG': 'd3d12.metalSpatialUpscale=True',
                       'MULLION_METALFX_SPATIAL_SWAPCHAIN': '1'}
                metalfx.prepare('fex-mullion', folder, env)
                path = Path(folder) / '.blockintosh-graphics/mullion.conf'
                config = path.read_text()
                for api in (11, 12):
                    self.assertIn(f'd3d{api}.metalSpatialUpscale = {"False" if value == "off" else "True"}', config)
                    self.assertIn(f'd3d{api}.metalSpatialUpscaleFactor = {"1.0" if value == "off" else value}', config)
                self.assertEqual(env['MULLION_CONFIG_FILE'], 'Z:' + str(path.resolve()).replace('/', '\\'))
                self.assertNotIn('MULLION_CONFIG', env)
                self.assertNotIn('MULLION_METALFX_SPATIAL_SWAPCHAIN', env)

    def test_vkd3d_scale_controls_config_and_environment_and_rosetta_is_untouched(self):
        for value in metalfx.SCALES:
            with self.subTest(scale=value), tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
                env = {metalfx.ENVIRONMENT: value, 'MULLION_CONFIG_FILE': 'old', 'VKD3D_METALFX_SPATIAL': 'inherited'}
                metalfx.prepare('fex-vkd3d', folder, env)
                path = Path(folder) / '.blockintosh-graphics/vkd3d.conf'
                config = path.read_text()
                self.assertIn('d3d12.metalSpatialUpscale = ' + ('False' if value == 'off' else 'True'), config)
                self.assertNotIn('metalSpatialUpscaleFactor', config)
                self.assertEqual(env['VKD3D_CONFIG_FILE'], str(path.resolve()))
                self.assertEqual(env['VKD3D_METALFX_SPATIAL'], '0' if value == 'off' else '1')
                self.assertNotIn('MULLION_CONFIG_FILE', env)
        with tempfile.TemporaryDirectory() as folder:
            env = {'KEEP': 'yes'}
            metalfx.prepare('d3dmetal', folder, env)
            self.assertEqual(list(Path(folder).iterdir()), [])
            self.assertEqual(env, {'KEEP': 'yes'})
