"""Build the isolated MetalSharp unused-attachment bridge and its GPU probe."""
import argparse
from pathlib import Path
import subprocess


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=root / 'artifacts/graphics-investigation/metal-compatibility')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    common = ['xcrun', 'clang++', '-std=c++17', '-fobjc-arc', '-fblocks',
              '-arch', 'x86_64', '-arch', 'arm64', '-mmacosx-version-min=14.0',
              '-framework', 'Foundation', '-framework', 'Metal', '-framework', 'QuartzCore', '-Wall', '-Wextra']
    source = root / 'native/MetalSharpCompatibility'
    library = output / 'libBedrockMetalCompatibility.dylib'
    subprocess.run([*common, '-dynamiclib', str(source / 'DepthAttachmentCompatibility.mm'), '-o', str(library)], check=True)
    subprocess.run([*common, str(source / 'DepthAttachmentProbe.mm'), '-o', str(output / 'metal-depth-attachment-probe')], check=True)
    subprocess.run(['codesign', '--force', '--sign', '-', str(library)], check=True)
    print(library)


if __name__ == '__main__':
    main()
