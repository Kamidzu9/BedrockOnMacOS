"""Trim optional, unrelated native game accelerators from staged Wine copies, and stage the FEX runtime."""
import os
from pathlib import Path
import shutil
import subprocess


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


def _outermost_app(path):
    for parent in [*reversed(Path(path).parents), Path(path)]:
        if parent.suffix == '.app' and (parent / 'Contents').is_dir():
            return parent
    return None


# What a FEX runtime folder holds, as links into its app: the app's Contents/<name> (Resources for the record).
RUNTIME_APP_LINKS = {'bin': 'Contents/bin', 'lib': 'Contents/lib', 'share': 'Contents/share',
                     'libexec': 'Contents/libexec', '.blockintosh-runtime.json': 'Contents/Resources/.blockintosh-runtime.json'}


def install_runtime_app(app, destination):
    """Make destination a FEX runtime folder: the signed app copied in whole (its signature, nested loader app and
    provisioning profile intact) and RUNTIME_APP_LINKS relative to it, so the folder can move anywhere."""
    app, destination = Path(app), Path(destination)
    destination.mkdir(parents=True)
    subprocess.run(['/bin/cp', '-cR', str(app), str(destination / app.name)], check=True)
    for name, inside in RUNTIME_APP_LINKS.items():
        (destination / name).symlink_to(Path(app.name) / inside)
        if not (destination / name).exists():
            raise RuntimeError('The runtime app has no ' + inside + ': ' + str(app))
    prune_optional_game_shims(destination / app.name / 'Contents')
    return destination / app.name


def stage_fex_runtime(source, destination):
    """Copy the FEX runtime into a package so it is self-contained.

    The integrated runtime may be a folder of links into the signed Blockintosh Wine.app (on the build machine,
    possibly by absolute paths that would name that machine's folders). Then the app itself is copied in and the
    layout recreated with relative links (install_runtime_app). A runtime folder of real files is copied as it is.
    Returns the copied app, or None for a plain folder.
    """
    source, destination = Path(source), Path(destination)
    links = [entry for entry in source.iterdir() if entry.is_symlink()]
    if not links:
        shutil.copytree(source, destination, symlinks=True)
        prune_optional_game_shims(destination)
        return None
    apps = {_outermost_app(entry.resolve()) for entry in links}
    if len(apps) != 1 or None in apps:
        raise RuntimeError('The FEX runtime links must all lead into one app bundle: ' + str(source))
    others = [entry.name for entry in source.iterdir() if not entry.is_symlink() and entry.name not in RUNTIME_APP_LINKS]
    if others:
        raise RuntimeError('The FEX runtime folder has files outside its app: ' + ', '.join(others))
    return install_runtime_app(apps.pop(), destination)
