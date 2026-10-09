"""Verify the private R32_UINT sparse image implementation on Metal."""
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
    parser.add_argument('--icd', type=Path, default=base / 'kosmickrisp-sparse-reduction-local/kosmickrisp-local.json')
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-sparse-reduction-image-final')
    args = parser.parse_args()
    icd, output = args.icd.resolve(), args.output.resolve()
    sdk = base / 'kosmickrisp/sdk/macOS'
    source = base / 'mesa-kosmickrisp-reduction-source/src/kosmickrisp/vulkan'
    driver = (icd.parent / json.loads(icd.read_text())['ICD']['library_path']).resolve()
    output.mkdir(parents=True, exist_ok=True)
    shader = output / 'sparse-image.spv'
    subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', str(root / 'tests/kosmickrisp_sparse_image.comp'), '-o', str(shader)], check=True)
    subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', str(root / 'tests/kosmickrisp_sparse_image_store.comp'), '-o', str(output / 'sparse-image-store.spv')], check=True)
    subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', str(root / 'tests/kosmickrisp_sparse_image_sample.comp'), '-o', str(output / 'sparse-image-sample.spv')], check=True)
    subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', str(root / 'tests/kosmickrisp_sparse_image_offset.comp'), '-o', str(output / 'sparse-image-offset.spv')], check=True)
    binary = output / 'sparse-image-probe'
    subprocess.run(['clang', '-arch', 'arm64', '-arch', 'x86_64', '-std=c11', '-Wall', '-Wextra', '-Wno-missing-field-initializers', str(root / 'tests/sparse_reduction_image_probe.c'), '-I' + str(sdk / 'include'), '-L' + str(sdk / 'lib'), '-lvulkan', '-Wl,-rpath,' + str(sdk / 'lib'), '-o', str(binary)], check=True)
    results = []
    for architecture in ('arm64', 'x86_64'):
        for label, flags in [('default-off', ''), ('image', 'bedrock_sparse_buffer,bedrock_sparse_image'), ('combined', 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer,bedrock_sparse_image')]:
            settings = dict(VK_DRIVER_FILES=str(icd), VK_ICD_FILENAMES=str(icd), DYLD_LIBRARY_PATH=str(driver.parent), MTL_DEBUG_LAYER='1', MESA_KK_EXPERIMENTAL=flags, VK_INSTANCE_LAYERS='')
            settings['KK_IMAGE_REJECT'] = '1' if not flags else ''
            env = dict(os.environ, **settings)
            if flags:
                env.pop('KK_IMAGE_REJECT', None)
                settings.pop('KK_IMAGE_REJECT')
            overrides = [arg for key, value in settings.items() for arg in ('-e', key + '=' + value)]
            run = subprocess.run(['arch', '-' + architecture, *overrides, str(binary), str(output)], env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900)
            log = output / (architecture + '-' + label + '.log')
            log.write_text(run.stdout)
            print('\n'.join(line for line in run.stdout.splitlines() if line.startswith(('IMAGE ', 'FIRST '))), flush=True)
            expected_groups = 34 if flags else 1
            if run.returncode or run.stdout.count(' PASS') != expected_groups or any(text in run.stdout for text in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')):
                raise RuntimeError('Sparse image failed: ' + str(log))
            results.append(dict(architecture=architecture, mode=label, log=str(log), sha256=sha(log), gpu_readback_cases=59 if flags else 0, scenario_groups=34 if flags else 0, negative_test_groups=0 if flags else 1, memory_values=sum(map(int, re.findall(r'checked=(\d+)', run.stdout)))))
    paths = [root / 'tests/kosmickrisp_sparse_image.comp', root / 'tests/kosmickrisp_sparse_image_store.comp', root / 'tests/kosmickrisp_sparse_image_sample.comp', root / 'tests/kosmickrisp_sparse_image_offset.comp', root / 'tests/sparse_reduction_image_probe.c', root / 'tests/kosmickrisp_texel_probe.c', *[source / name for name in ('kk_image.c', 'kk_image.h', 'kk_image_view.c', 'kk_descriptor_set.c', 'kk_descriptor_types.h', 'kk_nir_lower_descriptors.c', 'kk_queue.c', 'kk_sparse.h', 'kk_physical_device.c', 'kk_cmd_copy.c', 'kk_cmd_clear.c', 'kk_sampler.c', 'kk_sampler.h', 'kk_debug.c', 'kk_debug.h', 'kk_shader.c')]]
    report = dict(driver_sha256=sha(driver), binary_sha256=sha(binary), shader_sha256={str(p): sha(p) for p in output.glob('*.spv')}, runner_sha256=sha(Path(__file__)), source_sha256={str(p): sha(p) for p in paths}, results=results, gpu_readback_cases=236, scenario_groups=136, memory_values=sum(r['memory_values'] for r in results), negative_test_groups=2, metal_validation=True, vulkan_validation=False, sparse_features_advertised=False, minecraft_verified=False, verified_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
