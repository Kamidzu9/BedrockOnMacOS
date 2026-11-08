"""The runtime installer layout must be accepted by production packaging."""
from pathlib import Path
import plistlib, shutil, subprocess, sys, tempfile, unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import build_runtime
from build_runtime import install_runtime_app, stage_fex_runtime, stage_signed_fex_hosts

class RuntimeAppPackagingTests(unittest.TestCase):
    def test_installed_bundle_and_relative_links_stage_as_a_self_contained_runtime(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve(); app=root/'input/Blockintosh Wine.app'; contents=app/'Contents'
            for name in ('bin','lib','share','libexec','Resources'):
                (contents/name).mkdir(parents=True,exist_ok=True)
            (contents/'bin/wine').write_text('fixture')
            (contents/'Resources/.blockintosh-runtime.json').write_text('{}')
            source=root/'installed'; install_runtime_app(app,source)
            destination=root/'packaged'; stage_fex_runtime(source,destination)
            self.assertEqual((destination/'bin/wine').read_text(),'fixture')
            self.assertTrue((destination/'bin').resolve().is_relative_to(destination))
            (source/'unexpected.txt').write_text('must not ship')
            with self.assertRaisesRegex(RuntimeError,'files outside its app'):
                stage_fex_runtime(source,root/'rejected')
            self.assertFalse((root/'rejected').exists())

    def test_signed_hosts_keep_their_entitlement_resources_and_runtime_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            source, destination, runtime = root / 'inputs', root / 'backend/artifacts', root / 'backend/runtime/fex'
            runtime.mkdir(parents=True)
            for name in build_runtime.FEX_HOSTS:
                contents = source / name / 'Contents'
                (contents / 'Resources').mkdir(parents=True)
                (contents / 'embedded.provisionprofile').write_bytes(b'signed release profile')
                base = '../../../runtime/engines/pinned-fex/'
                (contents / 'Resources/WineRuntime.plist').write_bytes(plistlib.dumps({
                    'wine': base + 'bin/wine', 'ntdll': base + 'lib/wine/aarch64-unix/ntdll.so'}))
            entitled = True
            def run(command, **kwargs):
                if command[0] == '/bin/cp':
                    shutil.copytree(command[-2], command[-1], symlinks=True)
                output = plistlib.dumps({'com.apple.developer.cross-architecture-support': entitled})
                return subprocess.CompletedProcess(command, 0, stdout=output)
            with patch.object(build_runtime.subprocess, 'run', side_effect=run):
                stage_signed_fex_hosts(source, destination, runtime, 'pinned-fex')
                self.assertEqual((destination / 'runtime/engines/pinned-fex').resolve(), runtime)
                for name in build_runtime.FEX_HOSTS:
                    for relative in ('Contents/embedded.provisionprofile', 'Contents/Resources/WineRuntime.plist'):
                        self.assertEqual((source / name / relative).read_bytes(), (destination / name / relative).read_bytes())
                entitled = False
                rejected = root / 'rejected'
                with self.assertRaisesRegex(RuntimeError, 'cross-architecture entitlement'):
                    stage_signed_fex_hosts(source, rejected, runtime, 'pinned-fex')
                self.assertFalse(rejected.exists())
