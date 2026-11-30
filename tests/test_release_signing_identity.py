import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import release_signing_identity as picker  # noqa: E402

LISTED = '054E63C66B0A46EDCA4CF3A93C8AA230E41A5DF5'
OTHER = '6BEE662F5A51B58DE50576568455903BCBECB183'
LISTING = (f'  1) {OTHER} "Developer ID Application: Example Person (TEAM123456)"\n'
           f'  2) {LISTED} "Developer ID Application: Example Person (TEAM123456)"\n'
           '  3) 1111111111111111111111111111111111111111 "Apple Development: Example Person (OTHERTEAM1)"\n'
           '     3 valid identities found\n')


class ReleaseSigningIdentityTests(unittest.TestCase):
    def test_lists_only_the_teams_developer_ids(self):
        self.assertEqual(picker.developer_ids(LISTING, 'TEAM123456'), [OTHER, LISTED])

    def test_chooses_the_certificate_the_profile_lists(self):
        self.assertEqual(picker.choose(picker.developer_ids(LISTING, 'TEAM123456'), {LISTED}), LISTED)

    def test_no_choice_when_the_profile_lists_none_of_them(self):
        self.assertIsNone(picker.choose([OTHER], {LISTED}))


if __name__ == '__main__':
    unittest.main()
