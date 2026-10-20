# External fullscreen and memory audit — 2026-10-19

Reported hardware: 2024 M3 MacBook Air. Installed RAM, affected process,
Minecraft version, renderer and whether pauses recur are not yet known.

## Fullscreen mask defect

The current mcSoda Wine `macdrv_WindowPosChanged` passes `rects.window` in
Windows desktop coordinates to `macdrv_set_window_mask`. Cocoa's `setMask:`
constructs black overlay bars against the local content layer's bounds.
The bridge also omits the usual Wine-pixels-to-Cocoa-points conversion.

For example, a visible fullscreen rectangle at `(-1920,0,1920,1080)` with a
Windows frame extending eight pixels beyond either horizontal edge produces a
mask rectangle at x=-1928 with width=1936. The original mask starts its right
black bar at x=8. Only an eight-pixel strip remains visible, even with a
1920×1080 Metal drawable. The equivalent primary-display window is not covered.
This is a concrete defect matching the report; live Minecraft confirmation
with two monitors remains outstanding.

The fix subtracts the **visible window origin** before submitting the mask,
then applies `cgrect_mac_from_win` exactly once at the Cocoa bridge. Wine's
RetinaMode uses a global factor of two; using the destination screen's backing
scale here would mix two different coordinate conventions. Real monitor/window
origins, Cocoa fullscreen flags, mouse coordinates, drawable sizes, and saved
window frames are unchanged. This does not revive the previous zero-origin
or monitor-reordering experiments.

The patch is saved in `patches/mcsoda/0009-winemac-fullscreen-mask-local-coordinates.patch`
and applied to `~/Developer/mcsoda/patches/series` and its local Wine source.
The `macdrv_init_display_devices` no-op bridge remains a separate compatibility
limitation, but does not explain the demonstrated local-mask arithmetic error.

Run the source-derived native probe:

```sh
python3 scripts/probe-fullscreen-mask.py --wine-source ~/Developer/mcsoda/work/wine
```

It compiles the actual Wine mask method, bridge, Retina conversion, and
WindowPosChanged mask block. Across 24 layouts (primary, left, right, above,
below, diagonal; HiDPI on/off; decorations extending out or intentional inset
bars), the original-code control has 126,114 incorrect sampled points; the
patch has zero. Fullscreen exit removes the overlay. This is a Core Animation
mask test, not a complete dual-monitor gameplay/mouse test.

The rebuilt driver is in `~/Developer/mcsoda/work/build/dlls/winemac.drv/winemac.so`.
Do not label this a published engine update: the installed app, dist archive,
engine pin, release metadata and lockfile have not been updated by this audit.
Before shipping, verify left/right/above/below placements, mixed Retina scales,
HiDPI both ways, cursor/click alignment, exit and re-entry, maximized restore,
and display reconnection in Minecraft. No experimental driver was installed.

## Memory and pause findings

There is **no proven cause yet** for the reported 7 GB / eight-second pause.
Bedrock here launches as a native Windows executable through Wine, not a JVM;
no Java heap or GC flags are configured. The host reserves virtual address
space without committing it, which must not be confused with resident RAM.

Audited paths:

- `launcher_service.py` → `launch-experiment.py` → Xodus → `wine-handoff.py`
  → Wine / MinecraftGameHost. There is one active attempt; the optional
  compatibility retry waits for failure and cleanup before another attempt.
- Default Wine logging is `-all,err+all,warn+seh`. Game output goes directly to
  the persistent launch file; Python reads it in 64 KiB pieces. Its partial
  line buffer is bounded. The Swift displayed log is bounded, but previously
  each pipe callback queued a new main-actor Task retaining its text. A busy
  UI could accumulate unlimited pending tasks despite the displayed-log cap.
- Activity output now has a 128 KiB pending tail and one scheduled delivery,
  coalesced at 100 ms. Full raw runtime output remains in the existing file.
  The staged-game marker survives tail trimming. A native stress probe feeds
  64 MiB while delivery is stalled and verifies bounded tail, final output,
  concurrent access and subsequent reuse.
- The Metal helper previously lacked an autorelease pool around per-frame
  Cocoa calls on Wine's rendering thread. A source-controlled native probe
  replaces drawable acquisition with a callback producing temporary objects.
  Over 10,000 calls under a long-lived outer pool, the old helper retains
  10,000 temporaries; the new scoped pool retains zero (peak one). This
  demonstrates the lifetime improvement, not a measured 7 GB game leak.
  Apple's [thread memory guidance](https://developer.apple.com/library/archive/documentation/Cocoa/Conceptual/Multithreading/CreatingThreads/CreatingThreads.html)
  describes the same requirement for long-lived Cocoa threads.
- The native FPS limiter waits at most one frame interval (allowed caps
  1–1000 FPS), with no GPU wait while holding its pacing lock. There is no
  intentional eight-second pause there. `launcher_presence.write_state` has
  an eight-second HTTP timeout, but runs on its background heartbeat thread;
  cleanup joins it only when launch exits. It does not pause game rendering.
- Xodus decrypts once before launch onto a RAM disk sized for anonymous images
  plus named handoff copies (`2 * encrypted image sizes + 64 MiB`). Assets are
  symlinked, not copied in full. Both image copies remain until Wine exits;
  this is a finite launch-time memory cost, not evidence of recurring growth.
  Detach and registry/presence cleanup happen after Wine returns.

## Reproducing the remaining pause

The helper now accepts `BOM_METAL_PERFORMANCE_TRACE=1` for opt-in diagnostics.
Carry it in the environment of the normal launcher backend launch, using the
new helper build. It emits a five-second process footprint/resident sample and
samples around frame gaps / `nextDrawable` waits of at least 0.5 seconds.
Entries include PID and monotonic time, not credentials. Geometry events now
include screen/view rectangles, Wine layer scale and actual screen scale.

Interpret `reason=nextDrawable-wait` as time actually spent acquiring the
Metal drawable; `reason=frame-gap` only means no acquisition for that interval
and can also result from minimization, deliberate caps or game-side work.
Neither alone establishes GPU failure, swapping or GC. Compare with macOS
memory pressure, swap growth and a process stack sample during the stall.
If the AppKit thread also stalls, the periodic sample will be delayed too.

Do not prescribe a smaller JVM heap, force periodic memory purges, or change
renderer/cache limits without game-process measurements. The original report
still needs a live reproduction with the affected process and RAM capacity
identified.

## Verification completed

- mcSoda x64 `winemac.so` compiled; Mach-O `minos` verified as **15.4**.
- Native launcher Release build passed (`artifacts/native-audit-build`).
- 26 Python tests passed: process streaming (5), video settings (13),
  launch diagnostics (8).
- Source-derived mask probe: original fails, corrected code passes 24 layouts.
- Swift log stress probe: 64 MiB producer flood passes with bounded pending UI
  storage, plus split startup marker, Unicode, concurrent producers and reuse.
- x64 helper lifetime probe: original 10,000 live temporary objects at the end
  of the loop; corrected helper zero live / one peak, on the same synthetic
  drawable callback. No GPU workload or game is run by this probe.

Native helper/control commands:

```sh
python3 scripts/build-metal-frame-pacing.py --output artifacts/fullscreen-memory-audit/libBlockintoshMetal.dylib
xcrun clang -arch x86_64 -fno-objc-arc -Wall -Wextra -Werror -framework Foundation -framework QuartzCore tests/metal_pacing_pool_probe.m -o /tmp/blockintosh-metal-pool-probe
/tmp/blockintosh-metal-pool-probe "$PWD/artifacts/fullscreen-memory-audit/libBlockintoshMetal.dylib"
xcrun swiftc -module-cache-path /tmp/blockintosh-module-cache native/BedrockOnMacOS/Sources/BedrockOnMacOS/LauncherLogBuffer.swift tests/log_buffer_probe.swift -o /tmp/blockintosh-log-buffer-probe
/tmp/blockintosh-log-buffer-probe
```

## Packaging follow-up

At the owner's request, the fixes were subsequently packaged as **0.6.5 build 42**
in `artifacts/Blockintosh-Beta-0.6.5-build42.zip`. This supersedes the source-only
packaging status earlier in this audit. The candidate uses the derived
`mcsoda-v0.1.2-blockintosh-fs1` engine and the prepared Python 3.13 runtime;
its runtime/input hashes are pinned in the lockfile. The derived engine archive
is local and its reserved release URL is not published. Prior build 41 and the
installed `/Applications` app are preserved. Live verification limits above
still apply.

## Build 43 menu-bar and native-exit follow-up

The owner reports that the system menu bar overlaps native fullscreen exit
controls and may disappear after changing Minecraft's own fullscreen setting.
The new `0010-winemac-fullscreen-controls-and-menu-bar.patch` adds coordinated
AppKit menu/titlebar auto-hide, preserves native decorations while Windows
requests borderless styles, and applies the latest requested styles after exit
or failed entry. Native exit is allowed even when Windows reports maximized.
The non-captured Windows fullscreen path uses reversible menu/Dock auto-hide
instead of raising the game window above the menu bar. Presentation is restored
on windowed mode, deactivation, minimization, hiding and Space changes; transient
native fullscreen flags are not saved as the normal windowed baseline. Explicit
captured-display mode retains its previous shielding behavior.

The source-derived state probe runs **75 checks** with zero failures on arm64
and x86_64; its original-code control fails 36 checks. It covers twenty settings
cycles, native transitions/exit, deferred styles, failed entry, menu restoration,
visibility/Space/activation and the explicit capture-level policy. The 24-layout
external-display mask regression still passes. The driver builds with macOS
15.4 minimum. These tests validate state policy, not actual titlebar pixel
placement or Minecraft gameplay on the reported display arrangement.

The local ZIP candidate is `artifacts/Blockintosh-Beta-0.6.5-build43.zip`, using
engine `mcsoda-v0.1.2-blockintosh-fs2`; build 42 and installed apps are preserved.
Both runtime patches and the derived archive/input/tree hashes are pinned.

```sh
python3 scripts/probe-fullscreen-controls.py --wine-source ~/Developer/mcsoda/work/wine
python3 scripts/probe-fullscreen-controls.py --wine-source ~/Developer/mcsoda/work/wine --arch arm64
```

Live diagnostic follow-up: using the final patched Wine driver and an isolated
prefix, the native host now exposes the Window menu. Native fullscreen entry,
the enabled Exit Full Screen action returning to a standard window, and a
simulated in-game borderless fullscreen on/off cycle with restored controls and
menu were exercised through macOS accessibility. The test window was closed.
The final patch also initializes Wine menus when the native app host is already
Regular; the former activation-policy guard skipped them. No Minecraft/account
or player-save data was used. Actual game/titlebar positioning on the owner's
monitor layout remains to be confirmed.


## Subsequent tester reports

The user reports that the affected tester's 7 GB spike/eight-second freeze is
resolved with build 44. The exact cause was not isolated. New movement/click
jitter and pointer/menu alignment reports are tracked in `mouse-input-audit.md`;
these are not evidence that the memory pause returned.
