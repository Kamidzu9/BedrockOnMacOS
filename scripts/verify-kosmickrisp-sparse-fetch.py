"""Audit the isolated sparse-fetch driver and its GPU/Wine evidence."""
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


def sources(record, key='source_sha256'):
    for path, digest in record.get(key, {}).items():
        check(sha(path) == digest, 'Changed source: ' + path)


def logs(records):
    for record in records:
        check(sha(record['log']) == record['sha256'], 'Changed log: ' + record['log'])
        data = Path(record['log']).read_text()
        check(not any(token in data for token in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')), 'Validation error: ' + record['log'])


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / 'artifacts/graphics-investigation'
    driver = base / 'kosmickrisp-sparse-fetch-local/libvulkan_kosmickrisp.dylib'
    digest = sha(driver)
    build_path = driver.parent / 'build-provenance.json'
    build = json.loads(build_path.read_text())
    patch = root / 'patches/kosmickrisp/bedrock-sparse-fetch.patch'
    proof_path = base / 'kosmickrisp-sparse-fetch-patch-verification.json'
    proof = json.loads(proof_path.read_text())
    check(build['sha256'] == digest and build['shader_cache_abi'] == 64 and build['sparse_native_fetch'], 'Wrong fetch build')
    check(build['commit'] == proof['mesa_commit'] == '0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af', 'Wrong source pin')
    check(build['bedrock_patch_sha256'] == proof['patch_sha256'] == sha(patch), 'Patch mismatch')
    check(len(proof['files']) == 39 and proof['source_byte_match'] and proof['applies_cleanly'], 'Missing patch proof')
    for path, value in proof['files'].items():
        check(sha(Path(build['source']) / path) == value, 'Changed driver source: ' + path)
    subprocess.run(['git', 'apply', '--reverse', '--check', str(patch)], cwd=build['source'], check=True)
    subprocess.run(['codesign', '--verify', '--strict', str(driver)], check=True)
    check(set(subprocess.check_output(['xcrun', 'lipo', '-archs', str(driver)], text=True).split()) == {'arm64', 'x86_64'}, 'Missing architecture')
    artifacts = []

    def report(suffix, runner, validation):
        path = base / ('kosmickrisp-sparse-fetch-' + suffix) / 'verification.json'
        value = json.loads(path.read_text())
        check(value['driver_sha256'] == digest and value['runner_sha256'] == sha(root / 'scripts' / runner), 'Report provenance: ' + suffix)
        check(value['vulkan_validation'] == validation and value['metal_validation'] and not value['minecraft_verified'], 'Validation/capability flags: ' + suffix)
        sources(value)
        logs(value['results'])
        logs(value.get('feature_queries', []))
        if 'binary_sha256' in value:
            names = {'binding-final': 'sparse-binding-probe', 'transfer-final': 'sparse-transfer-probe', 'buffer-final': 'sparse-buffer-probe', 'interlock-pixel-final': 'interlock-probe', 'interlock-sample-final': 'interlock-probe'}
            check(value['binary_sha256'] == sha(path.parent / names[suffix]), 'Changed binary: ' + suffix)
        if 'shader_sha256' in value:
            check(value['shader_sha256'] == sha(path.parent / {'binding-final': 'sparse-binding.spv', 'transfer-final': 'sparse-transfer.spv', 'buffer-final': 'sparse-buffer.spv'}[suffix]), 'Changed shader: ' + suffix)
        artifacts.append({'path': str(path), 'sha256': sha(path)})
        return value

    regression = report('regression-final', 'probe-kosmickrisp-texel.py', True)
    check(regression['gpu_readback_cases'] == 1286 and regression['shader_rejection_cases'] == 2 and regression['sparse_address_lowering'] and regression['build'] == build, 'Incomplete ordinary regressions')
    sources(regression, 'test_source_sha256')
    for cache in regression['cache_checks']:
        logs(cache['modes'].values())

    fetch_path = base / 'kosmickrisp-sparse-fetch-final/verification.json'
    fetch = json.loads(fetch_path.read_text())
    child_runner = root / 'scripts/probe-kosmickrisp-sparse-fetch.py'
    check(fetch['driver_sha256'] == digest and fetch['runner_sha256'] == sha(root / 'scripts/probe-kosmickrisp-sparse-fetch-suite.py') and fetch['child_runner_sha256'] == sha(child_runner), 'Fetch matrix provenance')
    check(fetch['gpu_readback_cases'] == 672 and len(fetch['results']) == 21 and not fetch['sparse_features_advertised'], 'Incomplete fetch matrix')
    for record in fetch['results']:
        path = Path(record['path'])
        check(sha(path) == record['sha256'], 'Changed fetch report: ' + str(path))
        value = json.loads(path.read_text())
        check(value['driver_sha256'] == digest and value['runner_sha256'] == sha(child_runner) and value['gpu_readback_cases'] == 32 and value['recorded_before_binding'] and value['metal_validation'] and not value['vulkan_validation'] and not value['sparse_features_advertised'], 'Fetch child provenance')
        check(value['binary_sha256'] == sha(path.parent / 'texel-probe'), 'Changed fetch binary')
        sources(value)
        sources(value, 'shader_sha256')
        logs(value['results'])
    artifacts.append({'path': str(fetch_path), 'sha256': sha(fetch_path)})

    binding = report('binding-final', 'probe-kosmickrisp-sparse-fetch-binding.py', False)
    check(binding['gpu_readback_cases'] == 92 and binding['negative_test_groups'] == 10 and binding['overflow_descriptor_guard'] and binding['delayed_mapping_checks'] == 92 and sum(r['memory_values'] for r in binding['results']) == 11862544, 'Incomplete binding regressions')
    transfer = report('transfer-final', 'probe-kosmickrisp-sparse-fetch-transfer.py', False)
    check(transfer['gpu_readback_cases'] == 72 and transfer['compute_state_restoration'] and transfer['recorded_before_binding'] and sum(r['memory_values'] for r in transfer['results']) == 56641536, 'Incomplete transfer regressions')
    paging = report('buffer-final', 'probe-kosmickrisp-sparse-fetch-buffer.py', True)
    check(sum(r['cases'] for r in paging['results']) == 50 and sum(r['memory_values'] for r in paging['results']) == 7307312 and len(paging['feature_queries']) == 16, 'Incomplete paging regressions')
    for query in paging['feature_queries']:
        check(not any(query[name] for name in ('sparse_binding', 'sparse_buffer', 'sparse_image2d', 'sparse_aliasing', 'residency_feedback', 'filter_minmax')) and query['shader_min_lod'], 'Unexpected M1 sparse capabilities')
    vertex = report('vertex-final', 'probe-kosmickrisp-sparse-fetch-vertex.py', False)
    check(vertex['gpu_readback_cases'] == 288 and len(vertex['results']) == 24 and vertex['large_vertex_offset_guard'] and vertex['tagged_storage_references'] == ['vertex', 'fragment', 'tessellation_control', 'tessellation_evaluation', 'geometry'], 'Incomplete paged vertex regressions')
    for record in vertex['results']:
        check(sha(Path(record['log']).parent / 'texel-probe') == record['binary_sha256'], 'Changed paged vertex binary')
        sources(record, 'shader_sha256')
    for suffix, samples, values in (('interlock-pixel-final', 1, 32768), ('interlock-sample-final', 4, 131072)):
        interlock = report(suffix, 'probe-kosmickrisp-interlock.py', True)
        check(interlock['samples'] == samples and sum(r['cases'] for r in interlock['results']) == 16 and sum(r['memory_samples'] for r in interlock['results']) == values and interlock['pipeline_cache_round_trip'] and interlock['sparse_address_lowering'], 'Incomplete interlock regressions')

    wine_path = base / 'kosmickrisp-sparse-fetch-wine-final/summary.json'
    wine = json.loads(wine_path.read_text())
    check(len(wine['results']) == 1, 'Unexpected Wine results')
    result = wine['results'][0]
    required = ('tiled_resources=0 rovs=1 conservative_rasterization=0', 'PIXELS direct left=255,0,0 right=0,255,0 PASS', 'PIXELS indirect left=255,0,0 right=0,255,0 PASS', 'ROV samples=1 checked=512 expected=247 mismatches=0 PASS', 'ROV samples=4 checked=2048 expected=247 mismatches=0 PASS', 'BEDROCK_D3D12_12_1 unsupported', 'DIAGNOSTIC_INDIRECT_RENDER passed')
    check(result['exitCode'] == 0 and all(text in result['report'] for text in required) and result['runnerSha256'] == sha(root / 'scripts/probe-graphics.py') and result['experimentalKosmicKrisp'] == 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer', 'Incomplete Wine diagnostic')
    sources(result, 'probeSourceSha256')
    for component in result['components']:
        check(sha(component['path']) == component['sha256'], 'Changed Wine component: ' + component['path'])
    check(any(c['path'] == str(driver) and c['sha256'] == digest for c in result['components']), 'Wrong Wine driver')
    wine_log = wine_path.parent / 'dxvk-d3d12-wine.log'
    data = wine_log.read_text()
    check(str(driver) in data and 'Metal API Validation Enabled' in data and not any(t in data for t in ('Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')), 'Wine validation/driver mismatch')
    artifacts.append({'path': str(wine_path), 'sha256': sha(wine_path), 'diagnostics_sha256': sha(wine_log)})
    output = base / 'kosmickrisp-sparse-fetch-integration-verification.json'
    summary = {'driver_sha256': digest, 'patch_sha256': sha(patch), 'build_sha256': sha(build_path), 'patched_source_files': 39, 'shader_cache_abi': 64, 'native_gpu_cases': 2492, 'shader_rejection_cases': 2, 'wine_rov_values': 2560, 'reports': artifacts, 'default_off': True, 'sparse_features_advertised': False, 'dgc_conformance': False, 'interlock_conformance': False, 'minecraft_verified': False, 'feature_level_12_1': False, 'remaining_feature_level_gates': ['tiled_resources_tier_2', 'conservative_rasterization_tier_1'], 'audit_script_sha256': sha(Path(__file__)), 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    output.write_text(json.dumps(summary, indent=2) + '\n')
    print('Verified sparse-fetch driver, 39 patch files, 2492 native GPU cases, 2 rejection checks and 2560 Wine ROV values; Minecraft 12_1 remains unsupported.')


if __name__ == '__main__':
    main()
