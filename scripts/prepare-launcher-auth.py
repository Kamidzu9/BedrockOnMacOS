"""Install Xbox signing dependencies into a project-local virtual environment."""
from pathlib import Path
import subprocess
import sys
import venv
root = Path(__file__).resolve().parent.parent
folder = root / 'artifacts/launcher-python'
if not (folder / 'bin/python3').is_file():
    venv.EnvBuilder(with_pip=True).create(folder)
subprocess.run([str(folder / 'bin/python3'), '-m', 'pip', 'install', '--only-binary=:all:',
                '-r', str(root / 'scripts/requirements-auth.txt')], check=True)
print('Xbox signing environment ready:', folder)
