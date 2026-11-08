"""Trim optional, unrelated native game accelerators from staged Wine copies, and stage the FEX runtime."""
import os
import plistlib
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

FEX_HOSTS = ('MinecraftFEXGameHost.app', 'MinecraftPreviewFEXGameHost.app')


def verify_signed_fex_hosts(source, development_name):
    source = Path(source)
    for name in FEX_HOSTS:
        host = source / name
        if not (host / 'Contents/embedded.provisionprofile').is_file():
            raise RuntimeError('Missing the signed FEX host provisioning profile: ' + str(host))
        subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(host)], check=True)
        result = subprocess.run(['/usr/bin/codesign', '-d', '--entitlements', ':-', str(host)],
                                check=True, capture_output=True)
        entitlements = plistlib.loads(result.stdout)
        if entitlements.get('com.apple.developer.cross-architecture-support') is not True:
            raise RuntimeError('The FEX game host is missing its cross-architecture entitlement: ' + str(host))
        config = plistlib.loads((host / 'Contents/Resources/WineRuntime.plist').read_bytes())
        base = '../../../runtime/engines/' + development_name + '/'
        if config.get('wine') != base + 'bin/wine' or config.get('ntdll') != base + 'lib/wine/aarch64-unix/ntdll.so':
            raise RuntimeError('The signed FEX host has an unexpected runtime layout: ' + str(host))


def stage_signed_fex_hosts(source, destination, runtime, development_name):
    """Preserve the entitled release hosts and their signed relative runtime paths.

    Rebuilding these hosts ad-hoc loses the cross-architecture entitlement that
    FEX needs. An internal compatibility link retains the release's layout
    without editing its signed executable or resources.
    """
    source, destination, runtime = Path(source), Path(destination), Path(runtime)
    if source.resolve() == destination.resolve():
        raise RuntimeError('FEX hosts must be staged separately from their release inputs.')
    verify_signed_fex_hosts(source, development_name)
    alias = destination / 'runtime/engines' / development_name
    alias.parent.mkdir(parents=True, exist_ok=True)
    if alias.is_symlink():
        if alias.resolve() != runtime.resolve():
            raise RuntimeError('The signed FEX host runtime link points elsewhere.')
    elif alias.exists():
        raise RuntimeError('The signed FEX host runtime link is occupied.')
    else:
        alias.symlink_to(os.path.relpath(runtime, alias.parent), target_is_directory=True)
    for name in FEX_HOSTS:
        target = destination / name
        if target.is_symlink():
            target.unlink()
        elif target.exists():
            shutil.rmtree(target)
        subprocess.run(['/bin/cp', '-cR', str(source / name), str(target)], check=True)
        subprocess.run([str(target / 'Contents/MacOS/MinecraftGameHost'), '--verify'], check=True)


def install_runtime_app(app, destination):
    """Make destination a FEX runtime folder: the signed app copied in whole (its signature, nested loader app and
    provisioning profile intact) and RUNTIME_APP_LINKS relative to it, so the folder can move anywhere."""
    app, destination = Path(app), Path(destination)
    destination.mkdir(parents=True)
    subprocess.run(['/bin/cp', '-cR', str(app), str(destination / app.name)], check=True)
    for name, inside in RUNTIME_APP_LINKS.items():
        if name == 'libexec' and not (app / inside).exists():
            continue  # The x86_64 release does not need FEX's loader helpers.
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
    app = apps.pop()
    others = [entry.name for entry in source.iterdir()
              if not entry.is_symlink() and entry.name not in (*RUNTIME_APP_LINKS, '.blockintosh-install.json') and entry.resolve() != app]
    if others:
        raise RuntimeError('The FEX runtime folder has files outside its app: ' + ', '.join(others))
    result = install_runtime_app(app, destination)
    receipt = source / '.blockintosh-install.json'
    if receipt.is_file():
        shutil.copy2(receipt, destination / receipt.name)
    return result
