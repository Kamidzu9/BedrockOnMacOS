"""Trim optional, unrelated native game accelerators from staged Wine copies."""
from pathlib import Path
import shutil


def prune_optional_game_shims(runtime):
    # MetalSharp ships native SDL/FNA/FMOD/Steam replacement libraries for
    # other Windows games. Minecraft uses its Windows/GDK libraries instead.
    # These optional shims include macOS 26-only binaries; omit them rather
    # than advertising a macOS 15 payload that cannot satisfy that floor.
    runtime = Path(runtime)
    optional = ('assets/shims', 'assets/sdl3', 'assets/fnalibs',
                'assets/fna-kickstart', 'assets/unity-mono', 'runtime/host')
    targets = [runtime / 'share/metalsharp' / relative for relative in optional]
    # Validate every target before removing anything from the staging copy.
    for target in targets:
        current = target
        while current != runtime.parent:
            if current.is_symlink():
                raise RuntimeError('Staged optional game shims must not traverse symbolic links.')
            current = current.parent
    for target in targets:
        if target.is_dir():
            shutil.rmtree(target)
