"""Verify private paged GPU buffer addressing without advertising Vulkan sparse support."""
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
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-sparse-fetch-buffer-final')
    parser.add_argument('--debug-msl', action='store_true')
    args = parser.parse_args()
    icd, output = args.icd.resolve(), args.output.resolve()
    sdk = base / 'kosmickrisp/sdk/macOS'
    source = base / 'mesa-kosmickrisp-fetch-source'
    driver = (icd.parent / json.loads(icd.read_text())['ICD']['library_path']).resolve()
    output.mkdir(parents=True, exist_ok=True)
    subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', str(root / 'tests/kosmickrisp_sparse_buffer.comp'), '-o', str(output / 'sparse-buffer.spv')], check=True)
    binary = output / 'sparse-buffer-probe'
    subprocess.run(['clang', '-arch', 'arm64', '-arch', 'x86_64', '-std=c11', '-Wall', '-Wextra', '-Wno-missing-field-initializers', str(root / 'tests/kosmickrisp_sparse_buffer_probe.c'), '-I' + str(sdk / 'include'), '-L' + str(sdk / 'lib'), '-lvulkan', '-Wl,-rpath,' + str(sdk / 'lib'), '-o', str(binary)], check=True)
    results, features = [], []
    for architecture in ('arm64', 'x86_64'):
        settings = dict(VK_DRIVER_FILES=str(icd), VK_ICD_FILENAMES=str(icd), DYLD_LIBRARY_PATH=str(driver.parent), MTL_DEBUG_LAYER='1', VK_LAYER_PATH=str(sdk / 'share/vulkan/explicit_layer.d'), VK_INSTANCE_LAYERS='VK_LAYER_KHRONOS_validation', MESA_KK_EXPERIMENTAL='')
        if args.debug_msl:
            settings['MESA_KK_DEBUG'] = 'msl'
        def run(label, flags, arguments, dense=False):
            env = dict(settings, MESA_KK_EXPERIMENTAL=flags)
            if dense:
                env['KK_PAGING_DENSE_CONTROL'] = '1'
            overrides = [arg for key, value in env.items() for arg in ('-e', key + '=' + value)]
            result = subprocess.run(['arch', '-' + architecture, *overrides, str(binary), *arguments], env=dict(os.environ, **env), text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
            log = output / (architecture + '-' + label + '.log')
            log.write_text(result.stdout)
            if result.returncode or any(text in result.stdout for text in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')):
                raise RuntimeError('Paging verification failed: ' + str(log))
            return result.stdout, log
        uuids = set()
        for bits in range(8):
            flags = ','.join(name for bit, name in enumerate(('bedrock_dgc', 'bedrock_interlock', 'bedrock_sparse_buffer')) if bits & (1 << bit))
            data, log = run('features-' + str(bits), flags, ['--cache-info'])
            query = json.loads(next(line for line in data.splitlines() if line.startswith('{')))
            if any(query[key] for key in ('sparse_binding', 'sparse_buffer', 'sparse_image2d', 'sparse_aliasing')):
                raise RuntimeError('Incomplete sparse implementation advertised capabilities')
            uuids.add(query['pipeline_cache_uuid'])
            features.append({'architecture': architecture, 'experimental': flags, **query, 'log': str(log), 'sha256': sha(log)})
        if len(uuids) != 8:
            raise RuntimeError('Private shader cache collision')
        for mode, flags, dense in [('dense-control', '', True), ('paged', 'bedrock_sparse_buffer', False), ('combined', 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer', False)]:
            data, log = run(mode, flags, [str(output)], dense)
            print('\n'.join(line for line in data.splitlines() if line.startswith(('ADDRESS ', 'PAGING '))), flush=True)
            expected = 1 if dense else 12
            if data.count(' PASS\n') != expected:
                raise RuntimeError('Incomplete paging test')
            checks = sum(map(int, re.findall(r'checked=(\d+)', data)))
            results.append({'architecture': architecture, 'mode': mode, 'cases': expected, 'memory_values': checks, 'log': str(log), 'sha256': sha(log)})
    paths = [root / 'tests/kosmickrisp_sparse_buffer.comp', root / 'tests/kosmickrisp_sparse_buffer_probe.c', root / 'tests/kosmickrisp_texel_probe.c', source / 'src/kosmickrisp/vulkan/kk_sparse.h', source / 'src/kosmickrisp/vulkan/kk_nir_lower_sparse_buffer.c']
    report = {'driver_sha256': sha(driver), 'binary_sha256': sha(binary), 'shader_sha256': sha(output / 'sparse-buffer.spv'), 'source_sha256': {str(p): sha(p) for p in paths}, 'runner_sha256': sha(Path(__file__)), 'results': results, 'feature_queries': features, 'vulkan_validation': True, 'metal_validation': True, 'sparse_api_implemented': False, 'sparse_features_advertised': False, 'tiled_resources_tier_2': False, 'minecraft_verified': False, 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
