#!/usr/bin/env python3
"""Create signed Sparkle updates for local testing or public release hosting."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import shutil
import subprocess
import urllib.request

TOOLS_VERSION = '2.9.6'
TOOLS_SHA256 = '52bf9e88cdd972fc0c81501377a880e90d47031bd8ca5462488f843e2609e192'
TOOLS_URL = f'https://github.com/sparkle-project/Sparkle/releases/download/{TOOLS_VERSION}/Sparkle-{TOOLS_VERSION}.tar.xz'
ROOT = Path(__file__).resolve().parent.parent
SPARKLE = ROOT / 'artifacts/sparkle'
FEED = SPARKLE / 'feed'
PUBLIC_KEY = SPARKLE / 'public-key.txt'


def tools() -> Path:
    """Return the checksum-pinned Sparkle tool directory, downloading it once."""
    binaries = SPARKLE / 'tools' / TOOLS_VERSION / 'bin'
    if binaries.is_dir():
        return binaries
    archive = SPARKLE / 'download' / TOOLS_URL.rsplit('/', 1)[1]
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.is_file():
        urllib.request.urlretrieve(TOOLS_URL, archive)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if digest != TOOLS_SHA256:
        raise RuntimeError(f'Sparkle tools checksum mismatch: {digest}')
    staging = binaries.parent.with_name(TOOLS_VERSION + '.incoming')
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    subprocess.run(['/usr/bin/tar', '-xf', str(archive), '-C', str(staging)], check=True)
    staging.rename(binaries.parent)
    return binaries


STYLE = """body { font: -apple-system-body, system-ui, sans-serif; margin: 0 ; color: #1d1d1f; }
h1 { font-size: 1.1em; margin: 0 0 0.2em; }
h2 { font-size: 1em; margin: 1em 0 0.3em; }
p.summary { color: #6e6e73; margin: 0 0 0.8em; }
ul { margin: 0; padding-left: 1.2em; }
li { margin-bottom: 0.4em; }
@media (prefers-color-scheme: dark) {
  body { color: #f5f5f7; }
  p.summary { color: #a1a1a6; }
}"""


def release_notes() -> str:
    """Render the launcher's own news entry as the update's release notes."""
    news = json.loads((ROOT / 'news/launcher.json').read_text())
    body = [f"<h1>{html.escape(news['title'])}</h1>",
            f"<p class=\"summary\">{html.escape(news['summary'])}</p>"]
    bullets: list[str] = []
    for block in news['blocks']:
        text = html.escape(block['text'])
        if block['kind'] == 'bullet':
            bullets.append(f'<li>{text}</li>')
            continue
        if bullets:
            body.append('<ul>' + ''.join(bullets) + '</ul>')
            bullets = []
        tag = 'h2' if block['kind'] == 'heading' else 'p'
        body.append(f'<{tag}>{text}</{tag}>')
    if bullets:
        body.append('<ul>' + ''.join(bullets) + '</ul>')
    return ('<!DOCTYPE html>\n<html><head><meta charset="utf-8">\n<style>' + STYLE
            + '</style></head>\n<body>\n' + '\n'.join(body) + '\n</body></html>\n')


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--keys', action='store_true', help='Create the signing keypair (private key goes to the login keychain)')
parser.add_argument('--app', type=Path, default=ROOT / 'artifacts/Blockintosh-Beta.app', help='App bundle to publish as an update')
parser.add_argument('--download-url-prefix', default='http://127.0.0.1:8585/')
parser.add_argument('--release-notes-url-prefix', help='Host HTML/JSON notes separately from update archives')
parser.add_argument('--serve', action='store_true', help='Serve the feed on port 8585 until interrupted')
args = parser.parse_args()
binaries = tools()

if args.keys:
    if PUBLIC_KEY.is_file():
        raise SystemExit(f'A keypair is already recorded at {PUBLIC_KEY}; delete it only if you can discard every signed update.')
    # The first run stores the private key in the login keychain; -p then prints the bare public key.
    subprocess.run([str(binaries / 'generate_keys')], check=True)
    generated = subprocess.run([str(binaries / 'generate_keys'), '-p'], check=True, capture_output=True, text=True).stdout.strip()
    PUBLIC_KEY.write_text(generated + '\n')
    print(PUBLIC_KEY)
    raise SystemExit(0)

if not PUBLIC_KEY.is_file():
    raise SystemExit('Run with --keys first, then rebuild the app so it carries SUPublicEDKey.')
app = args.app.resolve()
if not (app / 'Contents/Info.plist').is_file():
    raise SystemExit(f'{app} is not an app bundle.')
FEED.mkdir(parents=True, exist_ok=True)
archive = FEED / (app.stem + '.zip')
archive.unlink(missing_ok=True)
subprocess.run(['/usr/bin/ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', str(app), str(archive)], check=True)
# generate_appcast inlines the .html file that matches the archive name.
archive.with_suffix('.html').write_text(release_notes())
# The launcher renders this copy natively; the HTML is for any standard Sparkle UI.
shutil.copy2(ROOT / 'news/launcher.json', archive.with_suffix('.json'))
command = [str(binaries / 'generate_appcast'), '--download-url-prefix', args.download_url_prefix]
if args.release_notes_url_prefix:
    command += ['--release-notes-url-prefix', args.release_notes_url_prefix]
subprocess.run([*command, str(FEED)], check=True)
print(FEED / 'appcast.xml')
if args.serve:
    subprocess.run(['/usr/bin/python3', '-m', 'http.server', '8585', '--bind', '127.0.0.1', '-d', str(FEED)])
