"""Audit the sparse color patch, driver, native texture comparisons and Wine gates."""
import datetime
import hashlib
import json
from pathlib import Path
import subprocess


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def sources(report, key='source_sha256'):
    for path, digest in report.get(key, {}).items():
        check(sha(path) == digest, 'Changed source: ' + path)


def logs(records):
    for record in records:
        check(sha(record['log']) == record['sha256'], 'Changed log: ' + record['log'])
        content = Path(record['log']).read_text()
        check(not any(t in content for t in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')), 'Validation failure: ' + record['log'])


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / 'artifacts/graphics-investigation'
    driver = base / 'kosmickrisp-sparse-color-local/libvulkan_kosmickrisp.dylib'
    build_path = driver.parent / 'build-provenance.json'
    build = json.loads(build_path.read_text())
    digest = sha(driver)
    patch = root / 'patches/kosmickrisp/bedrock-sparse-color.patch'
    proof_path = base / 'kosmickrisp-sparse-color-patch-verification.json'
    proof = json.loads(proof_path.read_text())
    check(build['sha256'] == digest and build['shader_cache_abi'] == 112 and build['sparse_native_fetch'], 'Wrong image build')
    check(build['commit'] == proof['mesa_commit'] == '0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af', 'Wrong Mesa pin')
    check(build['bedrock_patch_sha256'] == proof['patch_sha256'] == sha(patch), 'Patch mismatch')
    check(len(proof['files']) == 45 and proof['source_byte_match'] and proof['applies_cleanly'], 'Incomplete patch proof')
    for name, expected in proof['files'].items():
        check(sha(Path(build['source']) / name) == expected, 'Changed driver source: ' + name)
    subprocess.run(['git', 'apply', '--reverse', '--check', str(patch)], cwd=build['source'], check=True)
    subprocess.run(['codesign', '--verify', '--strict', str(driver)], check=True)
    check(set(subprocess.check_output(['xcrun', 'lipo', '-archs', str(driver)], text=True).split()) == {'arm64', 'x86_64'}, 'Missing architecture')
    image_path = base / 'kosmickrisp-sparse-color-image-final/verification.json'
    image = json.loads(image_path.read_text())
    check(image['driver_sha256'] == digest and image['runner_sha256'] == sha(root / 'scripts/probe-kosmickrisp-sparse-color-image.py'), 'Image report mismatch')
    check(image['gpu_readback_cases'] == 236 and image['scenario_groups'] == 136 and image['negative_test_groups'] == 2 and image['memory_values'] == 134448808, 'Incomplete image coverage')
    check(image['metal_validation'] and not image['vulkan_validation'] and not image['sparse_features_advertised'] and not image['minecraft_verified'], 'Wrong private image capability/validation flags')
    check(image['binary_sha256'] == sha(image_path.parent / 'sparse-image-probe'), 'Changed image probe')
    sources(image)
    sources(image, 'shader_sha256')
    logs(image['results'])
    for result in image['results']:
        content = Path(result['log']).read_text()
        if result['mode'] == 'default-off':
            check(content.count('IMAGE default-off PASS') == 1 and result['negative_test_groups'] == 1, 'Missing default-off rejection')
        else:
            check(content.count(' PASS checked=') == 34 and result['gpu_readback_cases'] == 59 and result['memory_values'] == 33612202, 'Incomplete image matrix')
            check(all('IMAGE ' + name + ' PASS' in content for name in ('fetch-alias-miptail', 'array-offset-subview-swizzle', 'stores-atomic-alias', 'tile-crossing-transfer', 'dense-image-roundtrip', 'mip-tail-clear', 'delayed-map-old-page', 'delayed-map-new-page', 'queued-unmap')), 'Missing image scenario')

    color_path = base / 'kosmickrisp-sparse-color-final/verification.json'
    color = json.loads(color_path.read_text())
    check(color['driver_sha256'] == digest and color['build_sha256'] == sha(build_path) and color['runner_sha256'] == sha(root / 'scripts/probe-kosmickrisp-sparse-color.py'), 'Color report mismatch')
    check(color['gpu_readback_cases'] == 240 and color['comparison_values'] == 84625920 and color['image_formats_tested'] == 20 and color['metal_validation'] and not color['vulkan_validation'] and not color['minecraft_verified'] and not color['sparse_features_advertised'], 'Incomplete color matrix')
    check(color['comparison_tolerance'] == dict(float_relative_or_absolute=0.000002, srgb_rgb='same nearest 8-bit sRGB re-encoding', srgb_alpha_absolute=0.000002), 'Changed color oracle')
    check(color['binary_sha256'] == sha(color_path.parent / 'sparse-color-probe'), 'Changed color probe')
    sources(color)
    sources(color, 'test_source_sha256')
    sources(color, 'shader_sha256')
    logs(color['results'])
    check(len(color['results']) == 4 and len(color['shader_sha256']) == 6, 'Missing color architecture/shader')
    for result in color['results']:
        check(result['gpu_readback_cases'] == 60 and result['comparison_values'] == 21156480 and len(result['storage_formats']) == 20 and all(result['storage_formats'].values()), 'Missing color storage coverage')
        content = Path(result['log']).read_text()
        for name in result['storage_formats']:
            for phase in range(3):
                check(content.count('COLOR ' + name + ' phase=' + str(phase) + ' checked=352608 mismatches=0 PASS') == 1, 'Missing color phase: ' + name)

    wine_path = base / 'kosmickrisp-sparse-color-wine-final/summary.json'
    wine = json.loads(wine_path.read_text())
    check(len(wine['results']) == 1, 'Wrong Wine test count')
    result = wine['results'][0]
    required = ('tiled_resources=0 rovs=1 conservative_rasterization=0', 'PIXELS direct left=255,0,0 right=0,255,0 PASS', 'PIXELS indirect left=255,0,0 right=0,255,0 PASS', 'ROV samples=1 checked=512 expected=247 mismatches=0 PASS', 'ROV samples=4 checked=2048 expected=247 mismatches=0 PASS', 'BEDROCK_D3D12_12_1 unsupported', 'DIAGNOSTIC_INDIRECT_RENDER passed')
    check(result['exitCode'] == 0 and all(token in result['report'] for token in required) and result['runnerSha256'] == sha(root / 'scripts/probe-graphics.py'), 'Wine rendering/device-gate failure')
    check(result['experimentalKosmicKrisp'] == 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer,bedrock_sparse_image', 'Wrong Wine opt-ins')
    sources(result, 'probeSourceSha256')
    for component in result['components']:
        check(sha(component['path']) == component['sha256'], 'Changed Wine component: ' + component['path'])
    check(any(c['path'] == str(driver) and c['sha256'] == digest for c in result['components']), 'Wrong Wine driver')
    wine_log = wine_path.parent / 'dxvk-d3d12-wine.log'
    content = wine_log.read_text()
    check(str(driver) in content and 'Metal API Validation Enabled' in content and not any(t in content for t in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')), 'Wine validation mismatch')
    artifacts = [dict(path=str(p), sha256=sha(p)) for p in (proof_path, image_path, color_path, wine_path)]
    summary = dict(driver_sha256=digest, patch_sha256=sha(patch), build_sha256=sha(build_path), patched_source_files=45, shader_cache_abi=112, native_gpu_cases=476, image_gpu_cases=236, image_memory_values=134448808, color_gpu_cases=240, color_comparison_values=84625920, default_off_rejections=2, wine_rov_values=2560, reports=artifacts, wine_log_sha256=sha(wine_log), image_formats_tested=list(color['results'][0]['storage_formats']), full_rendering_regression_rerun=False, default_off=True, sparse_features_advertised=False, minecraft_verified=False, feature_level_12_1=False, remaining_feature_level_gates=['complete_tiled_resources_tier_2', 'conservative_rasterization_tier_1'], audit_script_sha256=sha(Path(__file__)), verified_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    (base / 'kosmickrisp-sparse-color-integration-verification.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('Verified 45 patch files, 476 native GPU cases, 134448808 sparse-image values, 84625920 color comparisons, 2 default-off rejections and 2560 Wine ROV values. Minecraft 12_1 remains unsupported.')


if __name__ == '__main__':
    main()
