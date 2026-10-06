import io
from pathlib import Path
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_runtime_compat as compat


class CompatibilityTests(unittest.TestCase):
    def test_default_mismatch_is_error_even_if_game_exits_zero(self):
        with patch.object(compat, 'attempt', return_value=(0, (10002, 7850, 7849))) as attempt:
            with self.assertRaisesRegex(RuntimeError, 'Gaming Services 7850'):
                compat.launch(['game'], {'BOM_GDK_PREVIEW_SERVICES':'9999'}, preview=True, allow_retry=False)
        self.assertNotIn('BOM_GDK_PREVIEW_SERVICES', attempt.call_args.args[1])

    def test_opted_in_preview_retries_exact_observed_revision_once(self):
        calls=[]
        def attempt(command,env):
            calls.append(dict(env))
            return (0,(10002,7850,7849)) if len(calls)==1 else (0,None)
        with patch.object(compat,'attempt',side_effect=attempt),redirect_stdout(io.StringIO()):
            compat.launch(['game'],{'KEEP':'yes'},preview=True,allow_retry=True)
        self.assertEqual(len(calls),2);self.assertNotIn('BOM_GDK_PREVIEW_SERVICES',calls[0])
        self.assertEqual(calls[1]['BOM_GDK_PREVIEW_SERVICES'],'7850');self.assertEqual(calls[1]['KEEP'],'yes')

    def test_release_and_new_gdk_interfaces_never_retry(self):
        for preview,revision in ((False,(10002,7850,7849)),(True,(10003,7850,7849))):
            with patch.object(compat,'attempt',return_value=(0,revision)) as attempt:
                with self.assertRaises(RuntimeError):compat.launch(['game'],{},preview=preview,allow_retry=True)
                self.assertEqual(attempt.call_count,1)

    def test_retry_failure_does_not_loop(self):
        with patch.object(compat,'attempt',return_value=(0,(10002,7850,7849))) as attempt,redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):compat.launch(['game'],{},preview=True,allow_retry=True)
            self.assertEqual(attempt.call_count,2)

    def test_watched_runtime_line_is_forwarded_and_detected(self):
        class Child:
            stdout=iter(['0024:err:bomruntime:GDKC_InitAPI BOM_RUNTIME_VERSION_MISMATCH gdk=10002 services=7850 maximum=7849\n'])
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def wait(self):return 0
        with patch.object(compat.subprocess,'Popen',return_value=Child()),redirect_stdout(io.StringIO()) as output:
            self.assertEqual(compat.attempt(['game'],{}),(0,(10002,7850,7849)))
        self.assertIn('BOM_RUNTIME_VERSION_MISMATCH',output.getvalue())

    def test_optional_mismatch_after_initialization_does_not_restart_session(self):
        class Child:
            stdout=iter(['BOM_RUNTIME_INITIALIZED gdk=10002 services=7849\n',
                         'BOM_RUNTIME_VERSION_MISMATCH gdk=10002 services=7850 maximum=7849\n'])
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def wait(self):return 0
        with patch.object(compat.subprocess,'Popen',return_value=Child()),redirect_stdout(io.StringIO()):
            self.assertEqual(compat.attempt(['game'],{}),(0,None))

    def test_presence_starts_only_when_main_image_is_staged(self):
        from unittest.mock import Mock
        class Child:
            stdout=iter(['Preparing Xbox credentials\n','Licensed main image staged on verified RAM disk.\n'])
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def wait(self):return 0
        started=Mock()
        with patch.object(compat.subprocess,'Popen',return_value=Child()),redirect_stdout(io.StringIO()):
            compat.attempt(['game'],{},started)
        started.assert_called_once_with()
