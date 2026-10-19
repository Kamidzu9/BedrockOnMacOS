# Community mcSoda in 0.6.5

Both launchers use [koels-net/mcsoda v0.1.1-blockintosh](https://github.com/koels-net/mcsoda/releases/tag/v0.1.1-blockintosh),
recipe commit `2bbf72092abeaf189443aa89b561451ee626bbd7`. This replaces GameHub
Wine 11 and the former mcSoda 11.0-4 runner. The complete community runtime is
used together; no driver is transplanted between Wine cores.

The launcher requires macOS 15+. Gameplay retains macOS 15.4+ with GPTK 3
and macOS 26.4+ with GPTK 4. The community binaries originally declare 27.0;
installation lowers their Mach-O deployment declarations to 15.4 and ad-hoc
re-signs them. This changes metadata, not imported APIs or compiled code. Running
on older systems still needs validation on those systems.

Run `python3 scripts/setup-mcsoda.py` before building. For an offline build,
pass `--archive /path/to/mcsoda-wine-macos-x86_64-v0.1.1-blockintosh.tar.xz`.
The installer checks the pinned size, SHA-256 and core hashes, extracts into a
temporary directory, validates links, adjusts native deployment/load metadata, re-signs the
results and publishes a new engine directory.
An existing installation is never overwritten. Packaging verifies the entire
installed tree again before copying or signing it.

Development uses `artifacts/runtime/engines/mcsoda-v0.1.1-blockintosh`;
packaging copies it to `backend/runtime/wine`. Game Mode and Preview hosts must
be rebuilt against this runtime's ntdll hash. The historical `gamehub-x64`
storage/CLI ID remains for existing profiles, accounts and shortcuts. The
GameHub FEX/Wine 10 diagnostic choices are independent experiments.

## Audit against the original integration

The original integration is commit `83c3f3e`; GameHub replaced it in `9497429`.

| Previous change | Community replacement / retained integration |
| --- | --- |
| Local `0001-separate-relative-raw-mouse-motion.patch` | Community patches 0007 and 0008. Patch 0008 accumulates NSEvent deltas, sums coalesced raw deltas and sends a separate raw-only event while retaining normal cursor messages. Do not apply the old patch on top. |
| Local `0002-update-d3dmetal-surfaces-on-resize.patch` | Community patch 0005 calls `add_window_client_surface` when creating the D3DMetal surface, bringing it into win32u's normal resize/lifecycle tracking. The old driver's manual surface-array scan is unnecessary. |
| GPTK ntdll hooks and bridge | Community patches 0003 and 0006 provide the non-native code callbacks and macOS pthread/GS handling. The launcher retains `WINE_GPTK_LIBD3DSHARED_PATH`. |
| External GPTK DLL selection over bundled DXMT | Community patch 0004 gives `WINEDLLPATH_PREPEND` priority over runtime builtins. The launcher selects the complete GPTK pair. |
| Synchronization | Community patch 0002 provides CrossOver msync; normal launcher sessions enable it. |
| HiDPI, frame pacing, save recovery, native pickers, GDK/WinRT fixes | Launcher-owned code and separate DLLs remain. The pacing helper now recognizes mcSoda’s CAMetalLayer/WineMetalView pairing, in addition to the previous WineMetalLayer. |

GPTK 4 beta 3 remains the default renderer. Optional GPTK 3 and the per-profile
Metal 3 fallback remain available. The launcher calls Wine directly; it does
not use mcSoda's shell wrapper, which would choose DXMT and create GPTK links
inside the engine. Runtime files remain read-only during gameplay.

Runner changes still run wineboot before restoring the profile's existing
AppData paths and HiDPI setting. Retained `crossover` or `steamuser` folders and
valid recovery markers take precedence over the new runtime's login name.

The community recipe tracks Valve's `experimental_11.0` branch rather than an
exact Wine base commit. The release archive and recipe are pinned here, but
that is not a full reproducible-source claim. See THIRD_PARTY_NOTICES.md.

## Validation

Use `scripts/probe-graphics.py`, `scripts/probe-frame-pacing.py` and
`scripts/verify-native-beta.py` for disposable-prefix runtime checks. The beta
verifier covers host/core matching, GDK/GameInput setup, HiDPI and D3DMetal
resize geometry. Mouse capture, high-polling-rate input and sustained Minecraft
gameplay still need human testing; historical 0.6.3/0.6.4 results do not validate
this new runtime.


Build 36 validation on the development Mac passed 343 regression tests and a
fresh installation reproduced the pinned runtime tree. All 78 native Wine
binaries declare macOS 15.4 or older. The relocated beta passed signatures,
payload hashes, internal links, Python dependencies, host/core matching,
D3D11/D3D12 feature-level checks, native GameInput setup and repair, world/backup
preservation and both registry views. D3DMetal views followed all four timed
resize sizes with HiDPI off and on. Display dimensions toggled
1440×900 → 2880×1800 → 1440×900. GPTK 4 pacing measured 30.535 and 118.860 FPS
for requested ceilings of 30 and 120 FPS. No sign-in or Minecraft gameplay
was performed. These checks ran on macOS 27, not an older supported system.
