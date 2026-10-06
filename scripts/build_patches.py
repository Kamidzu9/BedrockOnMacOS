"""Apply patches to standalone build trees without inheriting a parent repository."""
import os
from pathlib import Path
import subprocess


def apply_build_patch(work, patch):
    work, patch = Path(work).resolve(), Path(patch).resolve()
    # git apply normally filters paths when invoked below a repository root.
    # Stop discovery at our parent so the copied build tree is the working root.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(work.parent), LC_ALL='C')
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE'):
        env.pop(key, None)
    command = ['git', 'apply', '--verbose', str(patch)]
    result = subprocess.run(command, cwd=work, env=env, check=True,
                            capture_output=True, text=True)
    if 'Skipped patch' in result.stderr or 'Applied patch' not in result.stderr:
        raise RuntimeError('Build patch did not apply: ' + str(patch))
    subprocess.run(['git', 'apply', '--reverse', '--check', str(patch)],
                   cwd=work, env=env, check=True, capture_output=True, text=True)
    print('Applied build patch:', patch.name)
