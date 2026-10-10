"""Native host/runtime identity checks before handing over the licensed game."""
import hashlib
from pathlib import Path
import plistlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_game_host as host


class GameHostTests(unittest.TestCase):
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
        with patch.object(host.subprocess, 'run') as verify, self.assertRaises(RuntimeError):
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
        with self.assertRaises(RuntimeError): host.executable(self.root / 'other/bin/wine', self.bundle)
        redirected = self.root / 'other-ntdll.so'; redirected.write_bytes(b'runtime')
        self.config['ntdll'] = str(redirected); self.config_path.write_bytes(plistlib.dumps(self.config))
        with self.assertRaises(RuntimeError): host.executable(self.wine, self.bundle)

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
