"""Only the matching tag on main, or a manual publish from main, may publish a release."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_release_trigger import decide

RELEASE = {'version': '0.7.0', 'channel': 'beta', 'build': '84'}
TAG = 'refs/tags/v0.7.0-beta.84'


class TriggerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.previous = os.getcwd()
        os.chdir(self.folder.name)

        def git(*args):
            return subprocess.run(['git', *args], check=True, capture_output=True, text=True).stdout.strip()
        git('init', '-q', '-b', 'main')
        git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'main')
        self.main = git('rev-parse', 'HEAD')
        git('checkout', '-q', '-b', 'side')
        git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'side')
        self.side = git('rev-parse', 'HEAD')

    def tearDown(self):
        os.chdir(self.previous)
        self.folder.cleanup()

    def decide(self, event, ref, commit, publish=''):
        return decide(event, ref, commit, publish, RELEASE, main_ref='main')

    def test_matching_tag_on_main_publishes(self):
        self.assertTrue(self.decide('push', TAG, self.main))

    def test_tag_that_does_not_match_release_json_is_refused(self):
        for ref in ('refs/tags/v0.7.0-beta.85', 'refs/tags/v0.7.0', 'refs/tags/v0.6.9-beta.84'):
            with self.assertRaisesRegex(SystemExit, 'does not match release.json'):
                self.decide('push', ref, self.main)

    def test_matching_tag_off_main_is_refused(self):
        with self.assertRaisesRegex(SystemExit, 'not on main'):
            self.decide('push', TAG, self.side)

    def test_branch_push_is_refused(self):
        with self.assertRaisesRegex(SystemExit, 'Only a tag push'):
            self.decide('push', 'refs/heads/main', self.main)

    def test_manual_run_stages_by_default(self):
        for ref, commit in (('refs/heads/main', self.main), ('refs/heads/side', self.side)):
            for publish in ('', 'false'):
                self.assertFalse(self.decide('workflow_dispatch', ref, commit, publish))

    def test_manual_publish_only_from_main(self):
        self.assertTrue(self.decide('workflow_dispatch', 'refs/heads/main', self.main, 'true'))
        with self.assertRaisesRegex(SystemExit, 'only from main'):
            self.decide('workflow_dispatch', 'refs/heads/side', self.side, 'true')


if __name__ == '__main__':
    unittest.main()
