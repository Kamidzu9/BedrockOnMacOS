#!/usr/bin/env python3
"""Print the Developer ID identity release CI signs with: one of the team's in the keychain whose certificate
Blockintosh Wine's provisioning profile lists. macOS kills a FEX game host signed with any other certificate of
the same team, so a release without it would ship hosts that don't run. Exits with an error naming the
certificates (by SHA-1 prefix) when the keychain has none the profile lists.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_signing import profile_certificates  # noqa: E402


def developer_ids(listing, team):
    """SHA-1s of the "Developer ID Application: … (team)" identities in `security find-identity -v` output."""
    pattern = r'\) ([0-9A-F]{40}) "Developer ID Application: [^"]*\(' + re.escape(team) + r'\)"'
    return re.findall(pattern, listing)


def choose(found, allowed):
    """The first identity the profile lists, or None."""
    return next((signer for signer in found if signer in allowed), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--keychain', required=True)
    parser.add_argument('--profile', required=True, type=Path)
    parser.add_argument('--team', required=True)
    args = parser.parse_args()
    listing = subprocess.run(['/usr/bin/security', 'find-identity', '-v', '-p', 'codesigning', args.keychain],
                             check=True, capture_output=True, text=True).stdout
    found = developer_ids(listing, args.team)
    allowed = profile_certificates(args.profile)
    signer = choose(found, allowed)
    if not signer:
        raise SystemExit('The Developer ID certificate in MACOS_CERTIFICATE_P12 ('
                         + (', '.join(s[:8] for s in found) or 'none for this team')
                         + ') is not one Blockintosh Wine\'s provisioning profile lists ('
                         + ', '.join(sorted(a[:8] for a in allowed))
                         + '), so the FEX game hosts could not run. Export the listed certificate with its private '
                           'key as a .p12 and update the MACOS_CERTIFICATE_P12 and MACOS_CERTIFICATE_PASSWORD secrets.')
    print(signer)


if __name__ == '__main__':
    main()
