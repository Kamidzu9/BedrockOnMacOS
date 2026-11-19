#!/usr/bin/env python3
"""Build the isolated Blockintosh auth vault and Store engine fork."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'artifacts/unified-auth'
OVERLAY = ROOT / 'native/BlockintoshCore'


def run(command, **kwargs):
    return subprocess.run(list(map(str, command)), check=True, **kwargs)


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise RuntimeError('The pinned Store engine source changed; review the overlay before building.')
    return text.replace(before, after, 1)


def stage():
    lock = json.loads((ROOT / 'sources.lock.json').read_text())
    upstream = ROOT / 'upstream/xodus'
    source = OUTPUT / 'source'
    if source.exists():
        raise RuntimeError('Source staging already exists. Choose --build-staged or move artifacts/unified-auth/source aside.')
    source.mkdir(parents=True)
    try:
        archive = run(['git', '-C', upstream, 'archive', lock['xodus']['commit']], capture_output=True).stdout
        run(['tar', '-xf', '-', '-C', source], input=archive)
        env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(OUTPUT.resolve()))
        env.pop('GIT_DIR', None); env.pop('GIT_WORK_TREE', None)
        patches = []
        for name, digest in lock['xodus_patches'].items():
            patches.append((ROOT / 'upstream/BedrockOnLinux/third_party/xodus/patches' / name, digest))
        for path in sorted((ROOT / 'patches/xodus').glob('*.patch')):
            patches.append((path, lock['local_xodus_patches'][path.name]))
        patches.extend((path, None) for path in sorted((OVERLAY / 'patches').glob('*.patch')))
        manifest = {'upstream': lock['xodus'], 'patches': {}, 'overlay': {}}
        for path, expected in patches:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if expected is not None and digest != expected:
                raise RuntimeError('Source patch checksum mismatch: ' + path.name)
            run(['git', '-C', source, 'apply', '--check', path], env=env, capture_output=True)
            run(['git', '-C', source, 'apply', path], env=env, capture_output=True)
            manifest['patches'][str(path.relative_to(ROOT))] = digest
        cli = source / 'crates/xodus-cli'
        shutil.copy2(OVERLAY / 'snapshot.rs', cli / 'src/snapshot.rs')
        main = (cli / 'src/main.rs').read_text()
        main = replace_once(main, 'mod xbox_link;', 'mod xbox_link;\nmod snapshot;')
        main = replace_once(main, '    Login {', '    Capabilities,\n    Login {')
        main = replace_once(main, '    let args = CliArgs::parse();', '''    let args = CliArgs::parse();
    if matches!(args.command, SubCommand::Capabilities) {
        println!("{}", serde_json::json!({"protocol": 1, "credentialTransport": "private-snapshot-v1", "sharedSession": true}));
        return ExitCode::SUCCESS;
    }''')
        main = replace_once(main, '''    xodus::secrets::init_secrets().expect("Unable to initialize credentials");
    let tokens = TokenManager::with_keychain_and_memory();''', '''    let backend = match snapshot::SnapshotBackend::inherited() {
        Ok(value) => std::sync::Arc::new(value),
        Err(_) => { eprintln!("Blockintosh private credential transport is unavailable"); return ExitCode::FAILURE; }
    };
    let tokens = TokenManager::new(backend.clone(), std::sync::Arc::new(xodus::tokens::backend::MemoryBackend::default()));''')
        main = replace_once(main, '        SubCommand::VerifyInstall { .. } => unreachable!(),',
                            '        SubCommand::Capabilities | SubCommand::VerifyInstall { .. } => unreachable!(),')
        main = replace_once(main, '    xodus::secrets::destroy_secrets();', '''    if backend.publish().is_err() {
        eprintln!("Blockintosh could not return the credential snapshot");
        return ExitCode::FAILURE;
    }''')
        (cli / 'src/main.rs').write_text(main)
        (cli / 'Cargo.toml').write_text(replace_once((cli / 'Cargo.toml').read_text(),
                                                   'default-run = "xodus-cli"', 'default-run = "blockintosh-engine"'))
        with (cli / 'Cargo.toml').open('a') as stream:
            stream.write('\n[[bin]]\nname = "blockintosh-engine"\npath = "src/main.rs"\n')
        webview = cli / 'src/webview.rs'
        webview.write_text(webview.read_text().replace('Xodus login', 'Microsoft sign-in'))
        # A callback URL must not contain credentials, even with the right host.
        link = cli / 'src/xbox_link.rs'
        link.write_text(replace_once(link.read_text(), '    if parsed.scheme() != "https"',
                                    '    if !parsed.username().is_empty() || parsed.password().is_some()\n        || parsed.scheme() != "https"'))
        for path in [OVERLAY / 'snapshot.rs', Path(__file__)]:
            manifest['overlay'][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        (source / 'blockintosh-source.json').write_text(json.dumps(manifest, indent=2) + '\n')
        return source
    except BaseException:
        shutil.rmtree(source)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage-only', action='store_true')
    parser.add_argument('--build-staged', action='store_true')
    signing = parser.add_mutually_exclusive_group()
    signing.add_argument('--identity', default=os.environ.get('BOM_AUTH_SIGNING_IDENTITY'))
    signing.add_argument('--ad-hoc', action='store_true', help='Local testing only; does not establish update continuity')
    local_cargo = ROOT / 'artifacts/release-066/toolchain/cargo/bin/cargo'
    parser.add_argument('--cargo', default=shutil.which('cargo') or (str(local_cargo) if local_cargo.is_file() else None))
    parser.add_argument('--test', action='store_true')
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    source = OUTPUT / 'source' if args.build_staged else stage()
    if args.stage_only:
        print('Staged internal Store engine source: ' + str(source))
        return
    if not args.identity and not args.ad_hoc:
        parser.error('Provide --identity for the credential owner, or --ad-hoc for a local experiment.')
    if not args.cargo:
        parser.error('Rust/Cargo is required to build the internal Store engine.')
    run(['xcrun', 'swiftc', '-module-cache-path', OUTPUT / 'module-cache', '-target', 'arm64-apple-macos15.4',
         ROOT / 'native/BlockintoshAuth/main.swift', '-o', OUTPUT / 'BlockintoshAuth'])
    run(['/usr/bin/codesign', '--force', '--sign', '-' if args.ad_hoc else args.identity,
         '--identifier', 'dev.blockintosh.auth', OUTPUT / 'BlockintoshAuth'])
    command = [args.cargo, 'test' if args.test else 'build', '--locked', '--manifest-path', source / 'Cargo.toml',
               '-p', 'xodus-cli', '--bin', 'blockintosh-engine']
    if not args.test: command.append('--release')
    env = dict(os.environ)
    env.setdefault('MACOSX_DEPLOYMENT_TARGET', '15.4')
    toolchain = ROOT / 'artifacts/release-066/toolchain'
    # Reuse this repository's isolated tools when present, without changing the
    # user's shell, Homebrew installation or signing identities.
    if Path(args.cargo) == local_cargo:
        env.setdefault('CARGO_HOME', str(toolchain / 'cargo'))
        env.setdefault('RUSTUP_HOME', str(toolchain / 'rustup'))
    protoc = toolchain / 'protoc/bin/protoc'
    if protoc.is_file(): env.setdefault('PROTOC', str(protoc))
    openssl = toolchain / 'openssl/openssl@3/3.6.2'
    if openssl.is_dir():
        env.setdefault('OPENSSL_DIR', str(openssl)); env.setdefault('OPENSSL_STATIC', '1')
    cmake = toolchain / 'cmake/cmake-4.1.2-macos-universal/CMake.app/Contents/bin'
    env['PATH'] = os.pathsep.join([str(Path(args.cargo).parent), str(cmake), env.get('PATH', '')])
    run(command, env=env)
    if args.test: return
    shutil.copy2(source / 'target/release/blockintosh-engine', OUTPUT / 'blockintosh-engine')
    run(['/usr/bin/codesign', '--force', '--sign', '-', OUTPUT / 'blockintosh-engine'])
    wrapper = OUTPUT / 'blockintosh-core'
    wrapper.write_text('#!/bin/sh\nset -eu\n' +
        'core_root="$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)"\n' +
        'core_python="$core_root/python/Python.framework/Versions/Current/bin/python3"\n' +
        'if [ ! -x "$core_python" ]; then core_python=' + shlex.quote(sys.executable) + '; fi\n' +
        'exec "$core_python" -B "$core_root/scripts/launcher_auth.py" "$@"\n')
    wrapper.chmod(0o755)
    print('Experimental core built. Run with BOM_UNIFIED_AUTH=1; live account validation is still required.')


if __name__ == '__main__':
    main()
