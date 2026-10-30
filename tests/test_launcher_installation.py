"""Reject incomplete inventories before launching, without network or credentials."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import launcher_installation as installation


class InstallationTests(unittest.TestCase):
    def test_incomplete_download_names_missing_files_without_guessing_sign_in(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'AppxManifest.xml').write_text('<Package/>')
            reason = installation.download_problem(root)
            self.assertIn('Minecraft.Windows.exe', reason)
            self.assertIn('.xodus-streaming.msixvc', reason)
            self.assertNotIn('AppxManifest.xml', reason)
            self.assertNotIn('sign-in', reason)

    def result(self, code=0, **report):
        return subprocess.CompletedProcess([], code, json.dumps(report), '')

    def test_complete_inventory_uses_offline_verifier(self):
        report = {'checkedFiles': 12000, 'incompleteFiles': []}
        with patch.object(installation.subprocess, 'run', return_value=self.result(**report)) as run:
            self.assertEqual(installation.verify('/tmp/game'), report)
        self.assertEqual(run.call_args.args[0][1], 'verify-install')
        self.assertEqual(run.call_args.kwargs['timeout'], 60)

    def test_missing_font_or_truncated_save_independent_game_asset_blocks_launch(self):
        for file in ('data/resource_packs/vanilla/__brarchive/font/smooth.brarchive', 'data/renderer/materials/ui.material.bin'):
            with self.subTest(file=file), patch.object(installation.subprocess, 'run',
                    return_value=self.result(1, checkedFiles=12000, incompleteFiles=[file])):
                with self.assertRaisesRegex(RuntimeError, 'missing or incomplete'):
                    installation.verify('/tmp/game')

    def test_bad_or_empty_inventory_never_counts_as_verified(self):
        for report in ({}, {'checkedFiles': 0, 'incompleteFiles': []},
                       {'checkedFiles': True, 'incompleteFiles': []},
                       {'checkedFiles': 1, 'incompleteFiles': 'bad'}):
            with self.subTest(report=report), patch.object(installation.subprocess, 'run', return_value=self.result(**report)):
                with self.assertRaisesRegex(RuntimeError, 'verification failed'):
                    installation.verify('/tmp/game')

    def test_missing_verifier_timeout_and_old_cli_fail_closed(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired([], 60)):
            with patch.object(installation.subprocess, 'run', side_effect=error):
                with self.assertRaises(RuntimeError): installation.verify('/tmp/game')
        with patch.object(installation.subprocess, 'run', return_value=subprocess.CompletedProcess([], 2, '', 'unknown command')):
            with self.assertRaises(RuntimeError): installation.verify('/tmp/game')
