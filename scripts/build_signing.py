"""Stable code signatures for the launcher's Keychain clients.

macOS records which code may read a Keychain item by that code's designated
requirement. An ad-hoc signature's requirement is its cdhash, which changes on
every build, so each update made macOS ask again before xodus-cli (Store
credentials) or BedrockCredentials (Xbox credentials) could read what they had
saved. A Developer ID signature's requirement is its identifier plus team, which
survives rebuilds: after one final "Always Allow", later updates stay silent.

Only these two executables use Keychain. The launcher bundle keeps its existing
signature so Sparkle's update validation is unchanged.
"""
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path

# Fixed identifiers: changing one of these re-triggers the Keychain prompt.
KEYCHAIN_CLIENTS = {
    'xodus-cli': 'dev.bedrockonmacos.xodus',
    'BedrockCredentials': 'dev.bedrockonmacos.credentials',
}
_DEVELOPER_ID = re.compile(r'^\s*\d+\) ([0-9A-F]{40}) "Developer ID Application: [^"]+"', re.M)


def parse_identities(output):
    """SHA-1 hashes of valid Developer ID Application identities in `security find-identity` output."""
    return _DEVELOPER_ID.findall(output)


@lru_cache(maxsize=None)
def identity():
    """BOM_CODESIGN_IDENTITY, else this Mac's Developer ID Application identity, else ad-hoc ('-')."""
    configured = os.environ.get('BOM_CODESIGN_IDENTITY')
    if configured:
        return configured
    listing = subprocess.run(['/usr/bin/security', 'find-identity', '-v', '-p', 'codesigning'],
                             capture_output=True, text=True).stdout
    found = parse_identities(listing)
    return found[0] if found else '-'


def designated_requirement(path):
    result = subprocess.run(['/usr/bin/codesign', '-d', '-r-', str(path)], capture_output=True, text=True, check=True)
    lines = [line for line in (result.stdout + result.stderr).splitlines() if line.startswith('designated =>')]
    return lines[0].removeprefix('designated =>').strip() if lines else ''


def is_stable(path):
    """True when the requirement names an identity rather than one build's hash."""
    requirement = designated_requirement(path)
    return bool(requirement) and 'cdhash' not in requirement


def sign_keychain_client(path, *, require_stable=False):
    """Sign xodus-cli or BedrockCredentials with its fixed identifier and the stable identity."""
    path = Path(path)
    identifier = KEYCHAIN_CLIENTS[path.name]
    signer = identity()
    if signer == '-':
        if require_stable:
            raise RuntimeError('Release builds need a Developer ID Application identity (or BOM_CODESIGN_IDENTITY) '
                               'so Keychain access survives updates; only an ad-hoc signature is available.')
        print('warning: ad-hoc signing ' + path.name + '; macOS will ask for Keychain access again after this build.',
              flush=True)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', signer, '--identifier', identifier, str(path)],
                   check=True, capture_output=True, text=True)
    if require_stable and not is_stable(path):
        raise RuntimeError(path.name + ' still has a build-specific (cdhash) Keychain identity.')
    return identifier
