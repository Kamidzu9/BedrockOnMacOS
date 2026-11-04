#!/usr/bin/env python3
"""Verify the bundled Blockintosh MetalSharp integration and matching game hosts."""
import argparse
from pathlib import Path
import launcher_metalsharp as runtime


def install(archive=None):
    if archive is not None:
        raise RuntimeError('A stock MetalSharp archive lacks Blockintosh window/input patches. Use the integrated 0.6.6 build.')
    runtime.require_supported()
    print('Blockintosh MetalSharp ' + runtime.VERSION + ' is ready:', runtime.installed_root())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    install(args.archive)
