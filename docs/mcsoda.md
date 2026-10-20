# Community mcSoda in 0.6.5

Both launchers use [koels-net/mcsoda v0.1.2-blockintosh](https://github.com/koels-net/mcsoda/releases/tag/v0.1.2-blockintosh),
recipe commit `c8cc258aee6c039385f72ae9b1679b9bb91e8f2e`. This replaces GameHub
Wine 11 and the former mcSoda 11.0-4 runner. The complete community runtime is
used together; no driver is transplanted between Wine cores.

The launcher requires macOS 15+. Gameplay retains macOS 15.4+ with GPTK 3
and macOS 26.4+ with GPTK 4. Wine and its compiled dependencies are built with
`MACOSX_DEPLOYMENT_TARGET=15.4` and refuse newer-than-target APIs at compile
time. Installation still rewrites any remaining Mach-O deployment declarations
to 15.4 and ad-hoc re-signs them. Running on older systems still needs
validation on those systems.

Run `python3 scripts/setup-mcsoda.py` before building. For an offline build,
pass `--archive /path/to/mcsoda-wine-macos-x86_64-v0.1.2-blockintosh.tar.xz`.
The installer checks the pinned size, SHA-256 and core hashes, extracts into a
temporary directory, validates links, adjusts native deployment/load metadata, re-signs the
results and publishes a new engine directory.
An existing installation is never overwritten. Packaging verifies the entire
installed tree again before copying or signing it.

Development uses `artifacts/runtime/engines/mcsoda-v0.1.2-blockintosh`;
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
| Synchronization | The runtime includes community patch 0002, but the launcher selects standard Wine server synchronization. No msync launch option is exposed. |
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


## 0.6.5: launch stability, user paths and Metal presentation

A user-reproduced freeze was sampled while the game was still running. The
Minecraft main thread and multiple workers were blocked acquiring Wine's
`fd_cache_mutex` in `NtClose` (`sysv_NtClose+0x4b`); a streaming worker was also
blocked in `server_get_unix_fd`. Other threads were waiting through msync.
The user subsequently confirmed that freezing and crashing were resolved.
The launcher selects standard Wine server synchronization. This sample alone
did not establish msync as the cause. Only the selected prefix’s Wine server
restarts when switching away from an existing msync session.

Routine `__processing_throw` tracing is replaced with SEH warnings/errors.
Full `--debug-channels=-all,+seh` tracing remains an explicit diagnostic choice.
The `NtQueryWnfStateData` unimplemented-function error also occurred in an older
GameHub session that later exited successfully; it is not established as this
freeze's cause.

The Windows API probe first found USERPROFILE/CSIDL_PROFILE pointing at steamuser
while AppData pointed at crossover. Updating only Volatile Environment and
ProfileImagePath did not survive Wine startup. The retained user's Profile and
LocalAppDataLow Known Folder GUID bindings are now explicit in both Shell Folder
registry views, alongside AppData/Local AppData and the active SID ProfileList
entry. Environment, Known Folder APIs and temp write/delete checks now agree
across a Wine restart. Owner access is restored only for locally owned player
data; linked add-ons and their targets are preserved.

The native Metal helper is now loaded even without saved frame pacing. It makes
Wine Metal surfaces opaque and uses asynchronous presentation, and records
`BOM_METAL_SURFACE` properties. Apple silicon fullscreen, opaque RGB content and
other macOS display conditions still determine Direct-to-display selection;
opaque setup is not proof that the HUD reports Direct. See Apple's
[window and Metal presentation requirements](https://developer.apple.com/documentation/metal/managing-your-game-window-for-metal-in-macos).


### GDK certificate crash

A tester's partial build-36 crash dump differs from the sampled menu hang:
`xgameruntime+0x23b1` dereferences RDX+0x20 with RDX zero. The shipped DLL's
disassembly maps that instruction to `certContext->hCertStore` in
`httpclient_ObtainThumbprints`. The new local GDK patch rejects a missing
certificate and preserves an explicit WinHTTP error, supplying a TLS failure
when WinHTTP fails without setting one. The deterministic certificate probe
covers null-success, failure with zero error, explicit connection failure and
a valid certificate pointer. Missing TLS information is returned as failure;
the patch does not fabricate certificate data. Tester startup remains to be
verified, and the excerpt does not establish why its certificate was absent.


### Direct presentation investigation

The fullscreen D3DMetal probe reports native fullscreen, an opaque window and
an opaque asynchronous Metal layer, while the captured HUD reports Composited.
Removing Wine’s backing-image contents and declaring all ancestor layers opaque
did not change that result; those experimental changes are not shipped. A native
ARM Metal control, without Wine or D3DMetal, also reported Composited, including
a manual user check. Capture/overlay apps were present during the investigation;
this does not establish the precise system-level cause.

The launcher retains the public Metal configuration required for Direct
eligibility. `BOM_METAL_WINDOW` records native fullscreen, screen coverage,
window/layer opacity and drawable dimensions without taking screenshots. Use
macOS native fullscreen (the green window button); a Windows borderless window
can cover the display without entering native fullscreen. The HUD remains the
actual-mode check. This session has not verified Direct presentation.

## Build 42 local fullscreen test candidate

Build 42 uses the derived `mcsoda-v0.1.2-blockintosh-fs1` engine. The upstream
v0.1.2 deployment-target fixes remain intact; only the rebuilt macOS window
driver is replaced, using the checked-in local fullscreen mask patch. Runtime
archive and input/tree hashes are pinned in `sources.lock.json`, with upstream
provenance retained. The derived release URL is reserved and **not published**;
for local runtime setup, pass `--archive artifacts/mcsoda-wine-macos-x86_64-v0.1.2-blockintosh-fs1.tar.xz`.
The packaged app already contains the complete engine and needs no download.

See [fullscreen/memory audit](fullscreen-memory-audit.md) for validation limits.

Build 43 additionally uses local engine `mcsoda-v0.1.2-blockintosh-fs2`, adding
`0010-winemac-fullscreen-controls-and-menu-bar.patch`. Its local archive is
`artifacts/mcsoda-wine-macos-x86_64-v0.1.2-blockintosh-fs2.tar.xz`; use `--archive`
for source setup until its reserved release URL is published. The app ZIP
contains the complete runtime.

Build 44 uses local engine `mcsoda-v0.1.2-blockintosh-fs3`, adding the native game
host icon-preservation patch 0011. Local source setup uses
`--archive artifacts/mcsoda-wine-macos-x86_64-v0.1.2-blockintosh-fs3.tar.xz`;
its reserved GitHub release URL remains unpublished.


Build 45 uses local engine `mcsoda-v0.1.2-blockintosh-fs4`, adding patch 0012
for raw button/wheel separation. Local setup uses
`--archive artifacts/mcsoda-wine-macos-x86_64-v0.1.2-blockintosh-fs4.tar.xz`;
the reserved release URL remains unpublished. See `mouse-input-audit.md` for
validation and the separately unresolved pointer-alignment report.
