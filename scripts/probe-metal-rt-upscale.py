#!/usr/bin/env python3
"""Build/run an isolated Metal RT + spatial MetalFX control, not Minecraft."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--width', type=int, default=2880)
    parser.add_argument('--height', type=int, default=1800)
    parser.add_argument('--frames', type=int, default=30)
    parser.add_argument('--arch', choices=('arm64', 'x86_64'), default='arm64')
    parser.add_argument('--output', type=Path, default=ROOT / 'artifacts/metal-rt-upscale-probe')
    args = parser.parse_args()
    if not (64 <= args.width <= 8192 and 64 <= args.height <= 8192 and 1 <= args.frames <= 1000):
        parser.error('dimensions must be 64–8192 and frames 1–1000')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    binary = output / ('metal-rt-upscale-' + args.arch)
    report = output / ('report-' + args.arch + '.json')
    # Never allow a failed run to leave a stale success report.
    report.unlink(missing_ok=True)
    host = ROOT / 'tests/metal_rt_upscale_probe.mm'
    shader = ROOT / 'tests/metal_rt_upscale_probe.metal'
    subprocess.run(['xcrun', 'clang++', '-std=c++17', '-fobjc-arc', '-arch', args.arch,
                    '-mmacosx-version-min=14.0', '-Wall', '-Wextra', '-Werror',
                    '-framework', 'Foundation', '-framework', 'Metal', '-framework', 'MetalFX',
                    host, '-o', binary], check=True)
    env = dict(os.environ, MTL_DEBUG_LAYER='1')
    with (output / ('validation-' + args.arch + '.log')).open('w') as log:
        subprocess.run([binary, shader, str(args.width), str(args.height), str(args.frames), report],
                       env=env, stderr=log, check=True, timeout=300)
    data = json.loads(report.read_text())
    data.update(architecture=args.arch, sourceSha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (host, shader, Path(__file__))},
                binarySha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                metalValidationRequested=True)
    report.write_text(json.dumps(data, indent=2) + '\n')
    print('Synthetic control report:', report)


if __name__ == '__main__':
    main()
