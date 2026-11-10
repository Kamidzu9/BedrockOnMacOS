"""Test mapped controller input in a disposable mcSoda prefix, without Minecraft."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import launcher_controllers
from launcher_paths import ENGINE, engine_root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, choices=range(1, 301), default=15, metavar='1..300')
    args = parser.parse_args()
    compiler = shutil.which('x86_64-w64-mingw32-gcc')
    if not compiler:
        parser.error('The MinGW x86_64 compiler is required for this source-tree probe.')
    wine = engine_root(ENGINE) / 'bin/wine'
    if not wine.is_file():
        parser.error('Install the pinned mcSoda runtime first.')
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='blockintosh-controllers-') as name:
        folder = Path(name)
        binary = folder / 'controller_probe.exe'
        subprocess.run([compiler, '-O2', '-Wall', '-Wextra', '-Werror',
                        str(root / 'tests/controller_probe.c'), '-lxinput', '-o', str(binary)], check=True)
        env = dict(os.environ, WINEPREFIX=str(folder / 'prefix'), WINEDEBUG='-all,err+hid,warn+hid',
                   WINEMSYNC='0', MVK_CONFIG_LOG_LEVEL='0',
                   WINEDLLOVERRIDES='winemenubuilder.exe,mscoree,mshtml=d')
        launcher_controllers.environment(env, wine)
        try:
            launcher_controllers.apply(wine, env['WINEPREFIX'], env)
            if launcher_controllers.apply(wine, env['WINEPREFIX'], env):
                raise RuntimeError('Controller settings did not persist across the Wine restart.')
            print('Move both sticks, press buttons and squeeze L2/R2. Exit 2 means no controller was detected.', flush=True)
            return subprocess.run([str(wine), str(binary), str(args.seconds)], env=env,
                                  timeout=args.seconds + 60).returncode
        finally:
            for flag in ('-k', '-w'):
                subprocess.run([str(wine.parent / 'wineserver'), flag], env=env,
                               capture_output=True, timeout=25)


if __name__ == '__main__':
    raise SystemExit(main())
