"""Compare private sparse color textures with native dense texture results."""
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
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-sparse-reduction-color-final')
    args = parser.parse_args()
    icd, output = args.icd.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    sdk = base / 'kosmickrisp/sdk/macOS'
    driver = (icd.parent / json.loads(icd.read_text())['ICD']['library_path']).resolve()
    for kind, name in enumerate(('uint', 'sint', 'float')):
        subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', '-DVALUE_KIND=' + str(kind), str(root / 'tests/sparse_color.comp'), '-o', str(output / ('color-' + name + '.spv'))], check=True)
        subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', '-DVALUE_KIND=' + str(kind), str(root / 'tests/sparse_color_store.comp'), '-o', str(output / ('color-store-' + name + '.spv'))], check=True)
    binary = output / 'sparse-color-probe'
    subprocess.run(['clang', '-arch', 'arm64', '-arch', 'x86_64', '-std=c11', '-Wall', '-Wextra', '-Wno-missing-field-initializers', str(root / 'tests/sparse_color_probe.c'), '-I' + str(sdk / 'include'), '-L' + str(sdk / 'lib'), '-lvulkan', '-Wl,-rpath,' + str(sdk / 'lib'), '-o', str(binary)], check=True)
    results = []
    for arch in ('arm64', 'x86_64'):
        for mode, flags in (('image', 'bedrock_sparse_buffer,bedrock_sparse_image'), ('combined', 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer,bedrock_sparse_image')):
            settings = dict(VK_DRIVER_FILES=str(icd), VK_ICD_FILENAMES=str(icd), DYLD_LIBRARY_PATH=str(driver.parent), MTL_DEBUG_LAYER='1', MESA_KK_EXPERIMENTAL=flags, VK_INSTANCE_LAYERS='')
            env = dict(os.environ, **settings)
            overrides = [arg for key, value in settings.items() for arg in ('-e', key + '=' + value)]
            run = subprocess.run(['arch', '-' + arch, *overrides, str(binary), str(output)], env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900)
            log = output / (arch + '-' + mode + '.log')
            log.write_text(run.stdout)
            print('\n'.join(line for line in run.stdout.splitlines() if line.startswith(('COLOR ', 'FIRST '))), flush=True)
            capabilities = dict(re.findall(r'COLOR_CAPS (\w+) store=([01])', run.stdout))
            expected = 40 + sum(map(int, capabilities.values()))
            if run.returncode or len(capabilities) != 20 or run.stdout.count(' PASS') != expected or any(token in run.stdout for token in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')):
                raise RuntimeError('Color comparison failed: ' + str(log))
            for name, storage in capabilities.items():
                for phase in range(3 if int(storage) else 2):
                    if run.stdout.count('COLOR ' + name + ' phase=' + str(phase) + ' checked=352608 mismatches=0 PASS') != 1:
                        raise RuntimeError('Missing color phase: ' + name)
            results.append(dict(architecture=arch, mode=mode, log=str(log), sha256=sha(log), gpu_readback_cases=expected, storage_formats={name: bool(int(value)) for name, value in capabilities.items()}, comparison_values=sum(map(int, re.findall(r'checked=(\d+)', run.stdout)))))
    proof_path = base / 'kosmickrisp-sparse-reduction-patch-verification.json'
    proof = json.loads(proof_path.read_text())
    source = Path(json.loads((icd.parent / 'build-provenance.json').read_text())['source'])
    report = dict(driver_sha256=sha(driver), build_sha256=sha(icd.parent / 'build-provenance.json'), binary_sha256=sha(binary), runner_sha256=sha(Path(__file__)),
                  source_sha256={str(source / path): sha(source / path) for path in proof['files']},
                  test_source_sha256={str(root / 'tests' / name): sha(root / 'tests' / name) for name in ('sparse_color.comp', 'sparse_color_store.comp', 'sparse_color_probe.c', 'kosmickrisp_texel_probe.c')},
                  shader_sha256={str(p): sha(p) for p in output.glob('*.spv')}, results=results,
                  gpu_readback_cases=sum(r['gpu_readback_cases'] for r in results), comparison_values=sum(r['comparison_values'] for r in results),
                  image_formats_tested=20, comparison_tolerance={'float_relative_or_absolute': 0.000002, 'srgb_rgb': 'same nearest 8-bit sRGB re-encoding', 'srgb_alpha_absolute': 0.000002}, oracle='native Metal dense textures via ordinary Vulkan sampling and clears',
                  metal_validation=True, vulkan_validation=False, sparse_features_advertised=False,
                  minecraft_verified=False, verified_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Color acceptance passed: ' + str(report['gpu_readback_cases']) + ' GPU readbacks across 20 formats.')


if __name__ == '__main__':
    main()
