# GPTK 2.0 Rosetta experiment — 28 October 2026

GPTK 2 remains an explicit developer experiment, not a selectable player
renderer. The launcher and gameplay minimums have not been lowered. All tests
here run on an Apple M1 with macOS 27.0, not on Sonoma.

## Matched payload

The archived Whisky Wine 2.5.0 runtime contains D3DMetal **2.0**, source version
`30002000000000`. Only its complete external framework, native bridge, matched
x86_64 Direct3D DLLs and bridge links were extracted; its older Wine engine was
not installed. The archive's published SHA-256 was checked:
`3283b80fb7ec7b105529a9a3fcd2628685e2c7ea6492536f123e758f79c4c077`.

Source and per-file/link pins are in `sources.lock.json:gptk2_experiment`.
`launcher_gptk2.py` rejects missing/changed files, mixed generations and escaping
bridge links. The diagnostic plan disables `d3d12core`: GPTK 2 implements D3D12
directly, and Wine's unrelated split core must not join it. It clears newer
generation Metal 4/DXR and Vulkan overrides.

Local payload: `artifacts/runtime/downloads/gptk-2.0-test`.
Upstream archive: [Whisky runtime 2.5.0](https://github.com/frankea/Whisky/releases/tag/v2.5.0).

## Native host compatibility fix

Both D3D11 and D3D12 device probes passed, including feature level 12_1 and
Bedrock's root-CBV command signature. The initial real game launch nevertheless
failed before the menu. Module/exception tracing identified a null call in
GPTK 2's `WineEventCallbacks` constructor, reached from `Shared_CreateDXGIFactory2`.
The bridge looks up `NtCreateThreadEx` using `dlsym(RTLD_DEFAULT, ...)`; the host
had loaded Wine with `RTLD_LOCAL`, hiding its exports from that lookup.

`MinecraftGameHost` now loads its validated Wine core with `RTLD_GLOBAL`.
`tests/game_host_symbol_probe.c` verifies four callback exports in fresh native
x86_64 processes: local scope finds each in the core but none process-wide;
global scope makes all four visible. The renderer binaries remain unchanged,
and synchronization remains in the ordinary server mode (`WINEMSYNC=0`).

Evidence:

- `artifacts/gptk2-host-symbol-{local,global}.log`
- `artifacts/gptk2-bridge-disassembly.txt`
- `artifacts/gptk2-minecraft-packaged.log` (failing local-scope control)
- `artifacts/gptk2-minecraft-global-host.log` (corrected host)

The corrected launch created a native Rosetta Minecraft rendering window.
`vmmap` confirmed that this process loaded the pinned GPTK 2 framework and
`libd3dshared.dylib`; it was not using GPTK 3 or GPTK 4. Recorded mappings:
`artifacts/gptk2-minecraft-loaded-images.txt`.

The user confirmed that the menu and copied world work, terrain renders and
movement works. Vibrant Visuals is offered but shows rendering artifacts; it
is not validated for use with GPTK 2. The user also observed an approximately
30 FPS ceiling. Both game FPS limits were already Unlimited (`0`), while VSync
was enabled. A second test explicitly disabled game and Metal VSync using the
normal launcher's frame-pacing pipeline, updating both active Release options
files and setting `BOM_METAL_VSYNC=0`, `BOM_METAL_MAX_FPS=0`. The user then
reported approximately **200 FPS**. This removes the observed 30 FPS ceiling
in that test; it is not a controlled comparison against GPTK 3/4, and the exact
scene and sustained frame-time distribution were not captured. The first
corrected-host game closed normally with Wine/Xodus exit 0, and the RAM disk
was ejected. Logs: `artifacts/gptk2-minecraft-global-host.log` and
`artifacts/gptk2-minecraft-uncapped.log`. This experiment changes only the
disposable prefix's pacing; it does not disable VSync in the user's real profile.
The uncapped test also closed normally with Wine/Xodus exit 0 and successful
RAM-disk ejection.

Build 61 regression checks also pass: GPTK 4 D3D12 direct/indirect GPU pixel
readback, an FEX/VKD3D Windows child-process rendering check retaining the
Minecraft host identity, ARM64 global Nt* export visibility, and 128 focused
Python tests. The FEX probe requested 30 FPS and measured 30.010; that explicit
probe cap is unrelated to the uncapped GPTK 2 game observation.

## Reproduction

Both `launch-experiment.py` and `probe-graphics.py` accept
`--experimental-gptk2-runtime <complete pinned directory>`. The game command
requires an explicit prefix, Rosetta and D3DMetal, and rejects other renderer
overlays. The probe command requires `--backend d3dmetal` and creates its own
disposable prefix. No profile graphics preference is saved by these commands.

The real game test used a disposable clone at
`artifacts/gptk2-minecraft/prefix` and a clone of the known packaged backend at
`artifacts/gptk2-backend`. Its hosts were rebuilt with global symbol scope.
The redundant backend clone was retired during project cleanup; the tested
prefix and GPTK 2 payload remain. Use build 61's packaged backend for further
experiments; its host/runtime configuration matches the experimental clone:

```sh
PYTHONDONTWRITEBYTECODE=1 \
BOM_VIDEO_SETTINGS='{"release":{"vsync":false,"fps":0}}' \
PATH="$PWD/artifacts/Blockintosh-0.6.6-build61.app/Contents/Resources/backend/python/Python.framework/Versions/Current/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
artifacts/Blockintosh-0.6.6-build61.app/Contents/Resources/backend/python/Python.framework/Versions/Current/bin/python3 \
  -B -u artifacts/Blockintosh-0.6.6-build61.app/Contents/Resources/backend/scripts/launch-experiment.py \
  --engine mcsoda-x64 --graphics d3dmetal \
  --experimental-gptk2-runtime artifacts/runtime/downloads/gptk-2.0-test \
  --prefix artifacts/gptk2-minecraft/prefix \
  --game-dir "$HOME/Library/Application Support/BedrockOnMacOS/games/release/build-f1b38nbb" \
  --game-mode --winrt --native-gameinput --install-gameinput --metal-hud --debug-channels=-all
```

The source-tree first attempt and the packaged local-scope repeat failed; only
the corrected-host launches establish the confirmed gameplay result.
The GameInput service's separate `NtQueryWnfStateData` error is not evidence
that it caused the renderer's null-call failure.

## What remains for macOS 14

The GPTK 2 native components declare macOS 13.0–13.3 minimums, which does not
by itself prove compatibility with Sonoma or current Bedrock shaders.

The current launcher package targets macOS 15. The bundled Wine runner,
`wineserver`, native core and many dependencies declare macOS 15.4. A scan of
the experimental packaged runtime found 135 Mach-O files, 129 with at least
one macOS 15-or-newer deployment target; it also includes optional tools and
helpers, not only startup dependencies. Details:
`artifacts/gptk2-component-minima.json`.

Sonoma support therefore needs a compatible Wine/dependency build, launcher
availability/build work, native host/helper validation, and actual macOS 14
menu/world/input/fullscreen tests. Changing version metadata alone would not
establish support.
