"""Opt-in GPTK DLSS-to-MetalFX aliases, scoped to one diagnostic launch."""
from contextlib import contextmanager
from pathlib import Path
import tempfile


def stage_bridge(environment, directory):
    """Expose the core beside the temporary EXE for NGX SDK filesystem lookup.

    WINEDLLPATH alone serves LoadLibrary, but the SDK also checks for a real
    core file next to the application before loading it.
    """
    if environment.get('D3DM_ENABLE_METALFX') != '1':
        return
    overlay = Path(environment['WINEDLLPATH_PREPEND'])
    source = overlay / 'x86_64-windows/nvngx.dll'
    if not source.is_file():
        raise RuntimeError('Missing selected MetalFX core: ' + str(source))
    aliases = ('nvngx.dll', '_nvngx.dll')
    for path in Path(directory).iterdir():
        if path.name.casefold() in aliases:
            raise RuntimeError('The staged game already contains ' + path.name + '; it was not replaced.')
    for name in aliases:
        (Path(directory) / name).symlink_to(source)


@contextmanager
def launch_environment(plan, environment, *, metal4_diagnostic=False, nvidia=False):
    """Keep the pinned renderer immutable and use its own PE/Unix bridge pair."""
    if plan['id'] not in ('d3dmetal', 'd3dmetal-gptk3'):
        raise RuntimeError('Experimental MetalFX requires a complete GPTK renderer.')
    if metal4_diagnostic and plan['id'] != 'd3dmetal':
        raise RuntimeError('Metal 4 diagnostics require GPTK 4.')
    wine = Path(plan['environment']['WINEDLLPATH_PREPEND'])
    sources = [wine / folder / name for folder, name in (
        ('x86_64-windows', 'nvngx-on-metalfx.dll'),
        ('x86_64-unix', 'nvngx-on-metalfx.so'),
        ('x86_64-windows', 'nvapi64.dll'),
        ('x86_64-unix', 'nvapi64.so'))]
    for source in sources:
        if not source.is_file():
            raise RuntimeError('Missing matched GPTK MetalFX component: ' + str(source))
    with tempfile.TemporaryDirectory(prefix='blockintosh-metalfx-') as temporary:
        overlay = Path(temporary)
        for folder in ('x86_64-windows', 'x86_64-unix'):
            destination = overlay / folder
            destination.mkdir()
            for source in (wine / folder).iterdir():
                (destination / source.name).symlink_to(source.resolve())
            suffix = '.dll' if folder.endswith('windows') else '.so'
            for name in ('nvngx', '_nvngx'):
                alias = destination / (name + suffix)
                alias.unlink(missing_ok=True)
                alias.symlink_to((wine / folder / ('nvngx-on-metalfx' + suffix)).resolve())
        env = dict(environment)
        # Identity is a separate experiment from selecting the NGX bridge.
        # Never inherit a partial/mismatched vendor and device pair.
        env.pop('D3DM_VENDOR_ID', None)
        env.pop('D3DM_DEVICE_ID', None)
        if nvidia:
            env['D3DM_VENDOR_ID'] = '0x10de'
            env['D3DM_DEVICE_ID'] = '0x2684'
        env['WINEDLLPATH_PREPEND'] = str(overlay)
        env['WINEDLLPATH'] = ':'.join(filter(None, (str(overlay), env.get('WINEDLLPATH'))))
        env['WINEDLLOVERRIDES'] = ';'.join(filter(None, (env.get('WINEDLLOVERRIDES'), 'nvngx,_nvngx,nvapi64=b')))
        env['D3DM_ENABLE_METALFX'] = '1'
        env['BOM_METALFX_TRACE'] = '1'
        # Retain the existing UI-compatible Metal 3 default. This does not fix
        # GPTK 4's AS heap regression, which also occurs on its Metal 3 backend.
        # Explicit Metal 4 diagnostics remain available for comparisons.
        env['D3DM_MTL4'] = '1' if metal4_diagnostic else '0'
        yield env
