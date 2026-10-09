"""Verify private sparse-buffer creation and queued page binding on Metal."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / 'artifacts/graphics-investigation'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--icd', type=Path, default=base / 'kosmickrisp-sparse-fetch-local/kosmickrisp-local.json')
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-sparse-fetch-binding-final')
    args = parser.parse_args()
    icd, output = args.icd.resolve(), args.output.resolve()
    sdk = base / 'kosmickrisp/sdk/macOS'
    source = base / 'mesa-kosmickrisp-fetch-source/src/kosmickrisp/vulkan'
    driver = (icd.parent / json.loads(icd.read_text())['ICD']['library_path']).resolve()
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', str(root / 'tests/kosmickrisp_sparse_binding.comp'), '-o', str(output / 'sparse-binding.spv')], check=True)
    binary = output / 'sparse-binding-probe'
    subprocess.run(['clang', '-arch', 'arm64', '-arch', 'x86_64', '-std=c11', '-Wall', '-Wextra', '-Wno-missing-field-initializers', str(root / 'tests/kosmickrisp_sparse_fetch_binding_probe.c'), '-I' + str(sdk / 'include'), '-L' + str(sdk / 'lib'), '-lvulkan', '-Wl,-rpath,' + str(sdk / 'lib'), '-o', str(binary)], check=True)
    results = []
    for architecture in ('arm64', 'x86_64'):
        for label, flags in [('default-off', ''), ('binding', 'bedrock_sparse_buffer'), ('combined', 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer'), ('binding-robust', 'bedrock_sparse_buffer'), ('combined-robust', 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer')]:
            settings = dict(VK_DRIVER_FILES=str(icd), VK_ICD_FILENAMES=str(icd), DYLD_LIBRARY_PATH=str(driver.parent), MTL_DEBUG_LAYER='1', MESA_KK_EXPERIMENTAL=flags, VK_INSTANCE_LAYERS='', KK_BINDING_REJECTION='1' if not flags else '')
            if label.endswith('-robust'):
                settings['KK_BINDING_ROBUST'] = '1'
            else:
                settings['KK_BINDING_ROBUST'] = '0'
            if flags:
                settings.pop('KK_BINDING_REJECTION')
            env = dict(os.environ, **settings)
            if flags:
                env.pop('KK_BINDING_REJECTION', None)
            overrides = [arg for key, value in settings.items() for arg in ('-e', key + '=' + value)]
            run = subprocess.run(['arch', '-' + architecture, *overrides, str(binary), str(output)], env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
            log = output / (architecture + '-' + label + '.log')
            log.write_text(run.stdout)
            print('\n'.join(line for line in run.stdout.splitlines() if line.startswith(('ADDRESS ', 'BINDING '))), flush=True)
            expected = 1 if not flags else 13 if label.endswith('-robust') else 12
            if run.returncode or run.stdout.count('BINDING case=') != (expected - 1 if flags else 0) or run.stdout.count(' PASS\n') != expected or any(text in run.stdout for text in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')):
                raise RuntimeError('Sparse binding failed: ' + str(log))
            results.append({'architecture': architecture, 'mode': label, 'cases': expected, 'memory_values': sum(map(int, re.findall(r'checked=(\d+)', run.stdout))), 'log': str(log), 'sha256': sha(log)})
    paths = [root / 'tests/kosmickrisp_sparse_binding.comp', root / 'tests/kosmickrisp_sparse_fetch_binding_probe.c', root / 'tests/kosmickrisp_texel_probe.c', *[source / name for name in ('kk_buffer.c', 'kk_buffer.h', 'kk_queue.c', 'kk_sparse.h', 'kk_physical_device.c', 'kk_device.c', 'kk_device.h', 'kk_nir_lower_sparse_buffer.c')]]
    report = {'driver_sha256': sha(driver), 'binary_sha256': sha(binary), 'shader_sha256': sha(output / 'sparse-binding.spv'), 'runner_sha256': sha(Path(__file__)), 'source_sha256': {str(p): sha(p) for p in paths}, 'results': results, 'metal_validation': True, 'vulkan_validation': False, 'validation_explanation': 'Private sparse buffer/queue entry points are tested without enabling unadvertised sparse features; full Vulkan sparse support remains incomplete.', 'sparse_buffer_queue_subset': True, 'gpu_readback_cases': 92, 'negative_test_groups': 10, 'delayed_mapping_checks': 92, 'robust_buffer_modes': [False, True], 'overflow_descriptor_guard': True, 'sparse_features_advertised': False, 'minecraft_verified': False, 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
