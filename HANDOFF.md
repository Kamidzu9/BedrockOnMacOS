# Beta release handoff for Claude

## Requested next step

Prepare the next Blockintosh beta release and patch notes from this local commit.
The user approved shipping this as a beta latency improvement. This handoff does
not mean a release has already been built, tagged, pushed or published. Choose
version/build numbers using the repository release process; do not reuse an old
0.6.5 test bundle. Base before this work: `4efca26`, 0.6.6 beta build 72.

## Changes to release

- `native/metal_frame_pacing.m`: recognized Wine CAMetalLayer pools now default
  to two drawables, reapplied after renderer resets, with VSync on or off.
  `BOM_METAL_DRAWABLE_COUNT=3` restores the old pool size for comparison/rollback.
  This bounds native buffering, not Minecraft, DXGI or GPU queues.
- Opt-in `BOM_INPUT_LATENCY_TRACE=1`: aggregate input event age/counts at Wine's
  AppKit boundary and per-layer frame acquisition/helper/drawable timing.
  No key identities, typed text, button identities or coordinates are recorded.
- Additional `BOM_METAL_PRESENT_TRACE=1` with input tracing records native drawable
  acquisition-to-presentation age; disabled by default.
- Added repeatable diagnostic runner/analyzer and D3D11 input probe, plus native
  pool regression coverage. Fixed the D3D12 probe's missing `-lgdi32` link flag.
- Details, commands and limitations: `docs/input-latency-investigation.md`.

## Evidence and limits

Universal helper compilation with warnings treated as errors passed. Native pool
checks passed on ARM64 and x86_64/Rosetta; shortcut probe passed 136 checks;
launcher video tests passed 14 tests. D3D12 smoke checks presented successfully
with VSync on/off and a 60 FPS cap. See investigation document for details.

The automated 36-trial matrix used a small D3D11 clear workload, three repetitions
for GPTK 4/Metal 4, GPTK 3 and DXMT, both VSync modes and two/three drawables.
All 18 pairs favored two drawables for native acquisition-to-presentation age.
Median paired reduction with VSync on was about 8.4 ms; off was 1.0–2.3 ms.
These are synthetic presentation results, NOT physical input-to-screen gains.
VSync-on throughput stayed around 120 FPS. Uncapped throughput fell in some
renderers (notably GPTK 4/DXMT); frame-time and synthetic response percentiles
were mixed. No blanket stutter fix is established.

Actual Minecraft 1.26.6005.0 keyboard checks ran on Rosetta/GPTK 4/Metal 4 in a
new local Creative/Peaceful world, multiplayer off. Movement, jump and inventory
responded in both VSync modes. Keyboard AppKit mean/max ages: off 4.809/13.904 ms,
on 4.273/11.103 ms (43 events each). No matching Minecraft baseline was captured;
these numbers cannot establish improvement or rank VSync modes. Automated raw
mouse-look/item activation could not be reliably verified. FEX input traces
exist from earlier manual testing, but its Metal layer was not recognized by
this frame tracer; do not claim this buffering benefit is proven for FEX.
The user subjectively reported a slight improvement; manual comparisons varied.

## Suggested player-facing patch notes

- Adjusted native frame buffering to reduce queued-frame latency on supported
  Wine graphics paths, with VSync enabled or disabled.
- Added opt-in input and frame timing diagnostics for investigating responsiveness.
- Results may vary by runtime, renderer and workload; uncapped FPS may be lower
  in some configurations. Further feedback on input delay and stuttering is welcome.

Avoid “input lag fixed,” “stutter eliminated,” or advertising the synthetic 8.4 ms
result as a Minecraft input-latency reduction. This is an experimental beta change.

## Release preparation

Follow the existing repository packaging/signing/release procedure. Rebuild from
this commit so all helper changes are bundled. Verify version/build metadata and
helper provenance rather than distributing an earlier local test artifact.
Local `artifacts/Blockintosh-0.6.6-Latency-Candidate.app` was used for gameplay;
it predates the additional per-present trace and is not a final release package.
The installed `/Applications/Blockintosh.app` was not modified. Do not package
raw logs, accounts, profiles, worlds, disposable prefixes or diagnostic artifacts.
Tracing should remain disabled by default in release use.

Local evidence (ignored by Git) is in `artifacts/input-latency-automated/`,
`artifacts/input-latency-real-events/`, `artifacts/input-latency-diagnostic/`, and
`artifacts/minecraft-input-tests/`. These paths may not exist on another machine;
the investigation document retains the relevant results in Git. Original launcher
settings were restored to Rosetta/DXMT/VSync off/Unlimited; the new test world
was saved normally. No existing world was used in the automated gameplay checks.

No release version bump, push, tag, release upload or publication was performed
as part of this commit. Repository commits must omit AI attribution and
Co-authored-by trailers.

---

# Historical handoff (superseded where noted above)

# Handoff — 2026-10-20

Covers two repositories: this one (`Bedrockonmacos`) and `koels-net/mcsoda`,
checked out at `~/Developer/mcsoda`.

## Latest: DXMT setting and intermittent-freeze investigation — 2026-10-20

This section supersedes older statements below that no Minecraft gameplay was
performed. It does not supersede the historical release/build provenance.

### Implemented locally

- Added per-profile **Runtime → Advanced compatibility → Use DXMT (DirectX 11)**.
  DXMT uses the pinned mcSoda engine's builtin D3D11/DXGI/Winemetal libraries;
  D3D12/D3D12Core and optional `amd_ags_x64` are disabled. Required runtime files
  are checked. Experimental CLI rejects conflicting DXMT/D3D12 or custom DLL
  paths; MetalFX remains restricted to GPTK.
- Disabling AMD AGS is distinct from GPTK's **AMD Compatibility Mode adapter
  identity**. A GPTK 4 DX11-only probe still advertises that identity and
  successfully creates D3D11. Do not claim AGS disabling turns off that identity.
- Built and opened `artifacts/Blockintosh-DXMT-Local.app` using
  `python3 scripts/build-native-app.py --development --output artifacts/Blockintosh-DXMT-Local.app`.
  It uses the source backend. Latest UI help-text wording may require a rebuild.
  No installed app was replaced and no new release ZIP was published.
- 64 relevant graphics/development tests and the native Swift build passed.
  The broader 366-test run had six failures and one error outside this change
  (older video expectations, `/private` path differences and socket sandboxing).

### Freeze report and investigation

Affected user: occasional startup or world-loading freeze; macOS **27.0.1**,
**16 GB MacBook Air**, probably M4 (possibly M3). Minecraft version, locale,
matching launch logs and recovery behavior remain unconfirmed. The screenshot's
locale/DXMT suggestions are hypotheses, not established causes.

WineGDK issue 26 describes a Linux world-creation-at-0% issue, closed after an
XNetworking security-info fix. Inspected local upstream GDK source already has
the corresponding implementation; the affected user's binary is not verified.
Do not assume the same root cause. Reference:
https://github.com/Weather-OS/WineGDK/issues/26

Added `scripts/probe-runtime-locale.py` and `tests/runtime_locale_probe.c`:
four disposable-prefix Win32 locale/format/timezone/keyboard probes completed
without hanging. Mixed German CTYPE/numeric/time and English messages produced
user en-US/system de-DE with English formatting and Berlin timezone. This is
not full WinRT globalization validation or a reproduction of German macOS.
No locale-forcing preference or global locale change was added. Launch
telemetry now allowlists LANG/LANGUAGE, relevant LC_* variables and TZ; 28
related tests passed. Details: `docs/startup-freeze-investigation.md`.

### Longer local DXMT test — completed

Minecraft **1.26.5203.0**, M4 **Mac16,1**, **16 GiB**, **macOS 27.0.1**,
1800×1024, DXMT/D3D11 with D3D12 and AMD AGS disabled. This local Mac is not
confirmed to match the affected user's Air.

- **18m08s** sampled observation including shutdown; **200 memory samples**.
- Created separate **Soak Test** Creative world with multiplayer off; saved and
  reloaded twice. **Three loads reached spawn**, about **11m37s with a world
  loaded across sessions**, including pause/settings menus. Original My World
  was not used. Test world remains saved.
- No startup/loading freeze reproduced and no two-second watchdog stall before
  final Save & Quit returned to the world list. The watchdog arms after the
  first drawable, so it cannot rule out a pre-first-frame hang.
- Footprint peak **3.751 GiB**; third world session **3.573–3.679 GiB**;
  final sample **3.613 GiB**. Metal allocation peak **0.444 GiB**. No runaway
  growth observed within this duration; a slower leak remains possible.
- **Shutdown issue found:** native Quit closed the window but the game process
  remained alive. A **2.444-second watchdog stall** occurred during subsequent
  shutdown observation. Captured a three-second stack sample; Cocoa main thread
  was in its event loop, which is insufficient to establish cause. After the
  world was saved, stopped only test PID 54305 with SIGTERM and verified exit
  (Wine -15 / Xodus 143). Do not describe this as a clean exit or a completely
  stall-free run. Metal HUD placement was restored to top-right.

Local evidence: `artifacts/dxmt-soak-test/{summary.json,memory.csv,shutdown.sample.txt,README.md}`.
Persistent launch log:
`~/Library/Application Support/BedrockOnMacOS/logs/launches/launch-20261020T222255.226438Z-3e216103.log`
and matching `.events.jsonl`. Artifacts are local/ignored; do not assume they
are available in a fresh checkout or upload raw logs without reviewing them.

### Next steps / limits

Obtain the affected user's matching launch log/events and game/version/profile
information. Compare the same workload with normal GPTK, GPTK DX11-only and
DXMT separately; no matched GPTK soak or repeated cold-launch stress test was
performed. Investigate the lingering process after native Quit separately.
Only test a child-process en-US locale if captured settings support that
hypothesis. DXMT passed these local world-loading trials; it is **not proven
as a fix** for the reported intermittent freeze.

No commit, push, public release or replacement of installed applications was
performed for this DXMT/freeze work. The working tree contains other ongoing
MetalFX/ray-tracing changes; preserve them and inspect the diff before staging.

## Ray tracing renders on GPTK 3 — 2026-10-20

Minecraft's ray-traced worlds render on the installed GPTK 3.0 renderer. GPTK 4
aborts while building acceleration structures, in
`D3D12GraphicsCommandListMTL::BuildRaytracingAccelerationStructure`, on both its
Metal 4 and Metal 3 backends, and the game is SIGKILLed with a black window.
Select GPTK 3 per profile (`graphicsBackend: d3dmetal-gptk3`); no launcher
source change is needed, and no MetalFX bridge or DXR environment variable is
involved.

Metal System Trace captures show the game is GPU-bound at 99.7% busy, with CPU
encoding under 3% of wall. Frame pacing, vsync, drawable waits and memory
bounding cannot improve it. Cost is per-pixel: 52% of the pixels gave 1.74x the
frame rate, so a smaller window or lower display resolution is the available
lever. `Build BVH 2` per frame is the first direct evidence of per-frame
acceleration-structure rebuilds.

Measured dead ends, not to be retried: `upscaling_percentage` and
`target_resolution` are both inert, and scaling `CAMetalLayer.drawableSize`
reduces no cost because the game still renders at the window size. In-game
upscaling remains unavailable and is a separate unresolved issue. Washed
surfaces and ghosting are still unexplained. See `docs/gptk3-raytracing.md`.

## Latest status: upstream mcSoda build 46

This supersedes the engine/version/build snapshot below. Build 46 uses complete
mcSoda recipe `2e65fdd4d801f6df18b96966db5cd93d4f6782b7`, Valve base
`7fc704ef49c50e9702c9983a5250d5738697bb04`, and engine `mcsoda-2e65fdd4d801`.
Upstream patches 0009–0012 are byte-for-byte identical to the earlier local
copies, so they are not applied again. The fresh source build targets 15.4;
all 61 shipped native files meet that floor without lowering declarations.
The installed engine/archive/core/tree hashes and source snapshot are pinned.
No upstream release asset exists for these commits; setup uses the local
`artifacts/mcsoda-2e65fdd4d801.tar.xz` archive instead of an unpublished URL.

The source checkout is `upstream/mcsoda`, currently a link to
`/private/tmp/blockintosh-mcsoda-2e65fdd4`; build paths must not contain spaces.
See docs/mcsoda.md for reconstruction and source packaging instructions.
The app uses the existing Python 3.12 venv plus private checksum-pinned macOS 15
OpenSSL/XZ/SQLite/mpdecimal bottles; it does not package Homebrew Python 3.15.

358 regression tests, source-derived fullscreen/raw-input controls, GPTK 3/4
D3D11/D3D12 feature-level probes, GDK threading/certificate probes, 30/120 FPS
presentation, and the complete relocated beta verifier pass on Apple M1/macOS
27.0.1. The verifier covers both hosts, fresh/repeated GameInput setup, repair,
fixture save/backup preservation, registry views, HiDPI and timed resizing.
No sign-in or Minecraft gameplay was performed. Older macOS, live rapid-click
and cursor alignment, and the reported saved-60-FPS UI path still need testing.

Candidate app: `artifacts/beta-0.6.5-build46/Blockintosh-Beta.app`.
Candidate ZIP: `artifacts/Blockintosh-0.6.5-beta-build46.zip`.
Results: `docs/mcsoda-compatibility.md` and `artifacts/mcsoda-latest-*.log`.
No installed app, player saves, or accounts were replaced. No push or public
release was performed. Historical notes below describe their earlier builds.

## Latest additional report: saved 60 FPS cap bypass

The tester confirms 60 FPS was saved in Blockintosh, but the D3D12 HUD shows
about 143 FPS. Added an actual D3D12 swapchain pacing probe and host/fullscreen/
Metal 4 options to `scripts/probe-frame-pacing.py`. Local 60 FPS measurements
are 59.994 (D3D11), 59.996 (D3D12 Metal 3), 59.993 (D3D12 Metal 4), and 59.991
(D3D12 fullscreen through the native Game Mode host). All 13 launcher video
unit tests pass. The supplied log contains three launches applying 144 FPS,
with final child `BOM_METAL_MAX_FPS=144` and the helper injected. It does not
show a 60 FPS cap being ignored. Whether selecting 60 and applying persists
in the launcher is unconfirmed. No limiter implementation change or new ZIP
was made for this report. See `docs/frame-pacing.md`.

## Latest status: build 45 input candidate

This section supersedes historical pending/push status below. The user confirmed
build 44's fullscreen/icon fixes and reports that the affected tester's 7 GB
spike/eight-second freeze is resolved. The precise memory cause remains unisolated.
mcSoda main now includes deployment fixes and patches 0009–0011 at `7c3947b`.
The user requested local commits on main in both repositories. No push or
public release is authorized by that request.

New reports: movement/rapid-click jitter in windowed/fullscreen modes, and visible
pointer/menu click-position mismatch. The later log confirms HiDPI off and a
1920×1080 external screen right of the 1470×956 built-in display, with its
Cocoa origin at (1470, -124). The offset trigger is still unknown. A local
patch 0012 separates raw button/wheel packets from cooked cursor positions;
source-derived probes pass 10,217 checks per architecture (original: 10,078
failures). Driver minos is 15.4. The patch is recorded locally in both repos; it has not been pushed.
Build 45/fs4 is a test candidate. The click-motion defect is verified; actual
Minecraft jitter and cursor alignment require tester verification. See
`docs/mouse-input-audit.md`; do not label the cursor offset solved.

## Build 44 game Dock icon follow-up — 2026-10-19

Owner disliked the raw square Minecraft Dock icon. The rounded Icon Composer
artwork was already bundled; Wine menu initialization overwrote it with the
Windows HICON. Host metadata now opts into `BlockintoshPreserveApplicationIcon`
and runtime patch 0011 skips that override for opted-in hosts, preserving
Release/Preview native icons. Other Wine applications retain their old behavior.
Host bundle version is 3. Replacing the app and restarting Minecraft is required
for an existing game process's icon to change.

Local candidate: `artifacts/Blockintosh-Beta-build44/Blockintosh-Beta.app` and
`artifacts/Blockintosh-Beta-0.6.5-build44.zip`. Engine fs3 retains fullscreen and
memory fixes; all three runtime patches are pinned. Installed apps were not
replaced. See `docs/native-game-icon.md`.

## Build 43 fullscreen controls follow-up — 2026-10-19

New owner reports: native fullscreen menu/titlebar overlap, and menu bar missing
after toggling Minecraft fullscreen. Applied mcsoda patch 0010 in addition to
0009. It coordinates native menu/titlebar auto-hide, allows native exit while
maximized, defers Windows borderless decorations until native exit/failure, and
uses/restores AppKit auto-hide for non-captured game fullscreen rather than a
window above the menu bar. Source-derived controls probe: 75 checks pass on
arm64/x64; original fails 36. Mask regression still passes 24 layouts. Driver
minos remains 15.4. Actual Minecraft/titlebar visual checks remain necessary.

Local candidate: `artifacts/Blockintosh-Beta-build43/Blockintosh-Beta.app` and
`artifacts/Blockintosh-Beta-0.6.5-build43.zip`; engine fs2, both patches pinned.
Build 42 and installed apps remain preserved. See the audit for details.

## Build 42 ZIP follow-up — 2026-10-19

Owner requested a rebuilt ZIP. Local candidate: `artifacts/Blockintosh-Beta-build42/Blockintosh-Beta.app`
and `artifacts/Blockintosh-Beta-0.6.5-build42.zip`. It includes the patched
window driver plus UI log bounding and Metal autorelease cleanup. Engine ID
is `mcsoda-v0.1.2-blockintosh-fs1`, with a locally derived, checksum-pinned
archive; its reserved GitHub release URL is not published. The existing
upstream v0.1.2 provenance is retained in `sources.lock.json`. Use the prepared
`artifacts/launcher-python-framework/bin/python3` (3.13) for packaging; the
Homebrew 3.15 environment fails the older-macOS deployment check. Build 41 and
installed apps are preserved. Live fullscreen/mouse and freeze verification
remain pending. This supersedes source-only packaging status below.

## Audit follow-up — 2026-10-19

A new mask-only `0009-winemac-fullscreen-mask-local-coordinates.patch` is now
in mcsoda's patch series and applied to its local Wine source. This is different
from the reverted coordinate experiments below: desktop window/monitor/mouse
origins remain intact. The black fullscreen mask incorrectly used desktop
coordinates as local layer coordinates and omitted Retina conversion. A probe
compiled from the actual Wine code reproduces 126,114 incorrect black-mask
samples in the original, and zero with the fix across 24 layouts. The x64 driver
builds with minos 15.4. A real dual-monitor game/mouse check is still needed;
no installed app, dist archive, engine pin or release metadata was changed.

The reported 7 GB / eight-second freeze is not yet reproduced. Hardware was
identified as a 2024 M3 Air; RAM and affected process remain unspecified.
Launcher source now bounds pending Activity output to 128 KiB/one delivery and
scopes render-thread autoreleases per drawable acquisition. Native flood and
old/new pool controls pass; these are boundedness/lifetime fixes, not proof of
the reported game's leak. Optional `BOM_METAL_PERFORMANCE_TRACE=1` records
process memory and frame gaps/drawable waits. Native release build and 26 Python
process/video/diagnostic tests pass. See `docs/fullscreen-memory-audit.md` for
findings, limits and verification. New helper build is kept separately under
`artifacts/fullscreen-memory-audit/`; installed apps were not replaced.

## Shipped: pipe2 / macOS &lt; 27 launch fix

**Root cause (recap):** `mcsoda-v0.1.1` was built on macOS 27 with no deployment
target, so Wine linked `_pipe2` (macOS 27+). Testers on 26.x got a misleading
GPTK `ntdll.so` path error; the real failure was the missing symbol.

**Fix in mcsoda** (local `main`, ahead of origin):

- `ee5daef` / `25ccbd9` — Wine `MACOS_MIN=15.4`, `-Werror=unguarded-availability-new`,
  `ac_cv_func_pipe2=no` / `dup3=no`, bootstrap/patch repairs.
- `c8cc258` — same deployment target + availability errors for **all compiled
  deps** in `0-bootstrap.sh`, stamp invalidation, minos check in `check.sh`.

**Wired into Blockintosh:** build **41**, engine `mcsoda-v0.1.2-blockintosh`.
`sources.lock.json`, `ENGINE_VERSION`, news/docs updated. App at
`artifacts/Blockintosh-Beta.app` and zip
`artifacts/Blockintosh-Beta-0.6.5-build41.zip`.

**Proven:** tester (and owner) on **macOS 26.6** can launch with v0.1.2. That
was the missing empirical proof for the pipe2 fix.

**Not pushed/published yet:** mcsoda commits past origin, and the GitHub
release `v0.1.2-blockintosh` URL in the lockfile. Local install used
`setup-mcsoda.py --archive …/mcsoda-wine-macos-x86_64-v0.1.2-blockintosh.tar.xz`.
Current archive sha256
`9eea39c2619cc567cc907a78437e6a28d74537d2eb5ab4a4d9b23d8275241052`
(270025508 bytes) — update lock if you rebuild the tarball.

---

## Open: external-monitor native fullscreen (content strip)

### Symptom

Native macOS fullscreen (green button) of Minecraft on an **external** display
shows a **narrow vertical strip** of the game on one side and black elsewhere.
Built-in panel fullscreen is fine. GPTK HUD still reports e.g. `1920x1080`.
Audio/game still run.

Owner layout when reproducing:

- Built-in Retina: main, scale 2, Cocoa `(0,0 1800×1169)`
- BenQ GW2480: secondary, scale 1, Cocoa `(-1920,0 1920×1080)` (**left** of laptop)

`BOM_METAL_WINDOW` (HiDPI off) during a bad fullscreen:

```
drawable=1800,1024
→ 1920,1018
→ nativeFullscreen=1 coversScreen=0 drawable=1920,1018
→ nativeFullscreen=1 coversScreen=1 drawable=1920,1080
```

So AppKit/Metal layer size can look correct while the picture is still wrong —
not a simple “forgot to resize the CAMetalLayer” bug alone.

### Workaround that works

Make the **external display the macOS main display** (System Settings →
Displays), or place it to the **right** of the built-in so its Windows origin
is not negative. Then native fullscreen on that monitor is OK.

Also documented separately: green button often needs **two** clicks when Wine
has the window maximized (restore, then fullscreen) — see `docs/game-mode.md`.
Not the same bug as the strip.

### Failed fix attempts (do not revive blindly)

All were tried live against `/Applications/Blockintosh-Beta.app` by replacing
`runtime/wine/lib/wine/x86_64-unix/winemac.so`. **Stock v0.1.2 `winemac.so` was
restored** afterward (from the release tarball). There is **no** `0009` patch
on mcsoda `main` now; wine sources under `work/wine` were reverted to
pre-experiment `cocoa_*` for those edits.

1. **Sync `wineFrame` on `windowDidEnterFullScreen`** (exit already synced).
   Did not fix the strip; `drawable` was already reaching 1920×1080.

2. **Lie that fullscreen Wine rect is `(0,0,w,h)`** when the display has a
   negative origin. Strip improved, but **mouse died** (only controller) and
   exiting fullscreen left the **menu bar overlapping** the game — Wine coords
   no longer matched the real NSScreen / mouse path.

3. **Make the leftmost NSScreen the Windows primary at `(0,0)`**, shifting
   monitor enum, `flipRect`, and mouse together. Game **audible but invisible**
   (window effectively off-screen / unusable). Fully reverted.

### Likely direction for a real fix

Negative Windows monitor origins (secondary left of macOS main) + D3DMetal /
Minecraft native fullscreen. Any fix must keep **mouse, window, and monitor
rectangles in one consistent space**. Do not zero only the fullscreen frame.
Investigate D3DMetal’s use of monitor/output vs the Cocoa view; note
`macdrv_init_display_devices` in patch `0005` is still a **no-op** stub.

Always **Cmd+Q** Blockintosh after replacing `winemac.so` so the new dylib
loads. Codesign changes the file hash; compare unsigned build vs installed.

---

## Repo state snapshot

### Bedrockonmacos

- Engine pin: `mcsoda-v0.1.2-blockintosh`, build 41 in `release.json`.
- Branch work from earlier (`launcher-reset`, etc.) may still be local — check
  `git status` / branch; not all of that was part of the v0.1.2 wire-up.
- Running app under test was often `/Applications/Blockintosh-Beta.app` (not
  only `artifacts/`).

### mcsoda (`~/Developer/mcsoda`)

- Local `main` ahead of origin with deployment-target commits through
  `c8cc258` (exact ahead-count: check `git status`).
- Dist/runtime rebuilt with deps at `minos 15.4`.
- Do **not** leave experimental `winemac` coordinate patches in the tree
  without a verified dual-display + mouse test.

---

## Still to ship (pipe2 / v0.1.2)

1. Push mcsoda commits; tag/publish `v0.1.2-blockintosh` with the current
   tarball (or rebuild and refresh lock hashes).
2. Confirm GitHub release URL matches `sources.lock.json`.
3. Optional: new zip after any further engine change.

## For testers

```sh
xattr -dr com.apple.quarantine "/Applications/Blockintosh-Beta.app"
```

One install only — two copies share Application Support and confuse logs.

External fullscreen: until fixed, set that monitor as **main** or put it on
the **right** of the MacBook.

Live diagnostic follow-up: using the final patched Wine driver and an isolated
prefix, the native host now exposes the Window menu. Native fullscreen entry,
the enabled Exit Full Screen action returning to a standard window, and a
simulated in-game borderless fullscreen on/off cycle with restored controls and
menu were exercised through macOS accessibility. The test window was closed.
The final patch also initializes Wine menus when the native app host is already
Regular; the former activation-policy guard skipped them. No Minecraft/account
or player-save data was used. Actual game/titlebar positioning on the owner's
monitor layout remains to be confirmed.
