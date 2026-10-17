import errno
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_requirements as requirements


class RequirementsTests(unittest.TestCase):
    def setUp(self):
        for name, result in [('system', 'Darwin'), ('machine', 'arm64')]:
            scope = patch.object(requirements.platform, name, return_value=result)
            scope.start(); self.addCleanup(scope.stop)

    def test_missing_rosetta_has_install_instructions_without_installing_it(self):
        with patch.object(requirements.subprocess, 'run', return_value=SimpleNamespace(returncode=1)) as run:
            with self.assertRaisesRegex(RuntimeError, 'softwareupdate --install-rosetta'):
                requirements.require_rosetta()
        self.assertEqual(run.call_args.args[0], ['/usr/bin/arch', '-x86_64', '/usr/bin/true'])

    def test_rosetta_execution_probe_succeeds(self):
        with patch.object(requirements.subprocess, 'run', return_value=SimpleNamespace(returncode=0)):
            requirements.require_rosetta()

    def test_bad_cpu_error_and_timeout_are_actionable(self):
        for error, message in [(OSError(86, 'Bad CPU type'), 'Rosetta 2 is required'),
                               (subprocess.TimeoutExpired('arch', 10), 'check timed out')]:
            with patch.object(requirements.subprocess, 'run', side_effect=error):
                with self.assertRaisesRegex(RuntimeError, message):
                    requirements.require_rosetta()
        self.assertIn('Rosetta 2', requirements.runtime_os_error(OSError(86, 'Bad CPU type')))
        self.assertIn('Permission denied', requirements.runtime_os_error(OSError(errno.EACCES, 'Permission denied')))

    def test_intel_or_translated_python_does_not_require_another_probe(self):
        with patch.object(requirements.platform, 'machine', return_value='x86_64'), \
                patch.object(requirements.subprocess, 'run') as run:
            requirements.require_rosetta()
        run.assert_not_called()
