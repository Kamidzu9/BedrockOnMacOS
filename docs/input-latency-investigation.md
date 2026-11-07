# Keyboard and mouse latency investigation

The latest-build report describes heavy keyboard and mouse delay with VSync
enabled. Disabling VSync reduces the delay but leaves residual lag and stutter.
Subsequent local testing covered FEX and Rosetta; the user reported Rosetta felt
worst. This is not established as a mouse-only defect.

## Diagnostic candidate

Build the native helper through `scripts/build-metal-frame-pacing.py` and package
it with the normal launcher build. Set `BOM_INPUT_LATENCY_TRACE=1` in the game
launch environment. The trace is disabled by default and does not change input
routing, VSync, frame limits or drawable counts. The separate locally built helper
under `artifacts/input-latency-diagnostic/` has not replaced the installed app.

Capture the same stationary scene with continuous mouse movement and repeated
keyboard presses for at least ten seconds per condition:

| Run | VSync | Launcher FPS cap |
| --- | --- | --- |
| A | on | Unlimited |
| B | off | Unlimited |
| C | off | Display refresh rate |

Keep runtime, renderer, resolution, scene, fullscreen mode and display unchanged.
Record those settings and actual FPS with each log. Repeat in a menu to check
whether world rendering load is necessary to trigger the delay.

`BOM_INPUT_DELIVERY` reports keyboard/mouse event counts and mean/max event age
at Wine's AppKit `sendEvent:` boundary. Event age uses NSEvent's boot-relative
timestamp and system uptime. No key identities, text, button identities or mouse
coordinates are logged. Only events targeting Wine windows are counted.
Reports are event-driven; idle windows do not emit periodic input lines.

`BOM_INPUT_FRAMES` reports each Wine Metal layer separately: drawable acquisition
interval mean/max, mean helper time before acquisition (including FPS limiter
sleep), mean/max underlying `nextDrawable` time, current VSync state and drawable
count. Reports are emitted after acquisition returns, approximately once per
second while rendering. A stalled acquisition delays its report.

Large input event ages locate a delay before Wine's AppKit dispatch. Small event
ages do not rule out Wine server or GameInput delays after that boundary. Large
drawable waits or uneven acquisition intervals identify a presentation/pacing
lead, but do not measure GPU completion, displayed frame age or input-to-photon
latency. These traces cannot by themselves establish a fix.

## Local validation

- Universal arm64/x86_64 helper compiled with warnings treated as errors and
  ad-hoc signed.
- Existing shortcut probe: 136 checks passed; event routing remains unchanged.
- Synthetic 600 ms drawable stalls reported approximately 600 ms in drawable
  wait and acquisition interval, with negligible helper time. The probe retained
  zero temporary objects after completion.

The following sections record subsequent candidate measurements and their limits.

## November 7 local comparison and candidate

Eight game launches from the 0.6.6 build 72 input test app captured input data.
FEX/VKD3D mouse event age averaged 0.19–0.20 ms, while the six Rosetta runs
(GPTK 4, GPTK 3 and DXMT) averaged 5.89–6.62 ms. These are event-count-weighted
means at AppKit delivery, not total response latency. The FEX VSync-on run used
a 120 FPS cap, and its VSync-off run recorded no keyboard presses; these were
not fully controlled comparisons. FEX produced no frame timing lines at the time.

Cause, found later: on FEX the layer and view are KVO-subclassed after the first
frames (`NSKVONotifying_WineMetalLayer` / `NSKVONotifying_WineMetalView`), and
`is_wine_layer` compared `object_getClass` names exactly. From then on the helper
stopped applying VSync, the FPS cap, opacity and the two-drawable bound on FEX,
not only tracing. It now compares `-class`, which KVO keeps as the original
class; `tests/metal_pacing_pool_probe.m` covers the KVO case. After the fix, a
FEX/VKD3D-Proton menu session logged `BOM_INPUT_FRAMES` at ~120 FPS with
`drawableCount=2` and aggregated `BOM_INPUT_PRESENT` around 24 ms (VSync on).

Rosetta used three drawables. Its average drawable waits were 0.86–1.15 ms with
VSync off and 5.52–7.42 ms with VSync on. The helper itself averaged under
0.01 ms per acquisition with Unlimited selected. Thus removing limiter sleeps
would not explain or address these particular runs.

The separate latency candidate bounds recognized Wine Metal layer pools to two
drawables before acquisition, in both VSync modes. It reapplies that bound if
the renderer resets it. This removes one available native drawable; it does
not prove a reduction in actual displayed frame age or bound upstream DXGI/GPU
queues. It does not change keyboard delivery or mouse coalescing. A high-Hz
mouse can increase event queue pressure when coalescing is disabled, so that
setting is not changed without measurements supporting it.

`BOM_METAL_DRAWABLE_COUNT=3` restores the previous pool size for comparison.
`BOM_METAL_BUFFERING drawableCount=2` confirms the candidate setting was applied.
The installed application and the original input-test app retain their baseline
helper. The candidate needs affected-game confirmation for responsiveness,
stutter and throughput before release; two drawables may expose more stalls
under GPU load.

Candidate checks passed on ARM64 and Rosetta for the two-drawable default,
renderer-reset handling and unrelated-layer isolation; ARM64 also checked the
three-drawable rollback. Fourteen launcher video tests passed. A disposable
GPTK 4/Metal 3 D3D12 swapchain measured 59.991 FPS at a 60 FPS cap, 660.586 FPS
uncapped with VSync off and 119.286 FPS with VSync on on this 120 Hz display.
Logs confirmed `drawableCount=2`. This verifies basic presentation and pacing,
not gameplay latency, GPU-heavy throughput or the Metal 4 path. Reports are in
`artifacts/input-latency-diagnostic/double-buffer-{off,on}/summary.json`.

## Automated baseline/candidate matrix

```sh
python3 scripts/build-metal-frame-pacing.py
python3 scripts/probe-input-latency.py --runtime-root /Applications/Blockintosh.app/Contents/Resources/backend/runtime
python3 scripts/analyze-input-latency.py artifacts/input-latency-automated
```

The runner creates disposable prefixes and never opens Minecraft, player worlds
or account data. It runs three counterbalanced repetitions for each Rosetta
renderer (GPTK 4/Metal 4, GPTK 3, DXMT), VSync mode and drawable count: 36 trials.
It verifies the effective VSync and drawable count from the helper's runtime
trace. Compilation, setup, subprocess failures and mismatched settings abort
the run, retaining completed results and raw logs.

The D3D11 workload clears a small swapchain. A sender thread posts a timestamped
message directly to that diagnostic window every 37 ms; the render loop changes
color after receiving it. This measures queue-to-Present-return and bypasses
physical input, AppKit, Wine raw-input dispatch and GameInput. It does not
validate the 6 ms AppKit event-age difference observed in manual gameplay.

`BOM_INPUT_LATENCY_TRACE=1 BOM_METAL_PRESENT_TRACE=1` additionally records
drawable acquisition to the drawable's `presentedTime`, using the system's
presentation timestamp rather than callback arrival time. Invalid/zero
timestamps are excluded, so the sample count can be below submitted frames.
These timestamps establish native presentation age, not physical input-to-photon.
`BOM_METAL_PRESENT_TRACE=1` writes one summary line per second (frames, mean,
maximum); this is what the launcher's **Input latency tracing** toggle uses.
`BOM_METAL_PRESENT_TRACE=2` writes one line per presented frame and is what
`scripts/probe-input-latency.py` uses for percentiles, equally in both arms.

The raw JSON retains individual frame intervals and synthetic response samples.
The report summarizes mean, p50, p95, p99 and maximum values per trial, then
compares paired trial means. Repeated-run summaries use medians, rather than
treating thousands of correlated frames as thousands of independent trials.
An initial sample-count trim reduces startup contamination of presentation
samples but is not a precise time-based warmup. Background desktop load and
thermal state remain uncontrolled. Reusing a prefix within a renderer and
alternating trial order reduces setup/order bias; it does not eliminate it.

### Completed 36-trial local run

On this 120 Hz desktop, the median paired reduction in mean drawable-acquisition
to reported presentation age was:

| Rosetta renderer | VSync on | VSync off |
| --- | ---: | ---: |
| GPTK 4 / Metal 4 | 8.37 ms | 1.80 ms |
| GPTK 3 | 8.47 ms | 2.34 ms |
| DXMT | 8.36 ms | 0.99 ms |

All 18 matched pairs favored two drawables for that presentation-age metric.
VSync-on throughput remained approximately 120 FPS. Uncapped throughput was
lower with two drawables, most noticeably in GPTK 4 and DXMT; this is a real
tradeoff even though these low-load rates remain well above display refresh.
Synthetic queue-to-Present-return percentiles were mixed, and frame interval
percentiles did not improve uniformly. Thus these results support the native
queue reduction, not a blanket responsiveness or stutter fix. They do not prove
that physical input delivery or Minecraft's internal queues have improved.

The complete report is `artifacts/input-latency-automated/report.md`; raw logs,
per-trial JSON samples and metadata are retained beside it. No installed app
was modified and no player world was opened by the automation.

### OS-delivered keyboard and mouse smoke test

`BOM_INPUT_PROBE_REAL_INPUT=1` disables the probe's synthetic message sender.
The same rendering window then counts WM_KEYDOWN/UP, WM_MOUSEMOVE and left
button down/up, with live counts in its title. Escape completes the report;
otherwise it times out after 180 seconds.

A computer-use run through the isolated Rosetta host verified 45 key presses
and matching releases (including Escape), 18 mouse moves and 13 matching mouse
button press/release pairs. These were macOS-level automated actions, not
PostMessage calls. The AppKit trace captured mean event ages of 4.14 ms for
keyboard and 2.55 ms for mouse during this short test; the last partial reporting
interval is not flushed on exit. These ages describe automation-generated input,
not a physical device or a controlled baseline/candidate latency comparison.
The diagnostic consumes Win32 input rather than Minecraft's GameInput API.

Raw output is under `artifacts/input-latency-real-events/`. Its temporary prefix
was removed after completion. No events were sent to the game or other apps.

## Actual Minecraft automated keyboard checks

The 0.6.6 build 72 latency candidate ran Minecraft 1.26.6005.0 with Rosetta,
GPTK 4 / Metal 4, Unlimited, HiDPI off, and two drawables. Computer-use actions
operated the new local Creative/Peaceful world `Blockintosh Input Test`, with
multiplayer disabled. W/S/A/D, jump, and inventory open/close visibly responded
with VSync off and on. Each condition recorded 43 keyboard events: mean/max
AppKit ages were 4.809/13.904 ms off and 4.273/11.103 ms on.

Mouse events reached AppKit (16 off, 15 on), but raw mouse-look and inventory
item activation were not reliably verified by this automation interface.
These short runs have no matching three-drawable Minecraft baseline and cannot
establish a latency improvement or rank VSync modes. Input-to-screen delay was
not measured. Raw ranges, offsets, counts and the report are retained locally
in `artifacts/minecraft-input-tests/`. The world was saved normally and original
Rosetta/DXMT/VSync off/Unlimited settings were restored.
