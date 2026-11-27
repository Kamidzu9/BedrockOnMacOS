#!/usr/bin/env python3
"""Sparkle delta updates for a public release, so installed copies download only what changed.

Run after the new release app is built, zipped and signed, before anything is published:

    python3 scripts/release_deltas.py --new-app artifacts/release-0681/Blockintosh.app \
        --old-app artifacts/release-0680b/Blockintosh.app --old-app artifacts/release-0679/Blockintosh.app \
        --publish artifacts/release-0681/publish --stem Blockintosh-0.6.7-build81 \
        --download-url-prefix https://github.com/multision/blockintosh-releases/releases/download/v0.6.7-beta.81/

For every old app (the exact release apps players have installed) this:
- creates `<stem>-from<old build>.delta` with Sparkle's BinaryDelta, in a format the old app's own Sparkle reads;
- applies it to a copy of the old app and requires the result to match the new app file for file, and to pass
  codesign verification;
- signs it with `sign_update --account blockintosh-releases` and verifies that signature with OpenSSL against
  the old app's SUPublicEDKey, the key that copy will check it with;
- writes `deltas.xml`, the `<sparkle:deltas>` block that goes inside the release's `<item>` in the appcast, and
  adds each delta to SHA256SUMS.txt.

Upload the .delta files to the GitHub release next to the zip and download them back to verify, as with the zip.
A player whose installed app is not byte-identical to one of these old apps (another build, or a changed bundle)
gets the full zip: Sparkle checks the installed app before it applies a delta and falls back to the full update.
"""
import argparse
import base64
import hashlib
from pathlib import Path
import plistlib
import re
import subprocess
import tempfile
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parent.parent
SPARKLE_BIN = ROOT / 'native/BedrockOnMacOS/.build/artifacts/sparkle/Sparkle/bin'
ACCOUNT = 'blockintosh-releases'


def info(app):
    return plistlib.loads((Path(app) / 'Contents/Info.plist').read_bytes())


def sparkle_version(app):
    """The Sparkle framework version bundled in an app, as a tuple; (0,) when it has none."""
    plist = Path(app) / 'Contents/Frameworks/Sparkle.framework/Resources/Info.plist'
    if not plist.is_file():
        return (0,)
    text = plistlib.loads(plist.read_bytes()).get('CFBundleShortVersionString', '0')
    return tuple(int(part) for part in re.findall(r'\d+', text)) or (0,)


def delta_format(old_sparkle):
    """The newest delta format the old app's Sparkle can apply.

    The shipped launcher bundles Sparkle 2.9.6, which reads format 4 (BinaryDelta's default in these tools).
    Format 3 dates from Sparkle 2.1 and format 2 from Sparkle 1; older bundles get the format they can read.
    """
    if old_sparkle >= (2, 9, 6):
        return 4
    if old_sparkle >= (2, 1):
        return 3
    if old_sparkle >= (1,):
        return 2
    raise SystemExit('The old app has no Sparkle framework, so it cannot apply a delta update.')


def same_tree(a, b):
    result = subprocess.run(['/usr/bin/diff', '-rq', '--no-dereference', str(a), str(b)],
                            capture_output=True, text=True)
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def sign(sparkle_bin, path, key_file=None):
    """sign_update's edSignature and length for a file, with the login keychain's key or an exported key file."""
    key = ['--ed-key-file', str(key_file)] if key_file else ['--account', ACCOUNT]
    line = subprocess.run([str(sparkle_bin / 'sign_update'), *key, str(path)],
                          check=True, capture_output=True, text=True).stdout
    signature = re.search(r'sparkle:edSignature="([^"]+)"', line).group(1)
    length = int(re.search(r'length="(\d+)"', line).group(1))
    if length != path.stat().st_size:
        raise SystemExit(f'sign_update reported {length} bytes for {path.name}, which has {path.stat().st_size}.')
    return signature, length


def verify_signature(path, signature, public_key):
    # The bundled release Python already includes cryptography. Do not depend
    # on a Homebrew OpenSSL installation or macOS's older LibreSSL executable.
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key, validate=True))
        key.verify(base64.b64decode(signature, validate=True), Path(path).read_bytes())
    except (InvalidSignature, ValueError) as error:
        raise SystemExit(f'{Path(path).name}: the signature does not verify with the old app\'s SUPublicEDKey.') from error


def enclosure(url, old_build, length, signature):
    return (f'        <enclosure url={quoteattr(url)} sparkle:deltaFrom={quoteattr(old_build)} '
            f'length="{length}" type="application/octet-stream" sparkle:edSignature={quoteattr(signature)} />')


def deltas_block(enclosures):
    return '      <sparkle:deltas>\n' + '\n'.join(enclosures) + '\n      </sparkle:deltas>\n'


def build_delta(sparkle_bin, old_app, new_app, delta):
    old_sparkle = sparkle_version(old_app)
    version = delta_format(old_sparkle)
    delta.unlink(missing_ok=True)
    subprocess.run([str(sparkle_bin / 'BinaryDelta'), 'create', '--version', str(version),
                    str(old_app), str(new_app), str(delta)], check=True, capture_output=True)
    with tempfile.TemporaryDirectory(dir=delta.parent) as folder:
        patched = Path(folder) / new_app.name
        subprocess.run([str(sparkle_bin / 'BinaryDelta'), 'apply', str(old_app), str(patched), str(delta)],
                       check=True, capture_output=True)
        same, differences = same_tree(patched, new_app)
        if not same:
            raise SystemExit(f'{delta.name} does not reproduce the new app:\n{differences}')
        subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(patched)], check=True)
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--new-app', type=Path, required=True, help='The release app being published')
    parser.add_argument('--old-app', type=Path, action='append', required=True,
                        help='A previously published release app to update from (repeat for each)')
    parser.add_argument('--publish', type=Path, required=True, help='The release publish folder (zip, SHA256SUMS.txt)')
    parser.add_argument('--stem', required=True, help='The release archive name without .zip')
    parser.add_argument('--download-url-prefix', required=True, help='The GitHub release download URL, ending in /')
    parser.add_argument('--sparkle-bin', type=Path, default=SPARKLE_BIN)
    parser.add_argument('--ed-key-file', type=Path, help='Exported Sparkle private key (release CI) instead of the keychain')
    parser.add_argument('--append', action='store_true',
                        help='Keep the deltas already in deltas.xml and SHA256SUMS.txt (one old app per run)')
    args = parser.parse_args()

    new_app = args.new_app.resolve()
    new_info = info(new_app)
    new_build = str(new_info['CFBundleVersion'])
    if not args.download_url_prefix.endswith('/'):
        raise SystemExit('--download-url-prefix must end in /')
    args.publish.mkdir(parents=True, exist_ok=True)

    enclosures, sums = [], []
    for old_app in args.old_app:
        old_app = old_app.resolve()
        old_info = info(old_app)
        old_build = str(old_info['CFBundleVersion'])
        if old_info.get('CFBundleIdentifier') != new_info.get('CFBundleIdentifier'):
            raise SystemExit(f'{old_app} is a different app.')
        if old_build == new_build:
            raise SystemExit(f'{old_app} is already build {new_build}.')
        public_key = old_info.get('SUPublicEDKey')
        if not public_key:
            raise SystemExit(f'{old_app} has no SUPublicEDKey, so it cannot verify a signed delta.')
        delta = args.publish / f'{args.stem}-from{old_build}.delta'
        version = build_delta(args.sparkle_bin, old_app, new_app, delta)
        signature, length = sign(args.sparkle_bin, delta, args.ed_key_file)
        verify_signature(delta, signature, public_key)
        enclosures.append(enclosure(args.download_url_prefix + delta.name, old_build, length, signature))
        sums.append(f'{hashlib.sha256(delta.read_bytes()).hexdigest()}  {delta.name}\n')
        print(f'{delta.name}: {length} bytes, format {version}, reproduces build {new_build} from {old_build}, '
              'signature verified')

    block = args.publish / 'deltas.xml'
    if args.append and block.is_file():
        enclosures = [line for line in block.read_text().splitlines() if '<enclosure ' in line] + enclosures
    block.write_text(deltas_block(enclosures))
    checksums = args.publish / 'SHA256SUMS.txt'
    kept = [line for line in (checksums.read_text().splitlines(keepends=True) if checksums.is_file() else [])
            if args.append or not line.rstrip().endswith('.delta')]
    checksums.write_text(''.join(kept) + ''.join(sums))
    print(args.publish / 'deltas.xml')


if __name__ == '__main__':
    main()
