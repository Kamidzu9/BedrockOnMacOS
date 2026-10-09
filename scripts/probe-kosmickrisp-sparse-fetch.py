"""Verify private sparse native and generated fetches using GPU readback."""
import argparse
import json
import os
from pathlib import Path
import subprocess


def main():
    root = Path(__file__).resolve().parents[1]
    investigation = root / 'artifacts/graphics-investigation'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--icd', type=Path, default=investigation / 'kosmickrisp-sparse-fetch-local/kosmickrisp-local.json')
    parser.add_argument('--sdk', type=Path, default=investigation / 'kosmickrisp/sdk/macOS')
    parser.add_argument('--output', type=Path, default=investigation / 'kosmickrisp-sparse-fetch-probe')
    parser.add_argument('--dgc', action='store_true', help='Test the experimental GPU-generated root-CBV dispatch path')
    parser.add_argument('--graphics-dgc', action='store_true', help='Test GPU-generated root-CBV draws and pixel readback')
    parser.add_argument('--validate', action='store_true', help='Enable Khronos Vulkan validation and fail on validation errors')
    parser.add_argument('--sparse-addresses', action='store_true', help='Run regressions with private paged-buffer address lowering enabled')
    parser.add_argument('--debug-msl', action='store_true', help='Include generated Metal shader source in probe logs')
    parser.add_argument('--indexed-dgc', action='store_true', help='Test indexed GPU-generated root-CBV draws')
    parser.add_argument('--vertex-dgc', action='store_true', help='Test GPU-generated vertex buffer addresses, sizes and strides')
    parser.add_argument('--sparse-vertex', action='store_true', help='Test private sparse vertex buffers recorded before GPU remapping')
    parser.add_argument('--sparse-stage-buffers', action='store_true', help='Verify tagged physical storage references in all active graphics stages')
    parser.add_argument('--vertex-format', choices=('float32', 'half', 'snorm16', 'snorm8'), default='float32')
    parser.add_argument('--sequence-dgc', action='store_true', help='Verify sequence-index tokens and preserved push constant ranges')
    parser.add_argument('--state-dgc', action='store_true', help='Snapshot a separate state command buffer and reset it before execution')
    parser.add_argument('--suite', action='store_true', help='Run all texel and DGC GPU regressions and save a checksum-linked report')
    parser.add_argument('--geometry-suite', action='store_true', help='Run geometry and ALL_GRAPHICS layout regressions with a checksum-linked report')
    parser.add_argument('--base-dgc', action='store_true', help='Verify generated dispatches clear a previous nonzero dispatch base')
    parser.add_argument('--index-binding-dgc', action='store_true', help='Test GPU-selected index-buffer addresses, widths and view bounds')
    parser.add_argument('--dxgi-index', action='store_true', help='Use D3D12/DXGI index format encodings in the index token')
    parser.add_argument('--uint8-index', action='store_true', help='Use an 8-bit generated index buffer alongside a 32-bit one')
    parser.add_argument('--execution-set-dgc', action='store_true', help='Verify GPU-selected pipelines, execution-set updates and shader restoration')
    parser.add_argument('--execution-order-dgc', action='store_true', help='Verify selected pipelines preserve sequence order with overlapping draws')
    parser.add_argument('--tessellation-dgc', action='store_true', help='Verify generated draws through tessellation control/evaluation stages')
    parser.add_argument('--geometry-dgc', action='store_true', help='Verify generated draws through geometry shader emulation')
    parser.add_argument('--geometry-dynamic', action='store_true', help='Verify data-dependent geometry output counts')
    parser.add_argument('--geometry-points', action='store_true', help='Verify geometry output changes input triangles into points')
    parser.add_argument('--geometry-lines', action='store_true', help='Verify geometry output changes input triangles into lines')
    parser.add_argument('--geometry-store', action='store_true', help='Verify side-effecting geometry shaders are explicitly rejected')
    parser.add_argument('--geometry-instanced', action='store_true', help='Verify two geometry shader invocations per input primitive')
    parser.add_argument('--geometry-empty', action='store_true', help='Verify data-dependent geometry shaders emitting zero vertices')
    parser.add_argument('--geometry-layers', action='store_true', help='Verify geometry shader array-layer routing')
    parser.add_argument('--all-graphics-dgc', action='store_true', help='Use the ALL_GRAPHICS layout stage mask requested by vkd3d')
    parser.add_argument('--compute-fetch', action='store_true')
    parser.add_argument('--index-width', choices=('16', '32', '8'), default='16')
    args = parser.parse_args()
    if not args.compute_fetch and not args.graphics_dgc and not args.indexed_dgc and not args.vertex_dgc and not args.index_binding_dgc and not args.tessellation_dgc and not args.geometry_dgc and not args.all_graphics_dgc:
        parser.error('Sparse fetch mode requires graphics')
    if args.validate or args.suite or args.geometry_suite or args.sparse_vertex or args.sparse_stage_buffers:
        parser.error('Standalone private sparse fetch mode only')
    args.sparse_addresses = True
    args.indexed_dgc = not args.compute_fetch
    args.dgc = True
    args.uint8_index = args.uint8_index or args.index_width == '8'
    fetch_macros = ['-DFETCH_INDEX32=1'] if args.index_width == '32' else ['-DFETCH_INDEX8=1'] if args.index_width == '8' else []
    args.sparse_vertex = args.sparse_vertex or args.sparse_stage_buffers
    stage_macros = ['-DSPARSE_STAGE_BUFFERS=1'] if args.sparse_stage_buffers else []
    if args.sparse_vertex and (args.validate or args.index_binding_dgc or args.suite or args.geometry_suite):
        parser.error('Private sparse vertex tests require standalone mode without Vulkan sparse feature validation')
    args.vertex_dgc = args.vertex_dgc or args.sparse_vertex
    args.sparse_addresses = args.sparse_addresses or args.sparse_vertex
    vertex_macros = [] if args.vertex_format == 'float32' else ['-DVERTEX_' + args.vertex_format.upper() + '=1']
    args.suite = args.suite or args.geometry_suite
    args.execution_set_dgc = args.execution_set_dgc or args.execution_order_dgc
    args.geometry_dgc = args.geometry_dgc or args.geometry_dynamic or args.geometry_instanced or args.geometry_empty or args.geometry_layers or args.geometry_store or args.geometry_points or args.geometry_lines
    args.graphics_dgc = args.graphics_dgc or args.execution_order_dgc or args.tessellation_dgc or args.geometry_dgc or args.all_graphics_dgc
    if (args.tessellation_dgc or args.geometry_dgc) and args.index_binding_dgc:
        parser.error('GPU-selected index bindings are not implemented for emulated vertex stages')
    if args.uint8_index and args.dxgi_index:
        parser.error('DXGI mode supports 16-bit and 32-bit index buffers')
    args.indexed_dgc = args.indexed_dgc or args.index_binding_dgc
    args.graphics_dgc = args.graphics_dgc or args.indexed_dgc or args.vertex_dgc
    args.dgc = args.dgc or args.graphics_dgc or args.sequence_dgc or args.state_dgc or args.base_dgc or args.execution_set_dgc
    sdk, icd, output = (p.resolve() for p in (args.sdk, args.icd, args.output))
    manifest = json.loads(icd.read_text())
    driver = (icd.parent / manifest['ICD']['library_path']).resolve()
    if not driver.is_file():
        parser.error('Missing Vulkan driver')
    output.mkdir(parents=True, exist_ok=True)
    probe = output / 'texel-probe'
    for format_name in (() if args.dgc else ('r8ui', 'r16ui', 'r32ui', 'rg32ui', 'rgba32ui')):
        options = ['-DOUTPUT_FORMAT=' + format_name]
        if format_name == 'r32ui':
            options += ['-DHAS_ATOMICS=1']
        subprocess.run(['glslangValidator', '-V', *options, str(root / 'tests/kosmickrisp_texel_probe.comp'),
                        '-o', str(output / (format_name + '.spv'))], check=True)
    if args.dgc:
        for stage in ('producer', 'consumer'):
            subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2',
                            *(['-DFETCH_SHADER_INDICES=1', *fetch_macros] if args.graphics_dgc and stage == 'producer' else []),
                            *(['-DDRAW=1'] if args.graphics_dgc and stage == 'producer' else []),
                            *(['-DDRAW_INDEXED=1'] if args.indexed_dgc and stage == 'producer' else []),
                            *(['-DDRAW_VERTEX_BUFFER=1', *vertex_macros] if args.vertex_dgc and stage == 'producer' else []),
                            *(['-DDRAW_INDEX_BINDING=1'] if args.index_binding_dgc and stage == 'producer' else []),
                            *(['-DDXGI_INDEX_MODE=1'] if args.dxgi_index and stage == 'producer' else []),
                            *(['-DUINT8_INDEX_MODE=1'] if args.uint8_index and stage == 'producer' else []),
                            *(['-DDGC_EXECUTION_SET=1'] if args.execution_set_dgc and stage == 'producer' else []),
                            *(['-DSEQUENCE_INDEX=1'] if args.sequence_dgc and stage == 'consumer' else []),
                            *(['-DDISPATCH_BASE=1'] if args.base_dgc and stage == 'consumer' else []),
                            str(root / ('tests/kosmickrisp_sparse_fetch_producer.comp' if stage == 'producer' else 'tests/kosmickrisp_dgc_consumer.comp')),
                            '-o', str(output / ('dgc-' + stage + '.spv'))], check=True)
        if args.execution_set_dgc:
            subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2',
                '-DALTERNATIVE_PIPELINE=1',
                *(['-DSEQUENCE_INDEX=1'] if args.sequence_dgc else []),
                *(['-DDISPATCH_BASE=1'] if args.base_dgc else []),
                str(root / 'tests/kosmickrisp_dgc_consumer.comp'),
                '-o', str(output / 'dgc-consumer-alternative.spv')], check=True)
    if args.graphics_dgc:
        for stage, suffix in (('vertex', 'vert'), ('fragment', 'frag')):
            subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2', *stage_macros,
                *(['-DDRAW_VERTEX_BUFFER=1'] if args.vertex_dgc and stage == 'vertex' else []),
                *(['-DDRAW_INDEX_BINDING=1'] if args.index_binding_dgc and stage == 'vertex' else []),
                str(root / ('tests/kosmickrisp_dgc_' + stage + '.' + suffix)),
                '-o', str(output / ('dgc-' + stage + '.spv'))], check=True)
        if args.execution_set_dgc:
            subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2',
                '-DALTERNATIVE_PIPELINE=1', str(root / 'tests/kosmickrisp_dgc_fragment.frag'),
                '-o', str(output / 'dgc-fragment-alternative.spv')], check=True)
        if args.tessellation_dgc:
            for stage, suffix in (('control', 'tesc'), ('eval', 'tese')):
                subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2',
                    str(root / ('tests/kosmickrisp_dgc_tess_' + stage + '.' + suffix)),
                    '-o', str(output / ('dgc-tess-' + stage + '.spv'))], check=True)
        if args.geometry_dgc:
            subprocess.run(['glslangValidator', '-V', '--target-env', 'vulkan1.2',
                *(['-DDGC_GEOMETRY_DYNAMIC=1'] if args.geometry_dynamic else []),
                *(['-DDGC_GEOMETRY_INSTANCED=1'] if args.geometry_instanced else []),
                *(['-DDGC_GEOMETRY_EMPTY=1'] if args.geometry_empty else []),
                *(['-DDGC_GEOMETRY_STORE=1'] if args.geometry_store else []),
                *(['-DDGC_GEOMETRY_POINTS=1'] if args.geometry_points else []),
                *(['-DDGC_GEOMETRY_LINES=1'] if args.geometry_lines else []),
                *(['-DDGC_GEOMETRY_LAYERS=1'] if args.geometry_layers else []),
                str(root / 'tests/kosmickrisp_dgc_geometry.geom'),
                '-o', str(output / 'dgc-geometry.spv')], check=True)
    subprocess.run(['xcrun', 'clang', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-arch', 'arm64', '-arch', 'x86_64', '-mmacosx-version-min=26.0',
                    *fetch_macros,
                    *(['-DDRAW_INDEXED=1'] if args.indexed_dgc else []),
                    *(['-DDRAW_VERTEX_BUFFER=1', *vertex_macros] if args.vertex_dgc else []),
                    *(['-DSPARSE_VERTEX_BUFFER=1'] if args.sparse_vertex else []),
                    *stage_macros,
                    *(['-DSEQUENCE_INDEX=1'] if args.sequence_dgc else []),
                    *(['-DSEPARATE_STATE=1'] if args.state_dgc else []),
                    *(['-DDISPATCH_BASE=1'] if args.base_dgc else []),
                    *(['-DDRAW_INDEX_BINDING=1'] if args.index_binding_dgc else []),
                    *(['-DDXGI_INDEX_MODE=1'] if args.dxgi_index else []),
                    *(['-DUINT8_INDEX_MODE=1'] if args.uint8_index else []),
                    *(['-DDGC_EXECUTION_SET=1'] if args.execution_set_dgc else []),
                    *(['-DDGC_EXECUTION_ORDER=1'] if args.execution_order_dgc else []),
                    *(['-DDGC_TESSELLATION=1'] if args.tessellation_dgc else []),
                    *(['-DDGC_GEOMETRY=1'] if args.geometry_dgc else []),
                    *(['-DDGC_GEOMETRY_EMPTY=1'] if args.geometry_empty else []),
                    *(['-DDGC_GEOMETRY_STORE=1'] if args.geometry_store else []),
                    *(['-DDGC_GEOMETRY_POINTS=1'] if args.geometry_points else []),
                    *(['-DDGC_GEOMETRY_LAYERS=1'] if args.geometry_layers else []),
                    *(['-DDGC_ALL_GRAPHICS=1'] if args.all_graphics_dgc else []),
                    '-I' + str(sdk / 'include'), str(root / ('tests/kosmickrisp_sparse_fetch_probe.c' if args.graphics_dgc else 'tests/kosmickrisp_sparse_fetch_compute_probe.c' if args.dgc else 'tests/kosmickrisp_texel_probe.c')),
                    '-L' + str(sdk / 'lib'), '-lvulkan', '-Wl,-rpath,' + str(sdk / 'lib'),
                    '-o', str(probe)], check=True)
    env = dict(os.environ)
    env['VK_DRIVER_FILES'] = str(icd)
    env['VK_ICD_FILENAMES'] = str(icd)
    env['DYLD_LIBRARY_PATH'] = str(driver.parent)
    env['MTL_DEBUG_LAYER'] = '1'
    if args.debug_msl:
        env['MESA_KK_DEBUG'] = 'msl'
    env['MESA_KK_EXPERIMENTAL'] = ','.join(name for enabled, name in ((args.dgc, 'bedrock_dgc'), (args.sparse_addresses, 'bedrock_sparse_buffer')) if enabled)
    if args.validate:
        env['VK_LAYER_PATH'] = str(sdk / 'share/vulkan/explicit_layer.d')
        env['VK_INSTANCE_LAYERS'] = 'VK_LAYER_KHRONOS_validation'
    failures = []
    for arch in ('arm64', 'x86_64'):
        log = output / (arch + '.log')
        environment = [argument for key in ('VK_DRIVER_FILES', 'VK_ICD_FILENAMES', 'DYLD_LIBRARY_PATH', 'MTL_DEBUG_LAYER')
                       for argument in ('-e', key + '=' + env[key])]
        environment += ['-e', 'MESA_KK_EXPERIMENTAL=' + env['MESA_KK_EXPERIMENTAL']]
        if args.debug_msl:
            environment += ['-e', 'MESA_KK_DEBUG=msl']
        if args.validate:
            environment += [argument for key in ('VK_LAYER_PATH', 'VK_INSTANCE_LAYERS') for argument in ('-e', key + '=' + env[key])]
        with log.open('w') as stream:
            result = subprocess.run(['arch', '-' + arch, *environment, str(probe), str(output)],
                                    env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=300 if args.sparse_addresses else 60)
        print(log.read_text(), end='')
        print(arch + ' exit=' + str(result.returncode))
        if result.returncode or (args.validate and ('Validation Error' in log.read_text() or 'VUID-' in log.read_text())):
            failures.append(arch)
    if failures:
        raise SystemExit('GPU readback failed: ' + ', '.join(failures))

    import datetime
    import hashlib
    def sha(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    source = Path(json.loads((driver.parent / 'build-provenance.json').read_text())['source'])
    paths = [root / 'tests/kosmickrisp_sparse_fetch_probe.c', root / 'tests/kosmickrisp_sparse_fetch_compute_probe.c', root / 'tests/kosmickrisp_sparse_fetch_helpers.h', root / 'tests/kosmickrisp_sparse_fetch_producer.comp', *list((root / 'tests').glob('kosmickrisp_dgc_*')), root / 'tests/kosmickrisp_texel_probe.c']
    paths += [source / 'src/kosmickrisp/vulkan' / name for name in ('kk_buffer.c', 'kk_cmd_buffer.h', 'kk_cmd_copy.c', 'kk_cmd_dispatch.c', 'kk_cmd_draw.c', 'kk_cmd_generated.c', 'kk_physical_device.c')]
    records = []
    for architecture in ('arm64', 'x86_64'):
        log = output / (architecture + '.log')
        data = log.read_text()
        if data.count(' PASS\n') != 16 or 'Metal API Validation Enabled' not in data or any(token in data for token in ('FAIL', 'Validation Error', 'VUID-', 'failed assertion', 'MTLDebugCommandBufferErrorDomain')):
            raise RuntimeError('Incomplete sparse fetch readback: ' + str(log))
        records.append({'architecture': architecture, 'cases': 16, 'log': str(log), 'sha256': sha(log)})
    report = {'driver_sha256': sha(driver), 'runner_sha256': sha(Path(__file__)), 'binary_sha256': sha(probe), 'source_sha256': {str(path): sha(path) for path in paths}, 'shader_sha256': {str(path): sha(path) for path in output.glob('*.spv')}, 'results': records, 'gpu_readback_cases': 32, 'compute': args.compute_fetch, 'index_width': None if args.compute_fetch else int(args.index_width), 'metal_validation': True, 'vulkan_validation': False, 'sparse_features_advertised': False, 'recorded_before_binding': True, 'gpu_written_indices': not args.compute_fetch, 'minecraft_verified': False, 'verified_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    (output / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
