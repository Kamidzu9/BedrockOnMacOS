# Blockintosh Debug — Freeze3 (0.6.5 beta, build 49.3)

Build 49.3 also includes Settings → Minecraft startup → Treatment cache
workaround. This opt-in profile/edition setting backs up and clears Flighting
and treatments before each launch, following Luki's successful repeat-launch
workaround. A one-time clear is available beside it. It does not sign out or
reset the launcher. See `treatment-cache-workaround.md`.

This is an evidence-gathering beta for Luki's world-loading stall, not a freeze
fix. GPU allocation growth does not establish exhaustion, and repeated
`__wine_syscall_dispatcher` sample frames do not establish recursion.

The separate app is `artifacts/Blockintosh Debug.app`, bundle identifier
`dev.bedrockonmacos.launcher.debug`. Production app identity, release metadata,
runtime pin and installed application are retained. Diagnostic settings are
off initially and use the Debug app's separate preferences. Missing selected-profile,
setup-completion and launcher choices are imported once from the normal app;
explicit Debug choices are preserved. Existing profiles and sign-in storage are
shared. Build 48.3 loads the profile chooser even when a saved selection is
unavailable; discovery reports metadata problems without migrating or hiding
valid identities. Creation, restore and recovery remain available. No different
profile or account is selected automatically.

## Focused event-wait follow-up

Freeze3 adds a dedicated history for up to eight Minecraft main-thread wait
objects. It snapshots creation/open and latest reset/signal/I/O anchors plus
eight recent pre-wait operations, then retains the first 64 and latest 64
operations while a wait is pinned. Active histories are independent of global
ring eviction; completed long waits are retained for up to 90 seconds, subject
to the eight-slot bound. Pre-wait/middle overwrites and contention/capacity loss
are explicit. This is bounded evidence, not a complete lifetime audit.

`event-lifecycle.json` contains handle generations, observed same-process
alias identity, cross-thread signalers, wait begin/end, close and event-associated
`NtDeviceIoControlFile` results. Live pending I/O records can include a best-effort
IOSB status read, qualified by pointer-lifetime limits. No payload, network
endpoint, or keyboard event contents are captured. Server-internal reset/signal
operations and foreign-process aliases remain unobserved; a source-derived AFD
completion expectation is not a recorded signal.

Safe eight-word stack copies occur only for pinned-object operations. Exported
words must map to known PE modules and remain caller candidates, not unwound
frames. Matching Wine function ranges resolve names only after bundled binary
SHA-256 and captured PE identity checks. Module snapshots now carry PE timestamp,
checksum and CodeView GUID/age; private V8 function names remain unavailable
without matching symbols. Existing GameInput, GDK and input-layout collection
is unchanged. No callback, keyboard, graphics or event-signaling behavior is
modified. The 8192-event native and 32768-event launcher global bounds remain.

## Luki's test sequence

1. Open **Blockintosh Debug → Settings → Runtime → Advanced compatibility**.
   Enable **Advanced Freeze Diagnostics**, then launch the same existing world
   through the normal Play flow. Keep the same GPTK backend and Metal 3 compatibility setting;
   this option does not change the backend, locale, synchronization or video
   preferences. In Minecraft, stop at the world selection screen first.
2. Open **Launcher activity**. Enter a nonpersonal test ID such as `Luki-A-01`
   and the actual current render distance. Click **Begin world-loading test**,
   switch back to Minecraft and load the existing world. The observation window
   lasts five minutes. It records the distance; it does not apply it.
3. If the game freezes, leave it running. Eligible stall candidates trigger an
   automatic five-second sample and a snapshot. **Confirm game is frozen**
   records your observation; **Capture now (10 seconds)** requests an advanced
   manual capture, including when automatic detection cannot classify a stall.
   Click **World loaded / recovered** if loading succeeds or the game recovers.
4. Click **Export Diagnostics** and save the ZIP under a new filename. Review
   it before sharing it with the developer. Nothing is uploaded automatically.
5. Record a known successful world as a reference, then the failing existing
   world, keeping the backend, Metal 3, input and locale settings consistent.
   Use distinct IDs and actual distances; export both results. Eight chunks
   already failed in the previous capture, so it is not a known successful
   baseline. Change only one setting at a time for later comparisons.

Do not change compatibility options between A/B/C. This build does not edit
worlds, force successful callbacks, signal missing events or change GPU fences.
The normal game shutdown and Xodus RAM-disk cleanup remain in use.

## What is captured

Existing launch logs remain under
`~/Library/Application Support/BedrockOnMacOS/logs/launches/`. Additional evidence
uses `logs/diagnostics/<launch-id>/attempt-<attempt-id>/freeze-01/`, so a Gaming
Services retry cannot overwrite an earlier attempt's capture.

| File | Evidence |
| --- | --- |
| `session.json` | Build/runtime hash, macOS, chip, flags, threshold and limitations |
| `summary.json` | Exact native host PID, attempt, configuration, candidate classification and snapshot ages |
| `event-lifecycle.json` | Pinned wait-object anchors and lifecycle, generations/aliases, I/O association, bounded caller candidates and loss counts |
| `wine-sync.json` | Outstanding waits, raw RIP/RSP/RBP, mapped stack addresses, Windows DLL bases/RVAs, observed object type, generation, signaler and owner hints |
| `gpu-events.json` | Command create/submit/complete/status/error, CPU completion waits, observed event/fence operations, encoder relationships, presentation age, pending work, per-thread kernel states and CPU activity |
| `gdk-async.json` | Async blocks, completion announcements, actual callback entry/return, queue handles, and read-only keyboard/locale context |
| `sync-history.json`, `wait-relationships.json`, `observation-timeline.json` | Longer wait/signal history, native/Wine thread mapping, qualified handle/queue relationships, focus and control-run outcomes |
| `memory-timeline.json` | Up to 90 one-second samples, including footprint, resident/compressed bytes, Metal resource allocation/rate/peak, working-set recommendation, pressure events and system swap counters |
| `process-sample.txt` | Bounded macOS sample of the native process actually hosting Minecraft |
| `recent-runtime.log` | Bounded, sanitized tail of relevant runtime diagnostics/errors |
| `test-runs.json` | Test ID, manually recorded distance, actual backend/fallback, observed load/recovery interval, candidates and manual confirmation |

Exports also include current snapshots when no capture has fired. Account IDs,
credential-like fields, bearer tokens and home/app/RAM-disk paths are sanitized;
raw credential caches, full launch logs, world data and authentication buffers
are excluded. JSON is redacted structurally so numeric clock IDs remain valid.
Files and capture directories are local and private. Review exports before sharing.

Waits use a five-second threshold, configurable with
`BOM_SYNC_THRESHOLD_MS` (1000–60000). The mode enables `BOM_HANG_TRACE`,
`BOM_SYNC_TRACE`, `BOM_METAL_FENCE_TRACE` and `BOM_GDK_ASYNC_TRACE`, and preserves
the default `-all,err+all,warn+seh,+bomruntime` Wine selection. It adds neither
`+relay` nor full SEH tracing and does not force `en_US`.

## Interpreting the next freeze

- **Pending GPU commands without completion:** inspect submitted command IDs,
  completion ages, errors and recorded event/fence values.
- **GPU completions continue without frames:** inspect presentation/drawable
  ages and the main-thread wait graph; completion alone is not presentation.
- **No new GPU work:** inspect the captured main-thread syscall, mapped return
  addresses, object type, last observed signal and full sample.
- **CPU inside an observed `waitUntilCompleted`:** correlate its command ID
  with pending/completed command records.
- **Outstanding GDK operation:** compare its async block/provider/thread with
  wait records. A completion announcement does not prove callback delivery.
- **Memory pressure:** compare the timeline, kernel pressure notifications,
  process footprint and swap deltas. Metal resource allocation is not physical
  GPU residency and must not be added to footprint as independent consumption.

Automatic sampling requires an explicitly armed loading observation, a visible
foreground game, a recent AppKit heartbeat, a sustained presentation/drawable
gap and additional pending-GPU, main-thread-wait or kernel/CPU inactivity
evidence. Reactivation receives a full threshold grace period; key/main-window
state and focus transitions distinguish background throttling. An unchanged image alone never triggers it. These are **candidates**,
not automatic claims of a confirmed freeze. Legitimately quiet loading or a
pause during an armed observation can still produce a candidate; manual
confirmation distinguishes the tester's assessment. No automatic termination
or synthetic wakeup is performed.

## Bounds and known limits

- Wine reserves 512 live-thread slots, 4096 hashed object slots, 8192 recent operations
  and at most 256 safely read loader entries. Multi-object waits retain up to
  64 handles. Contention/capacity drops diagnostic records instead of waiting
  for locks, and reports separate capacity/contention counters. The launcher retains up to 32768 deduplicated events over 90 seconds.
- Symbol lookup, module-list reads and snapshot file I/O occur off the
  syscall hot path. Pinned lifecycle operations safely copy up to eight stack words;
  existing wait-stack snapshot reads remain on the worker. Saved syscall registers are kept; only mapped stack words
  are retained. Loader traversal is a best-effort safe memory read without
  acquiring Wine's loader lock, so concurrent unloads can leave gaps. DLL names
  and RVAs are available; private Windows PDB function names generally are not.
- Handle aliases, inherited handles, external processes, native Unix mutex
  ownership and unobserved operations remain unknown. Owner/signal hints are
  observations, not authoritative current object state. No server object or
  GPU association is invented. Reentrant waits can be dropped.
- Metal retains 1024 command records and 256 recent events. Public command,
  drawable and encoder methods are observed; opaque D3DMetal internals and
  concrete implementations not reached by these hooks can be absent. Event/
  fence identity is first observed at use, not a claim of observing every
  object's allocation or driver-internal fence. Associations can age out.
- The GDK wrapper preserves the pinned 31-slot delegate ABI and forwards all
  arguments/results. A bounded pool of 256 callback trampolines records entry/return, including
  private async-block aliases, while preserving the original callback and queue.
  Up to 2048 async records are retained; pool/capacity drops remain explicit. Generic async boundaries/provider
  addresses are retained instead of arbitrary operation-name strings or URLs.
  Separate WinRT async implementations are not comprehensively instrumented.
- GDK QPC durations are exact within that clock. Cross-clock placement is an
  explicitly marked estimate using publication QPC and file write time, sensitive to clock
  changes and serialization latency. Do not infer sub-millisecond causality.
- Wine's Darwin clock is mapped with paired local clock reads to Python/Metal
  uptime; native timestamps and the offset are retained. Historical placement
  is approximate if an outstanding wait spans system sleep.
- At most three captures per attempt; automatic captures are at least 60 seconds
  apart. Manual captures are at least ten seconds apart. Automatic sampling is
  five seconds with a 20-second timeout; manual sampling is ten seconds with a
  25-second timeout. Sampler failure preserves other evidence and game status.
- Snapshots/history are bounded; exports cap each generated evidence file at
  16 MiB. Ten completed diagnostic sessions are retained; active sessions are
  kept. Existing ordinary launch logging is retained separately. A launch that
  stalls before 30 seconds of observation cannot supply 30 seconds of prior
  memory history; `memory_history_seconds` reports the actual coverage.
- Kernel thread state is independent of Rosetta unwinding. A successful sample
  does not guarantee reliable translated stack unwinding. Stale/unsupported
  snapshots are reported as unavailable, and manual capture remains available.

## Source and build map

| Files | Relevant implementation |
| --- | --- |
| `native/diagnostics/bom_sync_trace.h`, `patches/mcsoda/0013-bounded-sync-diagnostics.patch` | `bom_begin`, `bom_end`, `bom_object`, `bom_read_modules`, `bom_dump`, background worker; `NtWaitForSingleObject`, `NtWaitForMultipleObjects`, signal-and-wait, keyed/address waits, create/set/reset/pulse/release/close observations and `server_wait` phase |
| `scripts/instrument-wine-sync.py` | Applies wrappers to the pinned prepared source and emits the diagnostic-only patch; saved context comes from `signal_x86_64.c` |
| `native/metal_hang_trace.m`, `native/metal_frame_pacing.m` | Concrete Metal hooks, `bom_hang_device`, `bom_hang_drawable`, `bom_hang_window`, `bom_hang_tick`; extends the existing watchdog and reduces expensive per-frame baselining to one-second intervals |
| `native/diagnostics/bom_gdk_async.h`, `scripts/instrument-gdk-async.py`, `scripts/build-gdk.py` | ABI-generated forwarding proxy, bounded async records/worker, separate `gdk-diagnostic-build` output |
| `scripts/launcher_hang.py`, `scripts/launcher_wait_graph.py` | `prepare`, `attempt_environment`, `Monitor`, candidate policy, sampling, test metadata, retention, structural sanitization and export |
| `scripts/wine-handoff.py`, `native/MinecraftGameHost/main.c` | Actual child PID supervision, attempt environment, module-size context and native-host PID propagation; exit codes/Xodus supervision retained |
| `scripts/launcher_service.py`, `scripts/launch-experiment.py`, `scripts/launcher_diagnostics.py` | Opt-in CLI flag, controls/export endpoints and final child flag allowlist |
| `LauncherModel.swift`, `LauncherPages.swift`, `LauncherRelease.swift` (under `native/BedrockOnMacOS/Sources/BedrockOnMacOS/`) | Debug-only setting, independent controls during Play, nonpersonal test fields, manual confirmation, NSSavePanel export and visible diagnostic identity |
| `scripts/launcher_paths.py`, `scripts/build-native-app.py`, `scripts/package-native-backend.py`, `scripts/package-mcsoda.py`, `scripts/build-metal-frame-pacing.py`, `sources.lock.json` | Separate diagnostic engine/lock/identity, component hashes, source pin, helper packaging and signing; no production pin replacement |
| `tests/test_launcher_hang.py`, `tests/freeze_sync_probe.c`, `tests/metal_hang_probe.m`, `tests/gdk_threading_probe.c`, `scripts/check-freeze-diagnostics.py` | Candidate/privacy/lifecycle tests, real event and Metal probes, native/proxy GDK contracts and real host sampling/export integration |

The mcSoda recipe remains `2e65fdd4d801f6df18b96966db5cd93d4f6782b7` on Wine
`7fc704ef49c50e9702c9983a5250d5738697bb04`. The diagnostic engine is
`mcsoda-2e65fdd4d801-freeze3`; its archive/components/tree/local patch hashes are
under `runtime_downloads.mcsoda_diagnostic`. Normal builds use the independent
`mcsoda_community` pin. Both retain upstream patches 0001–0012.

Build with `python3 scripts/build-gdk.py --diagnostic`, then
`python3 scripts/build-native-app.py --diagnostic`, after installing the
diagnostic runtime with `BOM_BUILD_FLAVOR=diagnostic python3 scripts/setup-mcsoda.py`.
Recreating that runtime uses the existing prepared mcSoda recipe, the checked-in
0013 patch, `MACOSX_DEPLOYMENT_TARGET=15.4 make -j6`, the recipe's packaging
stage, and `scripts/package-mcsoda.py --diagnostic`. Review new component/tree
hashes when rebuilding; source paths/tools/timestamps can change binaries.

The app uses the existing ad-hoc signing workflow. Developer ID notarization
and another-machine installation are not established by local checks.
