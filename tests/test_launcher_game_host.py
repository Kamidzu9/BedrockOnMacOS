"""Native host/runtime identity checks before handing over the licensed game."""
import hashlib
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_game_host as host


class GameHostTests(unittest.TestCase):
    def test_each_hosted_launch_clears_setup_helpers_and_cannot_inherit_a_previous_chain(self):
        env = {'BOM_GAME_HOST_EXEC': '/selected/game-host', 'BOM_GAME_HOST_CHAIN': '1', 'WINEPREFIX': '/selected/prefix'}
        from types import SimpleNamespace
        with patch.object(host.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
            for attempt in range(3):
                host.prepare_session(Path('/runtime/bin/wine'), env)
                self.assertNotIn('BOM_GAME_HOST_CHAIN', env)
            self.assertEqual([c.args[0] for c in run.call_args_list],
                             [['/runtime/bin/wineserver', flag] for _ in range(3) for flag in ('-k', '-w')])

    def test_raw_launch_stays_outside_host_chain_and_failed_restart_stops_launch(self):
        env = {'BOM_GAME_HOST_CHAIN': '1'}
        with patch.object(host.subprocess, 'run') as run:
            host.prepare_session('/runtime/bin/wine', env)
            run.assert_not_called()
        self.assertNotIn('BOM_GAME_HOST_CHAIN', env)
        from types import SimpleNamespace
        with patch.object(host.subprocess, 'run', return_value=SimpleNamespace(returncode=2)), self.assertRaisesRegex(RuntimeError, 'before entering'):
            host.prepare_session('/runtime/bin/wine', {'BOM_GAME_HOST_EXEC': '/selected/host'})

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.wine = self.root / 'engine/bin/wine'; self.wine.parent.mkdir(parents=True)
        self.wine.write_bytes(b'loader')
        self.runtime = self.root / 'engine/lib/wine/x86_64-unix/ntdll.so'
        self.runtime.parent.mkdir(parents=True); self.runtime.write_bytes(b'runtime')
        self.bundle = self.root / 'Minecraft.app'; contents = self.bundle / 'Contents'
        (contents / 'MacOS').mkdir(parents=True); (contents / 'Resources').mkdir()
        (contents / 'MacOS/MinecraftGameHost').write_bytes(b'host')
        self.config = {'wine': str(self.wine), 'ntdll': str(self.runtime),
                       'sha256': hashlib.sha256(self.runtime.read_bytes()).hexdigest()}
        self.config_path = contents / 'Resources/WineRuntime.plist'
        self.config_path.write_bytes(plistlib.dumps(self.config))
        (contents / 'Info.plist').write_bytes(plistlib.dumps({
            'LSSupportsGameMode': True, 'LSApplicationCategoryType': 'public.app-category.games'}))

    def test_matching_runtime_and_bundle_signature_are_required(self):
        with patch.object(host.subprocess, 'run') as verify:
            self.assertEqual(host.executable(self.wine, self.bundle), self.bundle / 'Contents/MacOS/MinecraftGameHost')
            verify.assert_called_once()
        self.runtime.write_bytes(b'updated-runtime')
        with patch.object(host.subprocess, 'run') as verify, self.assertRaisesRegex(RuntimeError, 'Wine runtime SHA-256 mismatch: expected .* found '):
            host.executable(self.wine, self.bundle)
        verify.assert_not_called()

    def test_relative_runtime_survives_moving_the_entire_app_payload(self):
        import os
        self.config['wine'] = os.path.relpath(self.wine, self.bundle / 'Contents/MacOS')
        self.config['ntdll'] = os.path.relpath(self.runtime, self.bundle / 'Contents/MacOS')
        self.config_path.write_bytes(plistlib.dumps(self.config))
        moved = self.root / 'Moved app with spaces'
        moved.mkdir()
        shutil.move(self.root / 'engine', moved / 'engine')
        shutil.move(self.bundle, moved / 'Minecraft.app')
        with patch.object(host.subprocess, 'run'):
            self.assertEqual(host.executable(moved / 'engine/bin/wine', moved / 'Minecraft.app'),
                             moved / 'Minecraft.app/Contents/MacOS/MinecraftGameHost')

    def test_other_engine_or_redirected_library_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError, 'Configured Wine executable .* differs from selected executable'):
            host.executable(self.root / 'other/bin/wine', self.bundle)
        redirected = self.root / 'other-ntdll.so'; redirected.write_bytes(b'runtime')
        self.config['ntdll'] = str(redirected); self.config_path.write_bytes(plistlib.dumps(self.config))
        with self.assertRaisesRegex(RuntimeError, 'Configured Wine library .* differs from expected library'):
            host.executable(self.wine, self.bundle)

    def test_fex_host_pins_arm64_core_and_uses_separate_preview_identity(self):
        self.runtime = self.root / 'engine/lib/wine/aarch64-unix/ntdll.so'
        self.runtime.parent.mkdir(parents=True); self.runtime.write_bytes(b'arm64-runtime')
        self.config.update(ntdll=str(self.runtime), architecture='arm64',
                           sha256=hashlib.sha256(self.runtime.read_bytes()).hexdigest())
        self.config_path.write_bytes(plistlib.dumps(self.config))
        game = self.root / 'game'; game.mkdir()
        (game / 'appxmanifest.xml').write_text('<Package><Identity Name="Microsoft.MinecraftWindowsBeta" /></Package>')
        with patch.object(host, 'FEX_PREVIEW_BUNDLE', self.bundle), patch.object(host.subprocess, 'run'):
            self.assertEqual(host.executable(self.wine, game=game), self.bundle / 'Contents/MacOS/MinecraftGameHost')
        self.config['architecture'] = 'x86_64'
        self.config_path.write_bytes(plistlib.dumps(self.config))
        with self.assertRaisesRegex(RuntimeError, 'Host architecture differs'):
            host.executable(self.wine, self.bundle)

    def test_signature_failure_preserves_codesign_diagnostic(self):
        failure = subprocess.CalledProcessError(1, ['codesign'], stderr='a sealed resource is missing or invalid\n')
        with patch.object(host.subprocess, 'run', side_effect=failure), self.assertRaises(RuntimeError) as raised:
            host.executable(self.wine, self.bundle)
        self.assertIn('verifying host code signature', str(raised.exception))
        self.assertIn('codesign exited 1: a sealed resource is missing or invalid', str(raised.exception))

    def test_packaged_failure_does_not_tell_players_to_build_developer_tools(self):
        (self.root / 'bundle.json').write_text('{}')
        self.runtime.write_bytes(b'changed-runtime')
        with patch.object(host, 'ROOT', self.root), self.assertRaises(RuntimeError) as raised:
            host.executable(self.wine, self.bundle)
        self.assertIn('Wine runtime SHA-256 mismatch', str(raised.exception))
        self.assertIn('Reinstall a fresh copy of Blockintosh', str(raised.exception))
        self.assertNotIn('build-game-host.py', str(raised.exception))
        self.assertNotIn('--no-game-mode', str(raised.exception))

    def test_missing_manifest_and_executable_are_distinguished(self):
        (self.bundle / 'Contents/MacOS/MinecraftGameHost').unlink()
        with self.assertRaisesRegex(RuntimeError, 'Host executable is missing'):
            host.executable(self.wine, self.bundle)
        self.config_path.unlink()
        with self.assertRaisesRegex(RuntimeError, 'reading WineRuntime.plist'):
            host.executable(self.wine, self.bundle)

    def test_invalid_plist_root_reports_metadata_failure(self):
        self.config_path.write_bytes(plistlib.dumps([]))
        with self.assertRaisesRegex(RuntimeError, 'Host property lists must contain dictionaries'):
            host.executable(self.wine, self.bundle)

    def test_missing_bundle_has_actionable_recovery(self):
        with self.assertRaisesRegex(RuntimeError, 'build-game-host.py'):
            host.executable(self.wine, self.root / 'missing.app')

    def test_container_selection_uses_manifest_identity_not_directory_name(self):
        game = self.root / 'preview-folder'; game.mkdir()
        for filename, name, expected in (
                ('appxmanifest.xml', 'Microsoft.MinecraftUWP', host.BUNDLE),
                ('AppxManifest.xml', 'Microsoft.MinecraftWindowsBeta', host.PREVIEW_BUNDLE)):
            with self.subTest(name=name):
                manifest = game / filename
                manifest.write_text(f'<Package xmlns="urn:appx"><Identity Name="{name}" /></Package>')
                self.assertEqual(host.bundle_for_game(game), expected)
                manifest.unlink()

    def test_unknown_edition_does_not_silently_select_release(self):
        game = self.root / 'game'; game.mkdir()
        for manifest in (None, '<broken', '<Package />', '<Package><Identity /></Package>'):
            with self.subTest(manifest=manifest):
                if manifest is not None:
                    (game / 'appxmanifest.xml').write_text(manifest)
                with self.assertRaisesRegex(RuntimeError, 'app manifest'):
                    host.bundle_for_game(game)

    def test_preview_launch_validates_preview_container_and_never_falls_back(self):
        preview = self.root / 'Preview.app'
        shutil.copytree(self.bundle, preview)
        game = self.root / 'game'; game.mkdir()
        (game / 'appxmanifest.xml').write_text('<Package><Identity Name="Microsoft.MinecraftWindowsBeta" /></Package>')
        with patch.object(host, 'BUNDLE', self.bundle), patch.object(host, 'PREVIEW_BUNDLE', preview), \
                patch.object(host.subprocess, 'run') as verify:
            self.assertEqual(host.executable(self.wine, game=game), preview / 'Contents/MacOS/MinecraftGameHost')
            self.assertEqual(verify.call_args.args[0][-1], str(preview))
            (preview / 'Contents/MacOS/MinecraftGameHost').unlink()
            with self.assertRaisesRegex(RuntimeError, 'build-game-host.py'):
                host.executable(self.wine, game=game)
