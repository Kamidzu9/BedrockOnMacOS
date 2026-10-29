"""Keep the optional ARM64 stack isolated from Rosetta runtime state."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_graphics as graphics
import launcher_metalsharp as metalsharp
import launcher_paths as paths
import launcher_profiles as profiles
import launcher_service as service
import launcher_video as video


class MetalSharpTests(unittest.TestCase):
    def test_switch_uses_independent_prefix_and_retains_rosetta_renderer(self):
        self.assertNotEqual(paths.default_prefix(paths.ENGINE), paths.default_prefix(metalsharp.ENGINE))
        with tempfile.TemporaryDirectory() as folder, patch.object(profiles, 'DATA', Path(folder)):
            profile = profiles.create_profile('Comparison')
            graphics.save_backend(profile['id'], 'dxmt')
            self.assertEqual(service.effective_backend(metalsharp.ENGINE, graphics.read_backend(profile['id'])), 'fex-vkd3d')
            self.assertEqual(graphics.read_backend(profile['id']), 'dxmt')
            self.assertNotEqual(profile['prefixes'][paths.ENGINE], profile['prefixes'][metalsharp.ENGINE])

    def test_fex_check_never_probes_rosetta(self):
        with patch.object(service, 'require_rosetta') as rosetta, patch.object(service, 'require_game_macos'), \
                patch.object(metalsharp, 'require_supported') as supported:
            service.require_runtime(metalsharp.ENGINE, 'd3dmetal')
            rosetta.assert_not_called()
            supported.assert_called_once()
            service.require_runtime(paths.ENGINE, 'd3dmetal')
            rosetta.assert_called_once()

    def test_fex_graphics_cannot_be_paired_with_rosetta(self):
        with self.assertRaisesRegex(RuntimeError, 'requires'):
            service.effective_backend(paths.ENGINE, 'fex-vkd3d')

    def test_fex_uses_the_same_final_process_pacing_and_clears_bootstrap_injection(self):
        for backend in ('fex-vkd3d', 'fex-mullion'):
            env = {video.ENVIRONMENT: '{"release":{"vsync":true,"fps":30}}',
                   video.HELPER_ENVIRONMENT: 'old', 'DYLD_INSERT_LIBRARIES': str(video.HELPER)}
            with patch.object(video.content, 'options_files', return_value=[]):
                video.prepare('/unused', 'release', backend, env)
            self.assertEqual(env[video.HELPER_ENVIRONMENT], str(video.HELPER))
            self.assertEqual(env['BOM_METAL_MAX_FPS'], '30')
            self.assertEqual(env['BOM_METAL_VSYNC'], '1')
            self.assertNotIn('DYLD_INSERT_LIBRARIES', env)
            self.assertEqual(video.wine_environment(env)['DYLD_INSERT_LIBRARIES'], str(video.HELPER))

    def test_command_uses_matched_renderer(self):
        command = service.game_command('/game', '/prefix', metalsharp.ENGINE, 'dxmt')
        self.assertEqual(command[command.index('--graphics') + 1], 'fex-vkd3d')
        self.assertNotIn('--game-mode', command)

    def test_rosetta_preserves_d3d12_and_optional_dxmt(self):
        self.assertEqual(service.effective_backend(paths.ENGINE, 'd3dmetal'), 'd3dmetal')
        command = service.game_command('/game', '/prefix', paths.ENGINE, 'd3dmetal-gptk3')
        self.assertEqual(command[command.index('--graphics') + 1], 'd3dmetal-gptk3')
        self.assertEqual(command[command.index('--engine') + 1], paths.ENGINE)
        self.assertEqual(service.effective_backend(paths.ENGINE, 'dxmt'), 'dxmt')

    def test_vkd3d_plan_pins_vulkan_and_blocks_silent_d3d11_fallback(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(metalsharp, 'installed_root', return_value=Path(folder)):
            plan = graphics.runtime_plan('fex-vkd3d')
            self.assertFalse(plan['available'])
            for filename in plan['missing']:
                path = Path(filename)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            env = {'GRAPHICS_BACKEND': 'dxmt', 'ACTIVE_GRAPHICS_BACKEND': 'dxmt',
                   'WINEDLLPATH_PREPEND': 'old-gptk', 'WINEDEBUG': '+all'}
            plan = graphics.apply_environment('fex-vkd3d', env)
            self.assertEqual(env['GRAPHICS_BACKEND'], 'vkd3d')
            self.assertEqual(env['WINEDEBUG'], '-all')
            self.assertIn('d3d11,d3d10core=d', plan['overrides'])
            self.assertNotIn('ACTIVE_GRAPHICS_BACKEND', env)
            self.assertNotIn('WINEDLLPATH_PREPEND', env)
            self.assertEqual(env['WINE_SONAME_LIBVULKAN'], str(Path(folder) / 'lib/libvulkan.1.dylib'))
            (Path(folder) / 'lib/dxvk/x86_64-windows/dxgi.dll').unlink()
            with self.assertRaisesRegex(RuntimeError, 'Missing FEX-VKD3D'):
                graphics.apply_environment('fex-vkd3d', {})


if __name__ == '__main__':
    unittest.main()

class RuntimeRendererSelectionTests(unittest.TestCase):
    def test_old_mullion_preferences_and_shortcuts_use_vkd3d_without_changing_rosetta(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(profiles, 'DATA', Path(folder)):
            profile = profiles.create_profile('Runtime switching')
            identifier = profile['id']
            graphics.save_backend(identifier, 'd3dmetal-gptk3')
            graphics.save_settings(identifier, {'fexGraphicsBackend': 'fex-mullion'})
            self.assertEqual(graphics.read_backend(identifier), 'd3dmetal-gptk3')
            self.assertEqual(graphics.read_fex_backend(identifier), 'fex-vkd3d')
            self.assertEqual(service.effective_backend(metalsharp.ENGINE, graphics.read_backend(identifier), identifier), 'fex-vkd3d')
            self.assertEqual(service.effective_backend(paths.ENGINE, graphics.read_backend(identifier), identifier), 'd3dmetal-gptk3')
            command = service.game_command('/game', '/prefix', metalsharp.ENGINE, 'fex-mullion')
            self.assertEqual(command[command.index('--graphics') + 1], 'fex-vkd3d')
            with self.assertRaisesRegex(RuntimeError, 'temporarily disabled'):
                graphics.save_backend(identifier, 'fex-mullion')
            self.assertNotIn('fex-mullion', [plan['id'] for plan in graphics.available_backends()])

    def test_mullion_uses_its_matched_metal_stack_without_gptk_or_vulkan_forcing(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(metalsharp, 'installed_root', return_value=Path(folder)):
            plan = graphics.runtime_plan('fex-mullion')
            for name in plan['missing']:
                p = Path(name); p.parent.mkdir(parents=True, exist_ok=True); p.touch()
            env = {'GRAPHICS_BACKEND': 'vkd3d', 'WINE_SONAME_LIBVULKAN': 'old', 'WINE_GPTK_LIBD3DSHARED_PATH': 'old'}
            plan = graphics.apply_environment('fex-mullion', env)
            self.assertEqual(env['GRAPHICS_BACKEND'], 'dxmt')
            self.assertNotIn('WINE_SONAME_LIBVULKAN', env)
            self.assertNotIn('WINE_GPTK_LIBD3DSHARED_PATH', env)
            self.assertIn('d3d11,d3d10core=d', plan['overrides'])
            with self.assertRaises(RuntimeError):
                service.effective_backend(paths.ENGINE, 'fex-mullion')
