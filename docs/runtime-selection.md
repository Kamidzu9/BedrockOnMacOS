# Runtime selection

Settings → Runtime has Rosetta / FEX buttons and a separate renderer row.
Rosetta offers GPTK 4, optional GPTK 3 and experimental DirectX 11 DXMT.
FEX uses integrated MetalSharp Wine 4.0 with VKD3D-Proton macOS 4.9 or
experimental Mullion, rebuilt from the MetalSharp branch at `d0745fb`.
FEX defaults to VKD3D. Each profile remembers its FEX renderer across launcher
restarts and switches to Rosetta and back. Mullion can be selected and used by shortcuts.
Rosetta keeps its saved renderer choice. Each CPU runtime keeps its own prefix;
switching does not copy worlds between prefixes.

Both launch through a native Minecraft app host, with separate Release and
Preview identities, game category metadata and Game Mode opt-in. Rosetta's
host is x86_64; FEX's host is ARM64 and loads the exact pinned Wine core.
macOS decides Game Mode activation when the player enters native fullscreen.
Host metadata alone does not prove that macOS activated Game Mode.

The shared launch path prepares licensing, GDK/threading, WinRT/pickers,
Microsoft GameInput, controllers, user paths, display settings, content
migration, treatment-cache policy, frame pacing, logging and the Xodus RAM
handoff. The Metal presentation helper includes both x86_64 and ARM64 slices
and is injected only into the final Wine/host child. HiDPI, VSync and frame
limit controls are available for both runtimes.

MetalSharp's exact Wine source is pinned at
`6824dba8ccca8ea3066a76252c769316de7c226b`. The Blockintosh driver port adds
local/Retina fullscreen masks, deferred fullscreen styles and exit controls,
reversible menu/Dock policy, host icon preservation, and raw movement
separation for button/wheel events. Wine 11.20 already contains the null
canonical-hostname guard. Its new raw-input API uses separate raw deltas;
the port selects explicit zero raw motion for cooked button coordinates.
The debug-only synchronization instrumentation is not in this ordinary build.
GPTK-specific MetalFX remains a Rosetta/GPTK experiment.

Advanced compatibility also offers FEX MetalFX spatial scales: Off (default),
1.5× Quality, 1.75× Balanced and 2× Performance. The runtime automatically
sets input resolution to native output resolution divided by this factor:
1920×1080 output uses 1280×720 input at 1.5× or 960×540 input at 2×.
No Minecraft resolution setting changes are needed. These are spatial scales,
not DLSS temporal presets. Mullion receives a generated `mullion.conf` in the
private RAM stage with `d3d11`/`d3d12.metalSpatialUpscale` and
`metalSpatialUpscaleFactor`. The paired Wine driver presents reduced window,
monitor and input coordinates to the game so its render targets use that
resolution, while Mullion keeps the output at native backing resolution.
MetalFX manages resolution while active; the separate HiDPI preference is
retained for use when MetalFX is off. Changing the factor restarts only the
selected prefix before launch so cached geometry cannot retain the old factor.
Changes apply on the next launch. VKD3D 4.9 has no verified spatial config interface in this integration:
its preference is saved and a commented `vkd3d.conf` stub is generated, with
the pending support stated in Settings. No NVAPI/NGX bridge is enabled.

The `blockintosh4` runtime preserves the existing FEX and Wine core. It adds
`patches/metalsharp/0003-automatic-metalfx-input-scale.patch`
to the Wine driver and `patches/mullion/0001-automatic-metalfx-output-scale.patch`
to Mullion's presenter and native bridge. The latter establishes native layer
scale before the presenter snapshots it; the presenter uses synchronous window
geometry when reallocating after a resize. Rebuild with
`scripts/build-metalfx-input-runtime.py` from the pinned `blockintosh3` base;
the script verifies both patched source trees and records signed driver/bridge
hashes. The launcher rejects a mismatched runtime.

FEX VKD3D uses its matched Vulkan/MoltenVK stack. Mullion uses matched ARM64X PE
and ARM64 Unix modules from the same clean source build. See
[the graphics update recipe](metalsharp-graphics-update.md).
`WINEDEBUG=-all` remains required by this release's
VKD3D device-creation guidance, so detailed Wine logging stays disabled for FEX.
The launcher's ordinary log still captures setup, graphics selection and exits.
VKD3D's updated native DLLs are staged beside the game with native-only load
overrides. Wine's builtin search rejects these PE files and would otherwise
continue into Mullion. `force_raw_va_cbv` enables Bedrock's root-CBV indirect
draw signatures. Diagnostics record this switch and the selected MetalFX scale.

Development recipe:

```sh
git clone --depth 1 --branch v4.0 https://github.com/metalsharp/MetalSharp-Wine.git artifacts/metalsharp-4-source
git -C artifacts/metalsharp-4-source submodule update --init --depth 1 src/wine
python3 scripts/build-metalsharp-integration.py
python3 scripts/build-game-host.py --engine-root artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh2 --architecture arm64
python3 scripts/build-metal-frame-pacing.py
```

The first step assumes the official checksum-verified 4.0 relocatable runtime
has already been extracted into `artifacts/runtime/engines/metalsharp-wine-4.0-arm64`.
The recipe preserves it, builds the native driver and core, and creates a separate
`metalsharp-wine-4.0-arm64-blockintosh2` tree. The official FEX, Windows PE modules and
graphics binaries stay unchanged; the native Wine core also carries the
scoped child-process host-routing fix. The app bundles that tree and matching hosts;
it does not prefer a previous stock runtime under Application Support.
Runtime provenance and driver hashes are recorded in `sources.lock.json`.

Validation and remaining gameplay checks: see [FEX host parity](fex-host-parity.md).

## Earlier MetalSharp 3.0 observations, before host integration


The user reported successful gameplay using MetalSharp Wine 3.0 (Wine 11.20),
FEX and VKD3D/MoltenVK on an Apple M4 with macOS 27.2 and Minecraft 1.26.5203.0.
Local launch records confirm the FEX/VKD3D selection and clean Wine/Xodus exits:

| Launch log | Time (America/Chicago) | Wine / Xodus exit |
| --- | --- | --- |
| `launch-20261028T072131.244321Z-e3853edd.log` | 02:21–02:23 AM | 0 / 0 |
| `launch-20261028T073000.023589Z-85306c76.log` | 02:30–02:38 AM | 0 / 0 |
