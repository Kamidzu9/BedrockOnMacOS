"""Build Mesa KosmicKrisp for ARM64 and x64 Wine, using native shader generators."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


@contextmanager
def sdk_alias(sdk):
    identity = hashlib.sha256(str(sdk).encode()).hexdigest()[:16]
    directory = Path('/private/tmp') / ('bedrock-kk-sdk-' + identity)
    directory.mkdir(parents=True, exist_ok=True)
    alias = directory / 'sdk'
    if alias.is_symlink():
        if alias.resolve() != sdk:
            raise RuntimeError('SDK alias points to an unexpected directory')
    else:
        alias.symlink_to(sdk, target_is_directory=True)
    yield alias


def main():
    root = Path(__file__).resolve().parents[1]
    investigation = root / 'artifacts/graphics-investigation'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=investigation / 'mesa-kosmickrisp-source')
    parser.add_argument('--sdk', type=Path, default=investigation / 'kosmickrisp/sdk/macOS')
    parser.add_argument('--output', type=Path, default=investigation / 'kosmickrisp-texel-local')
    parser.add_argument('--patch', type=Path, default=root / 'patches/kosmickrisp/bedrock-texel-dgc.patch')
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--no-patch', action='store_true', help='Build the supplied source without applying the private Bedrock patch')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('--jobs must be positive')
    source, sdk, output = (p.resolve() for p in (args.source, args.sdk, args.output))
    if not (source / 'src/kosmickrisp/meson.build').is_file():
        parser.error('Missing Mesa source checkout')
    if not (sdk / 'lib/pkgconfig/SPIRV-Tools.pc').is_file():
        parser.error('Missing Vulkan SDK static SPIRV-Tools')
    patch = args.patch.resolve()
    commit = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if not args.no_patch:
        if commit != '0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af':
            parser.error('The private Bedrock patch requires Mesa commit 0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af')
        already = subprocess.run(['git', '-C', str(source), 'apply', '--reverse', '--check', str(patch)], capture_output=True)
        if already.returncode:
            subprocess.run(['git', '-C', str(source), 'apply', '--check', str(patch)], check=True)
            subprocess.run(['git', '-C', str(source), 'apply', str(patch)], check=True)
    output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join(filter(None, [str(investigation / 'build-tools'), env.get('PYTHONPATH')]))
    env['PATH'] = os.pathsep.join(['/opt/homebrew/opt/llvm/bin', env.get('PATH', '')])
    common = ['--buildtype=debug', '-Dplatforms=macos', '-Dvulkan-drivers=kosmickrisp',
              '-Dgallium-drivers=', '-Dopengl=false', '-Dzstd=disabled', '--prefer-static']
    meson = [sys.executable, '-m', 'mesonbuild.mesonmain']
    with sdk_alias(sdk) as alias:
        pc_path = str(alias / 'lib/pkgconfig')
        env['PKG_CONFIG_PATH'] = pc_path
        for arch in ('arm64', 'x64'):
            build = output / ('build-' + arch)
            options = [*common, '-Dpkg_config_path=' + pc_path,
                       '--native-file', str(root / 'scripts/kosmickrisp-native.ini')]
            if arch == 'x64':
                native = output / 'build-arm64'
                env['PATH'] = os.pathsep.join([str(native / p) for p in
                    ('src/compiler/clc', 'src/compiler/spirv', 'src/kosmickrisp/clc')] + [env['PATH']])
                options += ['--cross-file', str(root / 'scripts/kosmickrisp-x64.ini'),
                            '-Dmesa-clc=system', '-Dprecomp-compiler=system', '-Dllvm=disabled']
            if (build / 'meson-private/coredata.dat').is_file():
                options += ['--clearcache', '--reconfigure']
            with (output / (arch + '-configure.log')).open('w') as log:
                subprocess.run([*meson, 'setup', str(build), str(source), *options],
                               env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            print('Configured ' + arch, flush=True)
            with (output / (arch + '-build.log')).open('w') as log:
                subprocess.run(['ninja', '-C', str(build), '-j', str(args.jobs)],
                               env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            print('Built ' + arch, flush=True)
        library = output / 'libvulkan_kosmickrisp.dylib'
        libraries = [output / ('build-' + arch) / 'src/kosmickrisp/vulkan/libvulkan_kosmickrisp.dylib'
                     for arch in ('arm64', 'x64')]
        subprocess.run(['xcrun', 'lipo', '-create', *map(str, libraries), '-output', str(library)], check=True)
        subprocess.run(['codesign', '--force', '--sign', '-', str(library)], check=True)
    generated = output / 'build-arm64/src/kosmickrisp/vulkan/kosmickrisp_mesa_devenv_icd.aarch64.json'
    manifest = json.loads(generated.read_text())
    manifest['ICD']['library_path'] = './libvulkan_kosmickrisp.dylib'
    (output / 'kosmickrisp-local.json').write_text(json.dumps(manifest, indent=2) + '\n')
    identity_source = (source / 'src/kosmickrisp/vulkan/kk_physical_device.c').read_text()
    identity = re.search(r'\(KK_EXPERIMENTAL\(BEDROCK_DGC\) != 0\) \| (\d+) \|', identity_source)
    cache_abi = int(identity.group(1)) if identity else None
    native_fetch = 'kk_materialize_sparse_address' in (source / 'src/kosmickrisp/vulkan/kk_cmd_draw.c').read_text()
    provenance = {'source': str(source), 'commit': subprocess.check_output(
        ['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip(),
        'source_changes': subprocess.check_output(['git', '-C', str(source), 'status', '--porcelain'], text=True),
        'architectures': ['arm64', 'x86_64'], 'sha256': hashlib.sha256(library.read_bytes()).hexdigest(),
        'sdk': str(sdk), 'bedrock_patch_sha256': None if args.no_patch else hashlib.sha256(patch.read_bytes()).hexdigest(),
        'experimental_dgc': not args.no_patch, 'dgc_opt_in': 'MESA_KK_EXPERIMENTAL=bedrock_dgc',
        'c_objc_compiler': 'Xcode clang (xcrun)', 'dgc_conformance': False,
        'interlock_opt_in': 'MESA_KK_EXPERIMENTAL=bedrock_interlock',
        'interlock_conformance': False,
        'sparse_buffer_opt_in': 'MESA_KK_EXPERIMENTAL=bedrock_sparse_buffer',
        'sparse_api_implemented': False, 'sparse_buffer_queue_subset': True,
        'sparse_buffer_transfers': True, 'sparse_vertex_fetch': True,
        'sparse_native_fetch': native_fetch, 'shader_cache_abi': cache_abi}
    (output / 'build-provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
    print(output / 'kosmickrisp-local.json')


if __name__ == '__main__':
    main()
