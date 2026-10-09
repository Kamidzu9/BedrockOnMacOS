"""Run private sparse native/DGC fetch cases and retain checksum-linked reports."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / 'artifacts/graphics-investigation'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-sparse-fetch-final')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    cases = []
    for stage, option in (('native', '--indexed-dgc'), ('tessellation', '--tessellation-dgc'), ('geometry', '--geometry-dgc')):
        for width in ('16', '32', '8'):
            cases.append((stage + '-' + width, [option, '--index-width', width]))
    cases += [
        ('tokens-16', ['--index-binding-dgc']),
        ('tokens-32', ['--index-binding-dgc', '--index-width', '32']),
        ('tokens-8', ['--index-binding-dgc', '--index-width', '8']),
        ('tokens-vertex', ['--index-binding-dgc', '--vertex-dgc']),
        ('native-vertex-32', ['--vertex-dgc', '--index-width', '32']),
        ('execution-tessellation', ['--tessellation-dgc', '--execution-set-dgc']),
        ('execution-geometry', ['--geometry-dgc', '--execution-set-dgc']),
        ('all-graphics', ['--all-graphics-dgc', '--index-width', '32']),
        ('compute', ['--compute-fetch']),
        ('compute-execution', ['--compute-fetch', '--execution-set-dgc']),
        ('compute-sequence-state', ['--compute-fetch', '--sequence-dgc', '--state-dgc']),
        ('compute-base', ['--compute-fetch', '--base-dgc']),
    ]
    results = []
    runner = root / 'scripts/probe-kosmickrisp-sparse-fetch.py'
    for name, options in cases:
        folder = output / name
        with (output / (name + '-run.log')).open('w') as log:
            subprocess.run([sys.executable, str(runner), '--output', str(folder), *options], stdout=log, stderr=subprocess.STDOUT, check=True)
        path = folder / 'verification.json'
        report = json.loads(path.read_text())
        if report['gpu_readback_cases'] != 32 or report['runner_sha256'] != sha(runner):
            raise RuntimeError('Incomplete fetch result: ' + name)
        results.append({'test': name, 'cases': 32, 'path': str(path), 'sha256': sha(path)})
        print(name + ' 32 sparse fetch cases PASS', flush=True)
    driver = base / 'kosmickrisp-sparse-fetch-local/libvulkan_kosmickrisp.dylib'
    report = {'driver_sha256': sha(driver), 'runner_sha256': sha(Path(__file__)), 'child_runner_sha256': sha(runner), 'gpu_readback_cases': sum(r['cases'] for r in results), 'results': results, 'vulkan_validation': False, 'metal_validation': True, 'sparse_features_advertised': False, 'minecraft_verified': False, 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
