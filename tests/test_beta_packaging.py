"""Release payload boundaries: no developer paths or player data in an app."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tarfile
import io
import hashlib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from launcher_paths import ENGINE_VERSION, ENGINE_LOCK
spec = importlib.util.spec_from_file_location('package_backend', ROOT / 'scripts/package-native-backend.py')
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


class PackagingTests(unittest.TestCase):
    def test_unused_runtime_rpath_requires_pin_and_earlier_internal_dependency(self):
        spec = importlib.util.spec_from_file_location('verify_beta', ROOT / 'scripts/verify-native-beta.py')
        verifier = importlib.util.module_from_spec(spec); spec.loader.exec_module(verifier)
        with tempfile.TemporaryDirectory() as temporary:
            backend = Path(temporary).resolve()
            binary = backend / 'runtime' / verifier.launcher_metalsharp.RUNTIME_NAME / 'lib/wine/aarch64-unix/winemac.so'
            binary.parent.mkdir(parents=True); binary.write_bytes(b'pinned driver')
            dependency = binary.parent / 'win32u.so'; dependency.write_bytes(b'internal dependency')
            (backend / 'sources.lock.json').write_text(json.dumps({'metalsharp_blockintosh': {
                'driverSHA256': hashlib.sha256(binary.read_bytes()).hexdigest()}}))
            missing = str(backend / 'absent-build-machine/lib')
            rpaths = f'cmd LC_RPATH\ncmdsize 32\npath @loader_path/ (offset 12)\ncmd LC_RPATH\ncmdsize 100\npath {missing} (offset 12)\n'
            def inspect(command):
                return subprocess.CompletedProcess(command, 0, stdout=rpaths)
            with patch.object(verifier, 'run', side_effect=inspect), patch.object(verifier, 'dylib_dependencies',
                    return_value=['@rpath/win32u.so', '/usr/lib/libSystem.B.dylib']):
                self.assertTrue(verifier.pinned_unused_runtime_rpath(binary, backend, missing))
                self.assertFalse(verifier.pinned_unused_runtime_rpath(binary, backend, '/tmp/unrecorded'))
                dependency.unlink()
                self.assertFalse(verifier.pinned_unused_runtime_rpath(binary, backend, missing))
                dependency.symlink_to(backend / 'external')
                (backend / 'external').write_bytes(b'outside runtime')
                self.assertFalse(verifier.pinned_unused_runtime_rpath(binary, backend, missing))
                dependency.unlink(); dependency.write_bytes(b'internal dependency')
                binary.write_bytes(b'changed driver')
                self.assertFalse(verifier.pinned_unused_runtime_rpath(binary, backend, missing))
                binary.write_bytes(b'pinned driver')
                rpaths = f'cmd LC_RPATH\ncmdsize 100\npath {missing} (offset 12)\ncmd LC_RPATH\ncmdsize 32\npath @loader_path/ (offset 12)\n'
                self.assertFalse(verifier.pinned_unused_runtime_rpath(binary, backend, missing))

    def test_native_dependency_audit_excludes_library_identity_but_keeps_external_loads(self):
        spec = importlib.util.spec_from_file_location('verify_beta', ROOT / 'scripts/verify-native-beta.py')
        verifier = importlib.util.module_from_spec(spec); spec.loader.exec_module(verifier)
        identity = '/opt/vendor/libself.dylib'
        def inspect(command):
            text = 'binary:\n' + (identity + '\n' if '-D' in command else
                '\t' + identity + ' (compatibility version 1.0.0)\n\t/opt/vendor/libother.dylib (compatibility version 1.0.0)\n')
            return subprocess.CompletedProcess(command, 0, stdout=text)
        with patch.object(verifier, 'run', side_effect=inspect):
            self.assertEqual(verifier.dylib_dependencies(Path('binary')), ['/opt/vendor/libother.dylib'])
    def test_minecraft_payload_omits_unrelated_optional_native_game_shims(self):
        from build_runtime import prune_optional_game_shims
        with tempfile.TemporaryDirectory() as temporary:
            runtime = Path(temporary) / 'runtime'
            shims = runtime / 'share/metalsharp/assets/shims'
            shims.mkdir(parents=True); (shims / 'libSDL2.dylib').write_bytes(b'optional macOS 26 shim')
            core = runtime / 'lib/wine/aarch64-unix/ntdll.so'
            core.parent.mkdir(parents=True); core.write_bytes(b'preserve pinned core')
            prune_optional_game_shims(runtime)
            self.assertFalse(shims.exists())
            self.assertEqual(core.read_bytes(), b'preserve pinned core')
            shims.symlink_to(core.parent, target_is_directory=True)
            with self.assertRaisesRegex(RuntimeError, 'symbolic links'):
                prune_optional_game_shims(runtime)
            self.assertTrue(core.is_file())
    def test_vendor_build_path_exception_requires_exact_pinned_converter_and_system_dependencies(self):
        spec = importlib.util.spec_from_file_location('verify_beta', ROOT / 'scripts/verify-native-beta.py')
        verifier = importlib.util.module_from_spec(spec); spec.loader.exec_module(verifier)
        with tempfile.TemporaryDirectory() as temporary:
            backend = Path(temporary)
            binary = backend / 'runtime' / verifier.launcher_metalsharp.RUNTIME_NAME / 'lib/libmetalirconverter.dylib'
            binary.parent.mkdir(parents=True); binary.write_bytes(b'pinned converter')
            (backend / 'sources.lock.json').write_text(json.dumps({'metalsharp_blockintosh': {'graphicsSHA256': {
                'lib/libmetalirconverter.dylib': hashlib.sha256(binary.read_bytes()).hexdigest()}}}))
            vendor_path = '/AppleInternal/Library/BuildRoots/fixture/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX26.4.Internal.sdk/System/Library/PrivateFrameworks'
            system = subprocess.CompletedProcess([], 0, stdout='converter:\n\t@rpath/libmetalirconverter.dylib (compatibility version 0.0.0)\n\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0)\n')
            with patch.object(verifier, 'run', return_value=system):
                self.assertTrue(verifier.pinned_vendor_sdk_rpath(binary, backend, vendor_path))
                library = binary.parent
                contents = library.parent / 'Blockintosh Wine.app/Contents'
                contents.mkdir(parents=True)
                library.rename(contents / 'lib')
                library.symlink_to('Blockintosh Wine.app/Contents/lib', target_is_directory=True)
                self.assertTrue(verifier.pinned_vendor_sdk_rpath(contents / 'lib/libmetalirconverter.dylib', backend, vendor_path))
                self.assertFalse(verifier.pinned_vendor_sdk_rpath(binary, backend, '/tmp/injected'))
                binary.write_bytes(b'changed converter')
                self.assertFalse(verifier.pinned_vendor_sdk_rpath(binary, backend, vendor_path))
            binary.write_bytes(b'pinned converter')
            system.stdout += '\t@rpath/other.dylib (compatibility version 1.0.0)\n'
            with patch.object(verifier, 'run', return_value=system):
                self.assertFalse(verifier.pinned_vendor_sdk_rpath(binary, backend, vendor_path))
    def test_relocated_build_python_uses_its_existing_bundled_dependencies(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            placeholder = str(folder / '@@HOMEBREW_PREFIX@@/site-packages')
            self.assertEqual(packaging.python_site_packages({'sites': placeholder, 'siteCandidates': [str(folder)]}), folder)
            self.assertEqual(packaging.python_site_packages({'sites': str(folder)}), folder)
            with self.assertRaisesRegex(RuntimeError, 'no accessible site-packages'):
                packaging.python_site_packages({'sites': placeholder})
    def test_release_rejects_stale_download_and_shortcut_helpers(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            xodus, helper = root / 'xodus', root / 'native.dylib'
            xodus.write_bytes(b'BOM_XODUS_PROFILE BOM_XODUS_PROGRESS')
            helper.write_bytes(b'bom_command_shortcut_event')
            with self.assertRaisesRegex(RuntimeError, 'build-xodus.py'):
                packaging.verify_launcher_features(xodus, helper)
            xodus.write_bytes(b'BOM_XODUS_PACKAGE_PRODUCT')
            helper.write_bytes(b'old Metal helper')
            with self.assertRaisesRegex(RuntimeError, 'build-metal-frame-pacing.py'):
                packaging.verify_launcher_features(xodus, helper)
            helper.write_bytes(b'bom_command_shortcut_event')
            packaging.verify_launcher_features(xodus, helper)
    def test_python_libraries_use_verified_archive_members_and_keep_notices(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'artifacts').mkdir()
            source = root / 'artifacts/libraries.tar.gz'
            with tarfile.open(source, 'w:gz') as archive:
                for name, data in [('lib/libssl.3.dylib', b'library'), ('LICENSE', b'notice')]:
                    entry = tarfile.TarInfo(name); entry.size = len(data)
                    archive.addfile(entry, io.BytesIO(data))
            record = {'archive': source.name, 'url': 'https://example.test/libraries',
                      'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                      'libraries': {'libssl.3.dylib': 'lib/libssl.3.dylib'}, 'notices': {'ssl-LICENSE': 'LICENSE'}}
            (root / 'sources.lock.json').write_text(json.dumps({'launcher_native_libraries': [record]}))
            with patch.object(packaging, 'ROOT', root):
                libraries = packaging.package_python_libraries(root / 'backend')
                self.assertEqual(libraries['libssl.3.dylib'].read_bytes(), b'library')
                self.assertEqual((root / 'backend/licenses/ssl-LICENSE').read_bytes(), b'notice')
                source.write_bytes(b'changed archive')
                with self.assertRaisesRegex(RuntimeError, 'pinned launcher library archive'):
                    packaging.package_python_libraries(root / 'other')
                self.assertFalse((root / 'other').exists())

    def test_only_gated_game_runtime_can_use_game_minimum(self):
        root = Path('/candidate/backend')
        for relative in ('python/Python', 'artifacts/libBlockintoshMetal.dylib',
                         'upstream/xodus/target/release/xodus-cli', 'runtime/downloads/other/renderer'):
            self.assertEqual(packaging.minimum_os_for(root / relative, root, '15.0', '26.4'), '15.0')
        self.assertEqual(packaging.minimum_os_for(root / 'runtime/downloads/gptk-4.0-3/external/renderer',
                                                 root, '15.0', '26.4'), '26.4')
        self.assertEqual(packaging.minimum_os_for(root / 'runtime/wine/bin/wine', root, '15.0', '26.4'), '26.4')

    def test_bundle_links_must_remain_internal_and_resolve(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / 'payload'; folder.mkdir()
            (folder / 'file').write_text('runtime')
            link = folder / 'alias'; link.symlink_to('file')
            packaging.validate_links(folder)
            link.unlink(); link.symlink_to('../outside')
            with self.assertRaises(RuntimeError): packaging.validate_links(folder)

    def test_packaged_paths_are_local_and_player_data_is_writable_outside_app(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            backend = root / 'Moved App.app/Contents/Resources/backend'
            (backend / 'scripts').mkdir(parents=True)
            (backend / 'bundle.json').write_text('{}')
            shutil.copy2(ROOT / 'scripts/launcher_paths.py', backend / 'scripts/launcher_paths.py')
            code = 'import json,launcher_paths as p; print(json.dumps([str(p.RUNTIME_ROOT),str(p.default_prefix("mcsoda-x64")),str(p.ARTIFACTS),str(p.engine_root("mcsoda-x64"))]))'
            environment = dict(os.environ, BOM_DATA_DIR=str(root / 'player-data'), PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([sys.executable, '-B', '-c', code], cwd=backend / 'scripts',
                                    env=environment, check=True, capture_output=True, text=True)
            paths = json.loads(result.stdout)
            self.assertEqual(paths, [str(backend.resolve() / 'runtime'),
                                    str(root.resolve() / 'player-data/default/prefixes/mcsoda-x64'),
                                    str(root.resolve() / 'player-data'), str(backend.resolve() / 'runtime/wine')])
            (backend / 'bundle.json').unlink()
            damaged = subprocess.run([sys.executable, '-B', '-c', code], cwd=backend / 'scripts',
                                     env=environment, capture_output=True, text=True)
            self.assertNotEqual(damaged.returncode, 0)
            self.assertIn('Reinstall Blockintosh', damaged.stderr)

    def test_runtime_inputs_reject_changed_or_missing_components(self):
        import hashlib
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wine = root / 'engines' / ENGINE_VERSION / 'bin/wine'
            graphics = root / 'downloads/gptk-4.0-3/external/libd3dshared.dylib'
            wine.parent.mkdir(parents=True); graphics.parent.mkdir(parents=True)
            wine.write_bytes(b'wine'); graphics.write_bytes(b'graphics')
            lock = {ENGINE_LOCK: {'input_sha256': {'bin/wine': hashlib.sha256(b'wine').hexdigest()}},
                    'gptk_4_beta_3': {'sha256': {'external/libd3dshared.dylib': hashlib.sha256(b'graphics').hexdigest()}}}
            packaging.verify_runtime_inputs(root, lock)
            graphics.write_bytes(b'wrong renderer')
            with self.assertRaisesRegex(RuntimeError, 'Pinned runtime input'):
                packaging.verify_runtime_inputs(root, lock)
            graphics.write_bytes(b'graphics'); wine.unlink()
            with self.assertRaisesRegex(RuntimeError, 'Pinned runtime input'):
                packaging.verify_runtime_inputs(root, lock)

    def test_release_channel_is_explicit_and_news_matches_beta(self):
        release = json.loads((ROOT / 'release.json').read_text())
        news = json.loads((ROOT / 'news/launcher.json').read_text())
        self.assertIn(release['channel'], ('release', 'beta', 'development'))
        self.assertIn(release['version'] + '-' + release['channel'], news['summary'])

    def test_runtime_tree_pin_covers_non_core_files_and_links(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'module.dll').write_bytes(b'original')
            (root / 'alias').symlink_to('module.dll')
            digest = packaging.runtime_tree_sha256(root)
            (root / 'module.dll').write_bytes(b'replaced')
            self.assertNotEqual(packaging.runtime_tree_sha256(root), digest)
            (root / 'module.dll').write_bytes(b'original')
            (root / 'alias').unlink(); (root / 'alias').symlink_to('other.dll')
            self.assertNotEqual(packaging.runtime_tree_sha256(root), digest)


if __name__ == '__main__':
    unittest.main()
