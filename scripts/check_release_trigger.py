#!/usr/bin/env python3
"""Decide whether a Release workflow run may publish, and refuse a run that would publish the wrong thing.

- A pushed tag publishes. The tag must be exactly the one release.json makes (v<version>-<channel>.<build>) and
  its commit must be on origin/main.
- A manual run publishes only with publish=true, and then only from main.
- Anything else stages a private draft.

Prints PUBLISH=true or PUBLISH=false for $GITHUB_ENV.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_publish import identity  # noqa: E402


def on_main(commit, main_ref):
    return subprocess.run(['git', 'merge-base', '--is-ancestor', commit, main_ref]).returncode == 0


def decide(event, ref, commit, publish_input, release, main_ref='origin/main'):
    _, tag, _ = identity(release)
    if event == 'push':
        if not ref.startswith('refs/tags/'):
            raise SystemExit(f'Only a tag push may start a release, not {ref}.')
        pushed = ref.removeprefix('refs/tags/')
        if pushed != tag:
            raise SystemExit(f'Tag {pushed} does not match release.json, which makes this {tag}. '
                             'Bump release.json on main, then tag that commit.')
        if not on_main(commit, main_ref):
            raise SystemExit(f'Tag {pushed} is on {commit[:12]}, which is not on main.')
        return True
    if event == 'workflow_dispatch':
        if publish_input == 'true':
            if ref != 'refs/heads/main' or not on_main(commit, main_ref):
                raise SystemExit(f'Publishing by hand runs only from main, not {ref}. Push the tag {tag} instead.')
            return True
        return False
    raise SystemExit(f'Unexpected event {event}.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--event', required=True)
    parser.add_argument('--ref', required=True)
    parser.add_argument('--sha', required=True)
    parser.add_argument('--publish-input', default='')
    parser.add_argument('--release', type=Path, default=Path(__file__).resolve().parent.parent / 'release.json')
    parser.add_argument('--main-ref', default='origin/main')
    args = parser.parse_args()
    publish = decide(args.event, args.ref, args.sha, args.publish_input,
                     json.loads(args.release.read_text()), args.main_ref)
    print(f'PUBLISH={"true" if publish else "false"}')


if __name__ == '__main__':
    main()
