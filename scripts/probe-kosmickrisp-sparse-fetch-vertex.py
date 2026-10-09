"""Verify private paged vertex fetching through native, tessellated and geometry draws."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    base = root / 'artifacts/graphics-investigation'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--icd', type=Path, default=base / 'kosmickrisp-sparse-fetch-local/kosmickrisp-local.json')
    parser.add_argument('--output', type=Path, default=base / 'kosmickrisp-sparse-fetch-vertex-final')
    args = parser.parse_args()
    icd, output = args.icd.resolve(), args.output.resolve()
    driver = (icd.parent / json.loads(icd.read_text())['ICD']['library_path']).resolve()
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for format_name in ('float32', 'half', 'snorm16', 'snorm8'):
        for stage, options in (('native', []), ('tessellation', ['--tessellation-dgc']), ('geometry', ['--geometry-dgc'])):
            folder = output / (format_name + '-' + stage)
            subprocess.run([sys.executable, str(root / 'scripts/probe-kosmickrisp-texel.py'), '--icd', str(icd), '--output', str(folder), '--sparse-stage-buffers', '--vertex-format', format_name, *options], check=True, stdout=subprocess.DEVNULL)
            for architecture in ('arm64', 'x86_64'):
                log = folder / (architecture + '.log')
                text = log.read_text()
                if text.count(' PASS\n') != 12 or any(t in text for t in ('FAIL', 'Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')) or 'Metal API Validation Enabled' not in text:
                    raise RuntimeError('Sparse vertex failure: ' + str(log))
                results.append({'format': format_name, 'stage': stage, 'architecture': architecture, 'cases': 12, 'log': str(log), 'sha256': sha(log), 'binary_sha256': sha(folder / 'texel-probe'), 'shader_sha256': {str(p): sha(p) for p in folder.glob('*.spv')}})
            print(format_name + ' ' + stage + ' 24 sparse vertex draws PASS', flush=True)
    source = base / 'mesa-kosmickrisp-fetch-source/src/kosmickrisp/vulkan'
    paths = list((root / 'tests').glob('kosmickrisp_dgc_*')) + [root / 'tests/kosmickrisp_texel_probe.c', root / 'scripts/probe-kosmickrisp-texel.py', *[source / n for n in ('kk_buffer.c', 'kk_nir_lower_sparse_buffer.c', 'kk_nir_lower_vbo.c', 'kk_shader.c', 'kk_cmd_draw.c', 'kk_cmd_generated.c')]]
    report = {'driver_sha256': sha(driver), 'runner_sha256': sha(Path(__file__)), 'source_sha256': {str(p): sha(p) for p in paths}, 'results': results, 'gpu_readback_cases': 288, 'metal_validation': True, 'vulkan_validation': False, 'sparse_features_advertised': False, 'recorded_before_binding': True, 'gpu_written_attributes': True, 'tagged_storage_references': ['vertex', 'fragment', 'tessellation_control', 'tessellation_evaluation', 'geometry'], 'page_boundary_vector_fetch': True, 'physical_mapping_rotated': True, 'unmapped_attribute_fetch': True, 'large_vertex_offset_guard': True, 'native_and_generated_draws': True, 'minecraft_verified': False, 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
