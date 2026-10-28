# FEX host and presentation parity — 0.6.6 local candidate

FEX launches inside a native ARM64 Minecraft game app, with the same game
category, Game Mode metadata, compiled icons and Release/Preview separation
as Rosetta. The host loads the selected Wine core in its own process instead
of starting the shell wrapper. It preserves the ARM64 loader's SDK 12 build
version (x18/Windows TEB handling) and default 4 GB PAGEZERO; x86_64 retains its
existing reserved layout. Hosts verify their pinned Wine core and app signature.

The shared setup remains responsible for GDK/threading, WinRT and file pickers,
Microsoft GameInput, SDL controller mappings, user paths, HiDPI, content migration,
treatment-cache settings, Xbox state, logs and the Xodus RAM handoff.

The integrated native driver ports the ordinary Blockintosh fullscreen mask,
exit controls/menu/Dock behavior, host icon preservation and button/wheel raw
motion fixes. MetalSharp's automatic fullscreen promotion is bypassed for our
hosts so both CPU runtimes retain the same reversible native controls. Its
wineboot already checks for a null canonical hostname. The hidden freeze
instrumentation remains exclusive to the diagnostic runtime. GPTK/MetalFX is
still a Rosetta graphics feature.

Presentation helper: universal ARM64/x86_64, injected at the final process only.
The driver marks local and remote layers as WineMetalLayer. Mullion's fallback
creates a plain layer with no delegate, then explicitly attaches it to a
MullionMetalView; the helper tracks that attachment with a weak view owner.
It does not replace Mullion's layer delegate or retain its view indefinitely.
This makes FPS/VSync/opaque-layer policy and window observation reach both
renderers. The initial uncapped probes failed and exposed both missing paths;
those results were not accepted as passing.

## Verified

- Windows x64 GDK ABI probe inside the ARM64 host: DLL load, version range and
  exports passed; process exit 0 (`artifacts/fex-host-gdk-probe.log`).
- Real D3D12 swapchains, VSync off, after a three-second warmup:
  - FEX/VKD3D: 29.997 FPS requested 30; 59.959 FPS requested 60.
  - FEX/Mullion: 30.094 FPS requested 30; 59.977 FPS requested 60.
  These are small rendering probes, not Minecraft performance benchmarks.
  See `artifacts/fex-host-parity-{vkd3d,mullion}/summary.json` and their Wine logs.
- Source-derived ARM64 fullscreen controls: 75 checks, 0 failures; the original
  MetalSharp control has 36 failures (`artifacts/fex-fullscreen-controls-probe.log`).
- Fullscreen/Retina mask: 24 layouts, 0 mismatched samples; original control
  reproduces the defect (`artifacts/fex-fullscreen-mask-probe.log`).
- 111 focused Python tests passed, covering host identity, both FEX Play/Editor
  handoffs, frame pacing, graphics, requirements and shared profile setup.

Interactive packaged check: licensed Minecraft 1.26.6005.0 reached its menu
inside MinecraftFEXGameHost.app using FEX/VKD3D. Window → Zoom restored the
initially maximized window; its green fullscreen control then entered native
fullscreen. The Metal HUD changed from Game Mode Off to **Game Mode On**, with
60 FPS at the menu. This verifies actual macOS Game Mode activation for that
FEX launch, not a gameplay performance improvement. The test used the disposable
comparison prefix; no world was opened. Native Window → Exit Full Screen
restored the window, and closing it returned Wine and Xodus exit status 0. Log: `artifacts/fex-packaged-minecraft-host.log`.

Sustained gameplay and Game Mode activation with Mullion remain interactive
retests. Earlier raw MetalSharp gameplay comparisons remain in
`docs/metalsharp-4-comparison.md`.
