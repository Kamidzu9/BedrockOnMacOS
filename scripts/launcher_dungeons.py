"""Minecraft Dungeons and Minecraft Dungeons II, run from the player's own installation.

The player points the launcher at the game's folder (LOCATE): a Steam or Xbox PC installation they own, copied or
shared onto the Mac. Blockintosh never changes that folder. Each launch runs from a mirror of it in Blockintosh's data
folder (mirror): links to the game's files, with the files Blockintosh supplies beside the executable instead of the
game's own:

- for GDK builds (a MicrosoftGame.config, as Dungeons II's Steam and Xbox builds have), WineGDK's xgameruntime, which
  Windows' DLL search would otherwise take from the game's folder first;
- for FEX with VKD3D-Proton, the renderer's D3D12 and DXGI DLLs (launcher_graphics.stage_native).

The games run on the same Blockintosh Wine runtimes and renderers as Bedrock: Rosetta with GPTK 4, GPTK 3 or Mullion,
or FEX with Mullion or VKD3D-Proton. Each game and lane has its own prefix. Unreal starts from Dungeons.exe, a small
bootstrap; Blockintosh runs the game itself (Dungeons/Binaries/Win64/Dungeons-Win64-Shipping.exe). A GDK build signs
in with the profile's Xbox account the way Windows 10 Edition does (launcher_xbox.prepare_launch).

Nothing here gets around a store's ownership check. A Steam build checks ownership through the Steam client, which must
be running; Blockintosh doesn't provide or replace it.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from launcher_paths import DATA, ENGINE, ROOT, RUNTIME_ROOT, engine_root

GAMES = {
    'dungeons': {'name': 'Minecraft Dungeons', 'identities': ('Microsoft.Lovika',), 'd3d12': False},
    'dungeons2': {'name': 'Minecraft Dungeons II', 'identities': ('Microsoft.MinecraftDungeons2',), 'd3d12': True},
}
SHIPPING = Path('Dungeons/Binaries/Win64/Dungeons-Win64-Shipping.exe')
STATE = DATA / 'dungeons'
LOCATIONS = STATE / 'locations.json'
GDK_DLL = ROOT / 'artifacts/gdk-build/xgameruntime.dll'
# Renderers: Dungeons is D3D11 (Unreal Engine 4); Dungeons II is D3D12 (its Agility SDK ships beside it).
ROSETTA_BACKENDS = ('d3dmetal', 'd3dmetal-gptk3', 'dxmt')
FEX_BACKENDS = {'dungeons': ('fex-mullion',), 'dungeons2': ('fex-vkd3d', 'fex-mullion')}
DEFAULT_BACKEND = 'd3dmetal-gptk3'
# Game hosts: the Dock app each game runs as, per lane (scripts/build-game-host.py --dungeons)
HOST_NAMES = {('dungeons', 'rosetta'): 'MinecraftDungeonsGameHost.app', ('dungeons', 'fex'): 'MinecraftDungeonsFEXGameHost.app',
              ('dungeons2', 'rosetta'): 'MinecraftDungeons2GameHost.app', ('dungeons2', 'fex'): 'MinecraftDungeons2FEXGameHost.app'}


def require_game(game):
    if game not in GAMES:
        raise RuntimeError('Unknown game: ' + str(game))
    return GAMES[game]


def find_root(folder):
    """The installation folder holding the game, from it, one inside it (such as Binaries/Win64) or the .exe."""
    folder = Path(folder).expanduser()
    if folder.is_file():
        folder = folder.parent
    for candidate in (folder, *list(folder.parents)[:5]):
        if (candidate / SHIPPING).is_file():
            return candidate.resolve()
    return None


def identity(root):
    """The GDK package identity in MicrosoftGame.config, or None (Steam's Dungeons has none)."""
    for name in ('MicrosoftGame.config', 'MicrosoftGame.Config'):
        path = Path(root) / name
        if path.is_file():
            try:
                found = ET.parse(path).getroot().find('Identity')
            except ET.ParseError:
                return None
            return found.get('Name') if found is not None else None
    return None


def kind_of(root):
    """Which game a folder holds: its GDK identity, else Dungeons II's D3D12 Agility SDK beside the executable."""
    name = identity(root)
    for game, details in GAMES.items():
        if name in details['identities']:
            return game
    return 'dungeons2' if (Path(root) / SHIPPING.parent / 'D3D12').is_dir() else 'dungeons'


def inspect(game, folder):
    details = require_game(game)
    root = find_root(folder)
    if root is None:
        raise RuntimeError('That folder has no ' + details['name'] + ' (no ' + SHIPPING.as_posix() + '). Choose the '
                           'folder the game is installed in.')
    found = kind_of(root)
    if found != game:
        raise RuntimeError('That folder holds ' + GAMES[found]['name'] + ', not ' + details['name'] + '.')
    steam = any(root.glob('Engine/Binaries/ThirdParty/Steamworks/*/Win64/steam_api64.dll'))
    return {'game': game, 'name': details['name'], 'path': str(root), 'executable': SHIPPING.as_posix(),
            'gdk': identity(root) is not None, 'steam': steam}


def _locations():
    try:
        value = json.loads(LOCATIONS.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def locate(game, folder):
    record = inspect(game, folder)
    from launcher_profiles import atomic_json
    locations = _locations()
    locations[game] = record['path']
    atomic_json(LOCATIONS, locations)
    return record


def forget(game):
    require_game(game)
    from launcher_profiles import atomic_json
    locations = _locations()
    if locations.pop(game, None) is not None:
        atomic_json(LOCATIONS, locations)


def status():
    """Each game's located installation: its record, or {'missing': True} when the folder is gone, or None."""
    result = {}
    for game in GAMES:
        path = _locations().get(game)
        if not path:
            result[game] = None
            continue
        try:
            result[game] = inspect(game, path)
        except RuntimeError as error:
            result[game] = {'game': game, 'name': GAMES[game]['name'], 'path': path, 'missing': True,
                            'problem': str(error)}
    return result


def is_fex(backend):
    return str(backend).startswith('fex-')


def lane_of(backend):
    return 'fex' if is_fex(backend) else 'rosetta'


def resolve_backend(game, engine, backend, *, announce=False):
    """The renderer for the runtime the player chose, from the profile's selection when the game can use it."""
    import launcher_metalsharp
    if engine == launcher_metalsharp.ENGINE:
        choices = FEX_BACKENDS[game]
        chosen = backend if backend in choices else choices[0]
        if announce and backend and backend != chosen:
            print(GAMES[game]['name'] + ' on FEX renders with ' + chosen + ' (' + backend + ' has no D3D11).', flush=True)
        return chosen
    if backend in ROSETTA_BACKENDS:
        return backend
    if announce and backend:
        print(GAMES[game]['name'] + ' on Rosetta uses ' + DEFAULT_BACKEND + ' instead of ' + backend + '.', flush=True)
    return DEFAULT_BACKEND


def runtime_id(backend):
    """The runtime ID that owns a lane's prefix (its wineserver stops it; launcher_xbox)."""
    import launcher_metalsharp
    return launcher_metalsharp.ENGINE if is_fex(backend) else ENGINE


def wine_for(backend):
    return engine_root(runtime_id(backend)) / 'bin/wine'


def prefix_for(game, profile, backend):
    return STATE / 'prefixes' / lane_of(backend) / game / re.sub(r'[^A-Za-z0-9._-]', '_', profile)


def prefixes_with_engines():
    """(prefix, runtime ID) for every Dungeons prefix, for scrubbing sign-in leftovers (launcher_xbox.sign_out)."""
    import launcher_metalsharp
    found = []
    for lane, engine in (('rosetta', ENGINE), ('fex', launcher_metalsharp.ENGINE)):
        folder = STATE / 'prefixes' / lane
        if folder.is_dir():
            found += [(path, engine) for path in sorted(folder.glob('*/*')) if (path / 'system.reg').is_file()]
    return found


def environment(game, backend, prefix):
    """Wine's environment for the renderer, as GDK launches set it up (scripts/launch-experiment.py)."""
    import launcher_graphics as graphics
    env = {key: value for key, value in os.environ.items() if not key.startswith(('WINE', 'DYLD_'))}
    plan = graphics.apply_environment(backend, env, RUNTIME_ROOT)
    if not env.get('WINEDLLPATH'):
        env.pop('WINEDLLPATH', None)
    overrides = list(plan['overrides'])
    if not GAMES[game]['d3d12']:
        # Dungeons renders with D3D11, which the Bedrock lanes turn off (Minecraft is D3D12 only)
        overrides = [item for item in overrides if not item.startswith('d3d11')]
    overrides += ['winemenubuilder.exe=d', 'mscoree,mshtml=d', 'xgameruntime=n,b']
    wine = wine_for(backend)
    if is_fex(backend):
        env.update(WINEMSYNC='1', FEX_TSOENABLED='1',
                   GST_PLUGIN_SYSTEM_PATH_1_0=str(wine.parent.parent / 'lib/gstreamer-1.0'),
                   GST_PLUGIN_SCANNER=str(wine.parent.parent / 'libexec/gstreamer-1.0/gst-plugin-scanner'),
                   GST_PLUGIN_SCANNER_1_0=str(wine.parent.parent / 'libexec/gstreamer-1.0/gst-plugin-scanner'))
    else:
        env['WINEMSYNC'] = '0'
    if backend in ('d3dmetal', 'd3dmetal-gptk3'):
        # GPTK keeps its own identity (AMD Compatibility Mode), as for Bedrock without GPTK DLSS
        env['D3DM_VENDOR_ID'] = '0x1002'
    env.update(WINEPREFIX=str(prefix), BOM_CPU_RUNTIME=runtime_id(backend), BOM_GRAPHICS_BACKEND=backend,
               WINEDLLOVERRIDES=';'.join(overrides), WINEDEBUG=os.environ.get('BOM_DUNGEONS_WINEDEBUG', '-all,err+module'))
    return env, plan


def prepare_prefix(game, profile, backend, env):
    """The game's prefix for this profile and lane, created on first use."""
    prefix = Path(env['WINEPREFIX'])
    prefix.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    wine = wine_for(backend)
    record = wine.parent.parent / '.blockintosh-runtime.json'
    stamp = prefix / '.blockintosh-dungeons-runtime'
    runtime = record.read_text() if record.is_file() else str(wine)
    if not (prefix / 'system.reg').is_file() or not stamp.is_file() or stamp.read_text() != runtime:
        print('Preparing the ' + GAMES[game]['name'] + ' prefix (the first time takes a few minutes)…', flush=True)
        subprocess.run([str(wine), 'wineboot', '-u'], env=env, check=True, timeout=900,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Wine saves a new prefix's registry when its wineserver exits; the Xbox sign-in step edits that file
        subprocess.run([str(wine.parent / 'wineserver'), '-w'], env=env, check=False, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stamp.write_text(runtime)
    return prefix


# WineGDK's Xbox Live (XSAPI) context: GDK games create it through COM, so its class must be registered in the prefix
XSAPI_CONTEXT = '{834366da-2d43-4fe3-8dcd-42ff2274bd0d}'


def register_gdk_classes(wine, env):
    """Register the COM classes WineGDK's xgameruntime serves, once per prefix."""
    prefix = Path(env['WINEPREFIX'])
    stamp = prefix / '.blockintosh-dungeons-com'
    if stamp.is_file() and stamp.read_text() == XSAPI_CONTEXT:
        return
    key = 'HKLM\\Software\\Classes\\CLSID\\' + XSAPI_CONTEXT + '\\InprocServer32'
    for value in (['/ve', '/d', 'C:\\windows\\system32\\xgameruntime.dll'], ['/v', 'ThreadingModel', '/d', 'Both']):
        subprocess.run([str(wine), 'reg', 'add', key, *value, '/f'], env=env, check=True, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run([str(Path(wine).parent / 'wineserver'), '-w'], env=env, check=False, timeout=120,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    stamp.write_text(XSAPI_CONTEXT)


def install_gdk_runtime(prefix):
    """WineGDK's xgameruntime and the Xbox threading delegate in the prefix, as GDK launches install them."""
    from prefix_setup import install_dll
    from threading_runtime import verify_delegate
    system = Path(prefix) / 'drive_c/windows/system32'
    install_dll(GDK_DLL, system / 'xgameruntime.dll')
    install_dll(verify_delegate(), system / 'xgameruntime.dll.threading')


def mirror(game, record, plan=None):
    """A launch folder for the installation: links to its files, rebuilt each launch, with Blockintosh's
    xgameruntime (GDK builds) and the renderer's native DLLs (VKD3D-Proton) beside the executable. The real folders
    are only the ones on the way to the executable, so what the game writes there stays in the mirror."""
    source = Path(record['path'])
    destination = STATE / 'mirror' / game
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, mode=0o700)
    along = [source.joinpath(*SHIPPING.parts[:index]) for index in range(1, len(SHIPPING.parts))]
    for folder, target in [(source, destination)] + [(path, destination / path.relative_to(source)) for path in along]:
        target.mkdir(exist_ok=True)
        for entry in folder.iterdir():
            if entry in along or entry.name.startswith('.'):
                continue
            (target / entry.name).symlink_to(entry)
    binaries = destination / SHIPPING.parent
    replaced = []
    if record.get('gdk'):
        for folder in (destination, binaries):
            local = folder / 'xgameruntime.dll'
            if local.is_symlink() or local.exists():
                local.unlink()
            local.symlink_to(GDK_DLL)
        replaced.append('xgameruntime.dll')
    if plan and plan.get('native'):
        import launcher_graphics as graphics
        for name in plan['native']:
            local = binaries / name
            if local.is_symlink():
                local.unlink()
        graphics.stage_native(plan, binaries)
        replaced += sorted(plan['native'])
    return destination, replaced


def renderer_settings(game, profile, env, prefix, backend):
    """The profile's MetalFX spatial upscaling and sharpening for the renderer, as Bedrock and Windows 10 Edition use
    them. Ray tracing and DLSS stay off: they belong to Minecraft's own RTX renderer."""
    import launcher_graphics as graphics
    if backend in ('d3dmetal', 'd3dmetal-gptk3'):
        import launcher_metalfx as gptk
        gptk.configure_launch(profile, env, backend)
        if env.get('BOM_METALFX_SPATIAL_FACTOR'):
            env['D3DM_MTL4'] = '0'   # the Metal helper upscales what D3DMetal presents through Metal 3
    else:
        import launcher_fex_features as features
        import launcher_fex_metalfx as metalfx
        lane = features.lane_for(backend)
        env[metalfx.ENVIRONMENT] = metalfx.scale(profile, lane)
        env[metalfx.SHARPNESS_ENVIRONMENT] = metalfx.sharpness(profile, lane)
        env[features.ENVIRONMENT['rtx']] = '0'
        env[features.ENVIRONMENT['dlss']] = '0'
        folder = STATE / 'launch' / game / backend
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        metalfx.prepare(backend, folder, env)
    graphics.prepare_session(wine_for(backend), prefix, env, backend)


def host_bundle(game, backend):
    return ROOT / 'artifacts' / HOST_NAMES[(game, lane_of(backend))]


def hosted(game, profile, env, executable_path, backend, source):
    """The game's own Dock app (its game host, with Game Mode, Blockintosh's overlay and Cmd+Opt+Q), as the game's
    process; without one (a build whose host icon isn't compiled yet, or a FEX host this Mac can't sign), Wine runs
    the game directly."""
    import launcher_game_host
    import launcher_overlay
    import launcher_video
    wine = wine_for(backend)
    env['BOM_WINE_EXEC'] = str(wine)     # the quit shortcut stops the prefix with this Wine's wineserver
    env['BOM_GAME_DIR'] = str(source)     # the overlay and quit shortcuts start only for a game
    env.pop('BOM_GAME_HOST_NTDLL', None)
    launcher_overlay.configure_launch(profile, env)
    if launcher_video.HELPER.is_file():
        env['DYLD_INSERT_LIBRARIES'] = str(launcher_video.HELPER)
    try:
        bundle = host_bundle(game, backend)
        if not bundle.is_dir():
            raise RuntimeError('this build has no ' + bundle.name)
        host = launcher_game_host.executable(wine, bundle)
        if is_fex(backend) and not (bundle / 'Contents/embedded.provisionprofile').is_file():
            raise RuntimeError('the FEX host is not signed with Blockintosh Wine\'s profile yet')
    except RuntimeError as error:
        print('Running under Blockintosh Wine directly: ' + str(error).split('\n')[0], flush=True)
        return [str(wine), str(executable_path)]
    env['BOM_GAME_HOST_EXEC'] = str(host)
    launcher_game_host.prepare_session(wine, env)
    print('Native ' + GAMES[game]['name'] + ' game host: Game Mode support declared; Cmd+Opt+Q quits.', flush=True)
    return [str(host), str(executable_path)]


def play(game, profile, engine, backend=None, *, metal_hud=False):
    """Run the located installation. Returns the game's exit status."""
    from launcher_process import run_streamed
    import launcher_quit
    import launcher_xbox as xbox
    details = require_game(game)
    record = status()[game]
    if record is None:
        raise RuntimeError('Locate your ' + details['name'] + ' installation first.')
    if record.get('missing'):
        raise RuntimeError(record['problem'] + ' Locate it again.')
    backend = resolve_backend(game, engine, backend, announce=True)
    prefix = prefix_for(game, profile, backend)
    env, plan = environment(game, backend, prefix)
    prepare_prefix(game, profile, backend, env)
    if record['steam']:
        print('This is the Steam edition: it checks ownership through the Steam client, which must be running in '
              'the same Wine prefix. Blockintosh doesn\'t provide Steam.', flush=True)
    online = False
    if record['gdk']:
        install_gdk_runtime(prefix)
        register_gdk_classes(wine_for(backend), env)
        # the profile's Xbox account, as Windows 10 Edition signs in (a Windows-title session in a pre-auth file)
        env, online = xbox.prepare_launch(profile, prefix, runtime_id(backend), env)
        if not online:
            env.pop('WINEGDK_PREAUTH_DEVICE', None)
    folder, replaced = mirror(game, record, plan)
    if replaced:
        print('Launch folder: ' + ', '.join(replaced) + ' from Blockintosh; the rest is your installation, unchanged.',
              flush=True)
    renderer_settings(game, profile, env, prefix, backend)
    env.pop('MTL_HUD_ENABLED', None)
    if metal_hud:
        env['MTL_HUD_ENABLED'] = '1'
    command = hosted(game, profile, env, folder / SHIPPING, backend, Path(record['path']))
    print('Starting ' + details['name'] + ' (' + backend + ', ' +
          ('signed in to Xbox' if online else 'not signed in to Xbox') + ').', flush=True)
    renewal = xbox.title_renewal(profile, env) if online else None
    launcher_quit.consume(prefix)   # forget an earlier quit request
    try:
        code = run_streamed(command, env=env, cwd=str(folder / SHIPPING.parent))
    finally:
        if renewal is not None:
            renewal.stop()
        if online:
            xbox.clear_registry(prefix, runtime_id(backend))
    if launcher_quit.consume(prefix):
        print(details['name'] + ' quit with the quit shortcut; its Wine session was stopped.', flush=True)
        return 0
    print(details['name'] + ' exited (status ' + str(code) + ').', flush=True)
    return code
