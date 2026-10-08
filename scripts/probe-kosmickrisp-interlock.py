"""Verify experimental KosmicKrisp pixel/sample interlock with Vulkan memory readbacks."""
import argparse
import datetime
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / 'artifacts/graphics-investigation'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--icd', type=Path, default=base / 'kosmickrisp-texel-local/kosmickrisp-local.json')
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-interlock-pixel-final')
    parser.add_argument('--sparse-addresses', action='store_true', help='Verify ordering with private paged-buffer address lowering enabled')
    parser.add_argument('--debug-msl', action='store_true')
    parser.add_argument('--samples', type=int, choices=(1, 4), default=1)
    args = parser.parse_args()
    icd, output = args.icd.resolve(), args.output.resolve()
    sdk = base / 'kosmickrisp/sdk/macOS'
    driver = (icd.parent / json.loads(icd.read_text())['ICD']['library_path']).resolve()
    output.mkdir(parents=True, exist_ok=True)
    sample_define = ['-DINTERLOCK_SAMPLE=1'] if args.samples == 4 else []
    for name, source, define in [('interlock-vertex', 'vert', []), ('interlock-fragment', 'frag', []), ('interlock-alternate', 'frag', ['-DALTERNATE=1'])]:
        subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', *define, *sample_define, str(root / ('tests/kosmickrisp_interlock.' + source)), '-o', str(output / (name + '.spv'))], check=True)
    binary = output / 'interlock-probe'
    subprocess.run(['clang', '-arch', 'arm64', '-arch', 'x86_64', '-std=c11', *sample_define, str(root / 'tests/kosmickrisp_interlock_probe.c'), '-I' + str(sdk / 'include'), '-L' + str(sdk / 'lib'), '-lvulkan', '-Wl,-rpath,' + str(sdk / 'lib'), '-o', str(binary)], check=True)
    results, feature_results = [], []
    for architecture in ('arm64', 'x86_64'):
        overrides = {'VK_DRIVER_FILES': str(icd), 'VK_ICD_FILENAMES': str(icd), 'DYLD_LIBRARY_PATH': str(driver.parent), 'MTL_DEBUG_LAYER': '1', 'MESA_KK_EXPERIMENTAL': 'bedrock_dgc,bedrock_interlock' + (',bedrock_sparse_buffer' if args.sparse_addresses else ''), 'VK_LAYER_PATH': str(sdk / 'share/vulkan/explicit_layer.d'), 'VK_INSTANCE_LAYERS': 'VK_LAYER_KHRONOS_validation'}
        if args.debug_msl:
            overrides['MESA_KK_DEBUG'] = 'msl'
        variants = ('', 'bedrock_dgc', 'bedrock_interlock', 'bedrock_dgc,bedrock_interlock')
        cache_uuids = set()
        for variant in variants:
            settings = dict(overrides, MESA_KK_EXPERIMENTAL=variant)
            arguments = [arg for key, value in settings.items() for arg in ('-e', key + '=' + value)]
            query = subprocess.run(['arch', '-' + architecture, *arguments, str(binary), '--cache-info'], env=dict(os.environ, **settings), text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
            query_log = output / (architecture + '-features-' + (variant.replace(',', '-') or 'default') + '.log')
            query_log.write_text(query.stdout)
            if query.returncode or 'VUID-' in query.stdout or 'Validation Error' in query.stdout:
                raise RuntimeError('Feature query failed: ' + str(query_log))
            features = json.loads(next(line for line in query.stdout.splitlines() if line.startswith('{')))
            enabled = 'bedrock_interlock' in variant
            if any(features[key] != enabled for key in ('interlock', 'pixel', 'sample')) or features['shading_rate'] or features['dgc'] != ('bedrock_dgc' in variant):
                raise RuntimeError('Incorrect experimental feature exposure: ' + str(query_log))
            cache_uuids.add(features['pipeline_cache_uuid'])
            feature_results.append({'architecture': architecture, 'experimental': variant, **features, 'log': str(query_log), 'sha256': sha(query_log)})
        if len(cache_uuids) != len(variants):
            raise RuntimeError('Experimental shader cache UUID collision')
        arguments = [arg for key, value in overrides.items() for arg in ('-e', key + '=' + value)]
        run = subprocess.run(['arch', '-' + architecture, *arguments, str(binary), str(output)], env=dict(os.environ, **overrides), text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
        log = output / (architecture + '.log')
        log.write_text(run.stdout)
        print(run.stdout, end='', flush=True)
        if run.returncode or run.stdout.count(' PASS\n') != 8 or not re.search(r'CACHE round_trip_bytes=([1-9][0-9]{2,})', run.stdout) or 'Validation Error' in run.stdout or 'VUID-' in run.stdout:
            raise RuntimeError('Interlock verification failed: ' + str(log))
        results.append({'architecture': architecture, 'cases': 8, 'memory_samples': 16384 * args.samples, 'log': str(log), 'sha256': sha(log)})
    report = {'driver_sha256': sha(driver), 'binary_sha256': sha(binary), 'samples': args.samples, 'vulkan_validation': True, 'metal_validation': True, 'minecraft_verified': False, 'interlock_conformance': False, 'results': results, 'feature_queries': feature_results, 'pipeline_cache_round_trip': True, 'sparse_address_lowering': args.sparse_addresses, 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'source_sha256': {str(p): sha(p) for p in [root / 'tests/kosmickrisp_interlock.vert', root / 'tests/kosmickrisp_interlock.frag', root / 'tests/kosmickrisp_interlock_probe.c', root / 'tests/kosmickrisp_texel_probe.c']}, 'runner_sha256': sha(Path(__file__))}
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
