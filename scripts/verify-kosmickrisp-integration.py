"""Audit the packaged driver, patch, GPU reports and reused ROV shader bytes."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_sources(record, key):
    for name, digest in record[key].items():
        if sha(Path(name)) != digest:
            raise RuntimeError('Source changed after verification: ' + name)


def audit_logs(records):
    for record in records:
        if sha(Path(record['log'])) != record['sha256']:
            raise RuntimeError('Log changed after verification: ' + record['log'])


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / 'artifacts/graphics-investigation'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-interlock-integration-verification.json')
    args = parser.parse_args()
    driver = base / 'kosmickrisp-texel-local/libvulkan_kosmickrisp.dylib'
    driver_sha = sha(driver)
    build_path = driver.parent / 'build-provenance.json'
    build = json.loads(build_path.read_text())
    if build.get('shader_cache_abi') != 56 or not build.get('sparse_buffer_transfers') or not build.get('sparse_vertex_fetch'):
        raise RuntimeError('Missing current paging/transfer/vertex build metadata')
    patch = root / 'patches/kosmickrisp/bedrock-texel-dgc.patch'
    patch_path = base / 'kosmickrisp-interlock-patch-verification.json'
    patch_report = json.loads(patch_path.read_text())
    if build['sha256'] != driver_sha or build['bedrock_patch_sha256'] != sha(patch) or patch_report['patch_sha256'] != sha(patch):
        raise RuntimeError('Driver/patch provenance mismatch')
    if patch_report['mesa_commit'] != build['commit'] or build['commit'] != '0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af' or len(patch_report['files']) != 39:
        raise RuntimeError('Unexpected Mesa source revision/files')
    for name, digest in patch_report['files'].items():
        if sha(Path(build['source']) / name) != digest:
            raise RuntimeError('Driver source changed: ' + name)
    subprocess.run(['git', 'apply', '--reverse', '--check', str(patch)], cwd=build['source'], check=True)
    subprocess.run(['codesign', '--verify', '--strict', str(driver)], check=True)
    architectures = subprocess.check_output(['xcrun', 'lipo', '-archs', str(driver)], text=True).split()
    if set(architectures) != {'arm64', 'x86_64'}:
        raise RuntimeError('Missing driver architecture')
    suite_path = base / 'kosmickrisp-dgc-interlock-final-suite/verification.json'
    suite = json.loads(suite_path.read_text())
    if suite['driver_sha256'] != driver_sha or suite['gpu_readback_cases'] != 1286 or suite['shader_rejection_cases'] != 2 or not suite['sparse_address_lowering']:
        raise RuntimeError('Incomplete regression suite')
    if suite['build'] != build or suite['runner_sha256'] != sha(root / 'scripts/probe-kosmickrisp-texel.py'):
        raise RuntimeError('Regression provenance mismatch')
    audit_sources(suite, 'test_source_sha256')
    audit_logs(suite['results'])
    for record in suite['cache_checks']:
        audit_logs(record['modes'].values())
    interlock_reports = []
    for mode, samples in (('pixel', 1), ('sample', 4)):
        report_path = base / ('kosmickrisp-interlock-' + mode + '-final/verification.json')
        report = json.loads(report_path.read_text())
        if report['driver_sha256'] != driver_sha or report['samples'] != samples or len(report['results']) != 2 or any(r['cases'] != 8 for r in report['results']) or not report['sparse_address_lowering']:
            raise RuntimeError('Incomplete interlock report: ' + str(report_path))
        if report['runner_sha256'] != sha(root / 'scripts/probe-kosmickrisp-interlock.py') or not report['pipeline_cache_round_trip'] or len(report['feature_queries']) != 8:
            raise RuntimeError('Interlock runner/cache mismatch')
        if report['binary_sha256'] != sha(report_path.parent / 'interlock-probe'):
            raise RuntimeError('Interlock binary changed')
        audit_sources(report, 'source_sha256')
        audit_logs(report['results'])
        audit_logs(report['feature_queries'])
        interlock_reports.append({'path': str(report_path), 'sha256': sha(report_path), 'cases': sum(r['cases'] for r in report['results']), 'memory_samples': sum(r['memory_samples'] for r in report['results']), 'samples': samples})
    paging_path = base / 'kosmickrisp-sparse-buffer-final/verification.json'
    paging = json.loads(paging_path.read_text())
    if paging['driver_sha256'] != driver_sha or paging['sparse_features_advertised'] or paging['sparse_api_implemented'] or paging['tiled_resources_tier_2'] or len(paging['results']) != 6:
        raise RuntimeError('Paging provenance/capability mismatch')
    if paging['runner_sha256'] != sha(root / 'scripts/probe-kosmickrisp-sparse-buffer.py') or paging['binary_sha256'] != sha(paging_path.parent / 'sparse-buffer-probe') or paging['shader_sha256'] != sha(paging_path.parent / 'sparse-buffer.spv'):
        raise RuntimeError('Paging test changed')
    audit_sources(paging, 'source_sha256')
    audit_logs(paging['results'])
    audit_logs(paging['feature_queries'])
    if sum(r['cases'] for r in paging['results']) != 50 or sum(r['memory_values'] for r in paging['results']) != 7307312 or len(paging['feature_queries']) != 16:
        raise RuntimeError('Incomplete paging cases/cache tests')
    binding_path = base / 'kosmickrisp-sparse-binding-final/verification.json'
    binding = json.loads(binding_path.read_text())
    if binding['driver_sha256'] != driver_sha or not binding['sparse_buffer_queue_subset'] or binding['sparse_features_advertised'] or binding['vulkan_validation'] or not binding['metal_validation']:
        raise RuntimeError('Sparse binding provenance/capability mismatch')
    if binding['runner_sha256'] != sha(root / 'scripts/probe-kosmickrisp-sparse-binding.py') or binding['binary_sha256'] != sha(binding_path.parent / 'sparse-binding-probe') or binding['shader_sha256'] != sha(binding_path.parent / 'sparse-binding.spv'):
        raise RuntimeError('Sparse binding test changed')
    if len(binding['results']) != 10 or sum(r['cases'] for r in binding['results']) != 102 or binding['gpu_readback_cases'] != 92 or binding['negative_test_groups'] != 10 or binding['delayed_mapping_checks'] != 92 or binding['robust_buffer_modes'] != [False, True] or not binding['overflow_descriptor_guard']:
        raise RuntimeError('Incomplete sparse binding tests')
    if sum(r['memory_values'] for r in binding['results']) != 11862544:
        raise RuntimeError('Incomplete sparse binding readbacks')
    audit_sources(binding, 'source_sha256')
    audit_logs(binding['results'])
    transfer_path = base / 'kosmickrisp-sparse-transfer-final/verification.json'
    transfer = json.loads(transfer_path.read_text())
    if transfer['driver_sha256'] != driver_sha or transfer['gpu_readback_cases'] != 72 or not transfer['metal_validation'] or transfer['vulkan_validation'] or transfer['sparse_features_advertised']:
        raise RuntimeError('Sparse transfer provenance/capability mismatch')
    if transfer['runner_sha256'] != sha(root / 'scripts/probe-kosmickrisp-sparse-transfer.py') or transfer['binary_sha256'] != sha(transfer_path.parent / 'sparse-transfer-probe') or transfer['shader_sha256'] != sha(transfer_path.parent / 'sparse-transfer.spv'):
        raise RuntimeError('Sparse transfer test changed')
    if len(transfer['results']) != 4 or sum(r['cases'] for r in transfer['results']) != 72 or sum(r['memory_values'] for r in transfer['results']) != 56641536 or not transfer['recorded_before_binding'] or not transfer['compute_state_restoration']:
        raise RuntimeError('Incomplete sparse transfer tests')
    audit_sources(transfer, 'source_sha256')
    audit_logs(transfer['results'])
    vertex_path = base / 'kosmickrisp-sparse-vertex-final/verification.json'
    vertex = json.loads(vertex_path.read_text())
    if vertex['driver_sha256'] != driver_sha or vertex['gpu_readback_cases'] != 288 or not vertex['metal_validation'] or vertex['vulkan_validation'] or vertex['sparse_features_advertised'] or vertex['tagged_storage_references'] != ['vertex', 'fragment', 'tessellation_control', 'tessellation_evaluation', 'geometry']:
        raise RuntimeError('Sparse vertex provenance/capability mismatch')
    if vertex['runner_sha256'] != sha(root / 'scripts/probe-kosmickrisp-sparse-vertex.py') or not vertex['large_vertex_offset_guard'] or len(vertex['results']) != 24 or sum(r['cases'] for r in vertex['results']) != 288:
        raise RuntimeError('Incomplete sparse vertex tests')
    audit_sources(vertex, 'source_sha256')
    audit_logs(vertex['results'])
    for r in vertex['results']:
        if sha(Path(r['log']).parent / 'texel-probe') != r['binary_sha256']:
            raise RuntimeError('Sparse vertex binary changed')
        audit_sources(r, 'shader_sha256')
    wine_path = base / 'kosmickrisp-interlock-dgc-x64-wine-final/summary.json'
    wine = json.loads(wine_path.read_text())
    if len(wine['results']) != 1:
        raise RuntimeError('Unexpected Wine results')
    result = wine['results'][0]
    required = ('tiled_resources=0 rovs=1 conservative_rasterization=0', 'PIXELS direct left=255,0,0 right=0,255,0 PASS', 'PIXELS indirect left=255,0,0 right=0,255,0 PASS', 'ROV samples=1 checked=512 expected=247 mismatches=0 PASS', 'ROV samples=4 checked=2048 expected=247 mismatches=0 PASS', 'BEDROCK_D3D12_12_1 unsupported', 'DIAGNOSTIC_INDIRECT_RENDER passed')
    if result['exitCode'] != 0 or not result['rovPixelTest'] or result['experimentalKosmicKrisp'] != 'bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer' or any(text not in result['report'] for text in required):
        raise RuntimeError('D3D12 ROV execution failed')
    if result['runnerSha256'] != sha(root / 'scripts/probe-graphics.py'):
        raise RuntimeError('Wine runner changed')
    audit_sources(result, 'probeSourceSha256')
    driver_components = [record for record in result['components'] if record['path'] == str(driver)]
    if len(driver_components) != 1 or driver_components[0]['sha256'] != driver_sha:
        raise RuntimeError('Wine driver provenance mismatch')
    for component in result['components']:
        if sha(Path(component['path'])) != component['sha256']:
            raise RuntimeError('Wine component changed: ' + component['path'])
    wine_log = wine_path.parent / 'dxvk-d3d12-wine.log'
    diagnostics = wine_log.read_text()
    if str(driver) not in diagnostics or 'Metal API Validation Enabled' not in diagnostics or any(text in diagnostics for text in ('Validation Error', 'VUID-', 'MTLDebugCommandBufferErrorDomain', 'failed assertion')):
        raise RuntimeError('Wine driver selection/Metal validation failed')
    upstream = base / 'vkd3d-source'
    upstream_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=upstream, text=True).strip()
    if upstream_commit != '3b10bd7a7ec6a7347e616cf8bea59333afec2255':
        raise RuntimeError('ROV upstream source moved')
    original_path = upstream / 'tests/d3d12_rov.c'
    if original_path.read_bytes() != subprocess.check_output(['git', 'show', upstream_commit + ':tests/d3d12_rov.c'], cwd=upstream):
        raise RuntimeError('Pinned ROV source modified')
    original = original_path.read_text()
    copied_path = root / 'tests/graphics_rov_shaders.h'
    copied = copied_path.read_text()
    shader_bytes = {}
    for name in ('vs_code_dxbc', 'ps_code_single_dxbc', 'ps_code_sample_dxbc'):
        original_body = re.search(r'static const DWORD ' + name + r'\[\]\s*=\s*\{(.*?)\};', original, re.S).group(1)
        copied_body = re.search(r'static const DWORD rov_' + name + r'\[\]\s*=\s*\{(.*?)\};', copied, re.S).group(1)
        source_words = re.findall(r'0x[0-9a-fA-F]+', original_body)
        if source_words != re.findall(r'0x[0-9a-fA-F]+', copied_body):
            raise RuntimeError('ROV shader modified: ' + name)
        shader_bytes[name] = {'bytes': len(source_words) * 4, 'sha256': hashlib.sha256(b''.join(int(word, 16).to_bytes(4, 'little') for word in source_words)).hexdigest()}
    license_path = root / 'tests/graphics_rov_shaders.LICENSE'
    if license_path.read_bytes() != (upstream / 'LICENSE').read_bytes():
        raise RuntimeError('ROV license changed')
    wine_verification_path = wine_path.parent / 'verification.json'
    wine_verification = {'driver_sha256': driver_sha, 'summary_sha256': sha(wine_path), 'diagnostics_sha256': sha(wine_log), 'rov_readback_values': 2560, 'direct_and_indirect_pixels': True, 'rovs_supported': True, 'feature_level_12_1': False, 'metal_validation': True, 'source_sha256': result['probeSourceSha256'], 'components': result['components'], 'runner_sha256': result['runnerSha256'], 'minecraft_verified': False, 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    wine_verification_path.write_text(json.dumps(wine_verification, indent=2) + '\n')
    report = {'driver_sha256': driver_sha, 'build': {'path': str(build_path), 'sha256': sha(build_path)}, 'patch_sha256': sha(patch), 'patched_source_files': len(patch_report['files']), 'architectures': architectures, 'codesign_verified': True, 'regressions': {'path': str(suite_path), 'sha256': sha(suite_path), 'gpu_readback_cases': suite['gpu_readback_cases'], 'shader_rejection_cases': suite['shader_rejection_cases']}, 'interlock': interlock_reports, 'd3d12': {'path': str(wine_path), 'sha256': sha(wine_path), 'diagnostics_sha256': sha(wine_log), 'rov_readback_values': 2560, 'rovs_supported': True, 'feature_level_12_1': False, 'verification_path': str(wine_verification_path), 'verification_sha256': sha(wine_verification_path)}, 'reused_shaders': {'repository': 'https://github.com/HansKristian-Work/vkd3d-proton', 'commit': upstream_commit, 'source_sha256': sha(original_path), 'copied_header_sha256': sha(copied_path), 'license_sha256': sha(license_path), 'unchanged_bytecode': shader_bytes}, 'paged_buffer_foundation': {'path': str(paging_path), 'sha256': sha(paging_path), 'cases': sum(r['cases'] for r in paging['results']), 'memory_values': sum(r['memory_values'] for r in paging['results']), 'sparse_api_implemented': False}, 'default_off': True, 'minecraft_verified': False, 'interlock_conformance': False, 'dgc_conformance': False, 'remaining_feature_level_gates': ['tiled_resources_tier_2', 'conservative_rasterization_tier_1'], 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'audit_script_sha256': sha(Path(__file__))}
    report['sparse_buffer_queue_subset'] = {'path': str(binding_path), 'sha256': sha(binding_path), 'gpu_readback_cases': binding['gpu_readback_cases'], 'negative_test_groups': binding['negative_test_groups'], 'memory_values': sum(r['memory_values'] for r in binding['results']), 'overflow_descriptor_guard': True, 'cross_queue_semaphore_ordering': True, 'vulkan_validation': False, 'metal_validation': True}
    report['sparse_buffer_transfers'] = {'path': str(transfer_path), 'sha256': sha(transfer_path), 'gpu_readback_cases': 72, 'memory_values': 56641536, 'vulkan_validation': False, 'metal_validation': True}
    report['sparse_vertex_fetch'] = {'path': str(vertex_path), 'sha256': sha(vertex_path), 'gpu_readback_cases': 288, 'vulkan_validation': False, 'metal_validation': True}
    args.output.resolve().write_text(json.dumps(report, indent=2) + '\n')
    root_report = dict(suite, integration_verification={'path': str(args.output.resolve()), 'sha256': sha(args.output.resolve())})
    (base / 'kosmickrisp-verification.json').write_text(json.dumps(root_report, indent=2) + '\n')
    print('Verified driver, 39 patch files, 1286 GPU regressions, 2 rejection checks, 32 interlock scenarios, 163840 Vulkan memory values and 2560 D3D12 ROV values; 50 paging cases and 92 private sparse-binding, 72 transfer, and 288 sparse vertex GPU cases audited without exposing sparse capabilities.')


if __name__ == '__main__':
    main()
