#!/usr/bin/env python3
"""Compile the experiment's launcher UI using an existing packaged Sparkle framework."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-app', type=Path, required=True)
    parser.add_argument('--sdk', default='macosx26.5')
    args = parser.parse_args()
    frameworks = args.base_app.resolve() / 'Contents/Frameworks'
    if not (frameworks / 'Sparkle.framework/Modules/module.modulemap').is_file():
        parser.error('The base app must include the packaged Sparkle framework.')
    sdk = subprocess.check_output(['xcrun', '--sdk', args.sdk, '--show-sdk-path'], text=True).strip()
    output = ROOT / 'artifacts/unified-auth'; output.mkdir(parents=True, exist_ok=True)
    files = sorted((ROOT / 'native/BedrockOnMacOS/Sources/BedrockOnMacOS').glob('*.swift'))
    inputs = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    command = ['xcrun', 'swiftc', '-parse-as-library', '-swift-version', '5', '-O', '-module-name', 'BedrockOnMacOS',
               '-target', 'arm64-apple-macos' + json.loads((ROOT / 'release.json').read_text())['minimumMacOS'], '-sdk', sdk, '-module-cache-path', str(output / 'swift-cache'),
               '-F', str(frameworks), '-Xlinker', '-rpath', '-Xlinker', '@executable_path/../Frameworks',
               *map(str, files), '-o', str(output / 'BedrockOnMacOS')]
    subprocess.run(command, check=True)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--identifier', 'dev.blockintosh.unified-auth-test',
                    str(output / 'BedrockOnMacOS')], check=True)
    (output / 'launcher-build.json').write_text(json.dumps({'inputs': inputs, 'sdk': sdk,
        'minimumMacOS': json.loads((ROOT / 'release.json').read_text())['minimumMacOS'], 'sha256': hashlib.sha256((output / 'BedrockOnMacOS').read_bytes()).hexdigest()}, indent=2) + '\n')


if __name__ == '__main__': main()
