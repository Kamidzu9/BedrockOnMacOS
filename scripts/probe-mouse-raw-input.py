#!/usr/bin/env python3
"""Compile Wine's actual mouse handlers; check clicks never generate raw motion."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def function(text, signature):
    start = text.index(signature)
    brace = text.index('{', start)
    depth, end = 1, brace + 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[start:end]


def run(source, arch, output):
    text = source.read_text()
    signatures = ['void macdrv_mouse_button(', 'void macdrv_mouse_moved(',
                  'void macdrv_mouse_scroll(']
    if 'static void send_mouse_button_input(' in text:
        signatures.insert(0, 'static void send_mouse_button_input(')
    fixture = (ROOT / 'tests/mouse_raw_input_probe.c').read_text()
    fixture = fixture.replace('/* WINE_HANDLERS */', '\n'.join(function(text, s) for s in signatures))
    cfile, binary = output / 'probe.c', output / 'probe'
    cfile.write_text(fixture)
    subprocess.run(['xcrun', 'clang', '-arch', arch, '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-parameter', str(cfile), '-o', str(binary)], check=True)
    return subprocess.run([str(binary)], capture_output=True, text=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wine-source', type=Path, required=True)
    parser.add_argument('--arch', choices=('arm64', 'x86_64'), default='x86_64')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='mouse-raw-input-') as name:
        temp = Path(name)
        source = temp / 'dlls/winemac.drv/mouse.c'
        source.parent.mkdir(parents=True)
        source.write_bytes((args.wine_source / 'dlls/winemac.drv/mouse.c').read_bytes())
        patch = ROOT / 'patches/mcsoda/0012-winemac-separate-button-raw-input.patch'
        subprocess.run(['git', 'apply', '--reverse', str(patch)], cwd=temp, check=True)
        control = run(source, args.arch, temp)
        print('Original: ' + control.stdout.strip())
        if control.returncode == 0:
            raise SystemExit('Original unexpectedly passed')
        subprocess.run(['git', 'apply', str(patch)], cwd=temp, check=True)
        result = run(source, args.arch, temp)
        print('Patched: ' + result.stdout.strip())
        if result.returncode:
            raise SystemExit(result.stderr or result.returncode)
