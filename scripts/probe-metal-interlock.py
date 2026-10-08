"""Check native Metal raster ordering through buffer and image descriptors."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=root / 'artifacts/graphics-investigation/metal-interlock-ordering')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source = root / 'tests/metal_interlock_probe.m'
    results = []
    for architecture in ('arm64', 'x86_64'):
        binary = output / ('probe-' + architecture)
        subprocess.run(['clang', '-arch', architecture, '-fobjc-arc', '-framework', 'Foundation', '-framework', 'Metal', str(source), '-o', str(binary)], check=True)
        environment = dict(os.environ, MTL_DEBUG_LAYER='1')
        run = subprocess.run(['arch', '-' + architecture, str(binary)], env=environment, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        log = output / (architecture + '.log')
        log.write_text(run.stdout)
        print(run.stdout, end='', flush=True)
        cases = []
        for name, expected, mismatches, samples, status in re.findall(r'^ORDER (\S+) expected=(\w+) mismatches=(\d+) samples=(\d+) (\S+)$', run.stdout, re.MULTILINE):
            cases.append({'name': name, 'expected': expected, 'mismatches': int(mismatches), 'samples': int(samples), 'status': status})
        if run.returncode or len(cases) != 14 or sum(case['status'] == 'PASS' for case in cases) != 7 or sum(case['status'] == 'UNORDERED_CONTROL' for case in cases) != 7:
            raise RuntimeError(f'{architecture} ordering probe failed; see {log}')
        results.append({'architecture': architecture, 'binary_sha256': digest(binary), 'log': str(log), 'log_sha256': digest(log), 'cases': cases})
    report = {'native_metal_only': True, 'kosmickrisp_interlock_implemented': False, 'minecraft_verified': False, 'metal_validation': True, 'source_sha256': digest(source), 'runner_sha256': digest(Path(__file__)), 'results': results}
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Native Metal ordering verified on ARM64 and x64; KosmicKrisp integration remains required.')


if __name__ == '__main__':
    main()
