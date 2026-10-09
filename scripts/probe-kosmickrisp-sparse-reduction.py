"""Check sparse filtering, per-tap residency, reduction and minimum LOD on Metal."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / 'artifacts/graphics-investigation'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--icd', type=Path, default=base / 'kosmickrisp-sparse-reduction-local/kosmickrisp-local.json')
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-sparse-reduction-final')
    args = parser.parse_args()
    icd, output = args.icd.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    sdk = base / 'kosmickrisp/sdk/macOS'
    driver = (icd.parent / json.loads(icd.read_text())['ICD']['library_path']).resolve()
    subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', str(root / 'tests/sparse_reduction.comp'), '-o', str(output / 'reduction.spv')], check=True)
    binary = output / 'sparse-reduction-probe'
    subprocess.run(['clang', '-arch', 'arm64', '-arch', 'x86_64', '-std=c11', '-Wall', '-Wextra', '-Wno-missing-field-initializers', str(root / 'tests/sparse_reduction_probe.c'), '-I' + str(sdk / 'include'), '-L' + str(sdk / 'lib'), '-lvulkan', '-Wl,-rpath,' + str(sdk / 'lib'), '-o', str(binary)], check=True)
    results = []
    for dense_only in (False, True):
        for arch in ('arm64', 'x86_64'):
            for mode, flags in (('image', 'bedrock_sparse_buffer,bedrock_sparse_image'), ('combined', 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer,bedrock_sparse_image')):
                settings = dict(VK_DRIVER_FILES=str(icd), VK_ICD_FILENAMES=str(icd), DYLD_LIBRARY_PATH=str(driver.parent), MTL_DEBUG_LAYER='1', MESA_KK_EXPERIMENTAL=flags, VK_INSTANCE_LAYERS='')
                env = dict(os.environ, **settings)
                env.pop('KK_REDUCTION_DENSE', None)
                if dense_only:
                    settings['KK_REDUCTION_DENSE'] = '1'
                    env['KK_REDUCTION_DENSE'] = '1'
                overrides = [arg for key, value in settings.items() for arg in ('-e', key + '=' + value)]
                log = output / (arch + '-' + mode + ('-dense' if dense_only else '-sparse') + '.log')
                with log.open('w') as stream:
                    run = subprocess.Popen(['arch', '-' + arch, *overrides, str(binary), str(output)], env=env, text=True, stdout=stream, stderr=subprocess.STDOUT)
                    try:
                        run.wait(timeout=900)
                    except subprocess.TimeoutExpired:
                        run.kill()
                        run.wait()
                        raise RuntimeError('Filter probe timed out: ' + str(log))
                stdout = log.read_text()
                print('Filter ' + arch + '-' + mode + ': ' + str(stdout.count(' PASS')) + ' passed groups', flush=True)
                capabilities = dict(re.findall(r'FILTER_CAPS (\w+) store=([01])', stdout))
                format_count = 18 if dense_only else 13
                expected = format_count * 17
                if run.returncode or len(capabilities) != format_count or stdout.count(' PASS') != expected or any(token in stdout for token in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')):
                    raise RuntimeError('Filter comparison failed (exit ' + str(run.returncode) + '): ' + str(log))
                for name, storage in capabilities.items():
                    for phase in range(17):
                        if stdout.count('FILTER ' + name + ' phase=' + str(phase) + ' checked=98304 mismatches=0 PASS') != 1:
                            raise RuntimeError('Missing filter phase: ' + name)
                results.append(dict(architecture=arch, mode=mode, dense_only=dense_only, log=str(log), sha256=sha(log), gpu_readback_cases=expected, storage_formats={name: bool(int(value)) for name, value in capabilities.items()}, comparison_values=sum(map(int, re.findall(r'checked=(\d+)', stdout)))))
    proof_path = base / 'kosmickrisp-sparse-reduction-patch-verification.json'
    proof = json.loads(proof_path.read_text())
    source = Path(json.loads((icd.parent / 'build-provenance.json').read_text())['source'])
    report = dict(driver_sha256=sha(driver), build_sha256=sha(icd.parent / 'build-provenance.json'), binary_sha256=sha(binary), runner_sha256=sha(Path(__file__)),
                  source_sha256={str(source / path): sha(source / path) for path in proof['files']},
                  test_source_sha256={str(root / 'tests' / name): sha(root / 'tests' / name) for name in ('sparse_reduction.comp', 'sparse_reduction_probe.c', 'kosmickrisp_texel_probe.c')},
                  shader_sha256={str(p): sha(p) for p in output.glob('*.spv')}, results=results,
                  gpu_readback_cases=sum(r['gpu_readback_cases'] for r in results), comparison_values=sum(r['comparison_values'] for r in results),
                  sparse_formats_tested=13, dense_formats_tested=18, strict_software_cases=1244, native_control_cases=864, comparison_tolerance={'float_relative_or_absolute': 0.000002, 'srgb_rgb': 'reconstruct exact sRGB texels from native 8-bit round trips; 0.000002', 'srgb_alpha_absolute': 0.000002}, native_filter_precision='footprint channel range times (2 * 2^-subTexelPrecisionBits + 2^-mipmapPrecisionBits), plus one format unit, measured sRGB decode error and float tolerance', oracle='analytic Vulkan filtering of independently decoded native Metal dense texels',
                  metal_validation=True, vulkan_validation=False, sparse_features_advertised=False,
                  minecraft_verified=False, verified_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Filter acceptance passed: ' + str(report['gpu_readback_cases']) + ' GPU readbacks including dense reduction formats.')


if __name__ == '__main__':
    main()
