# Luki freeze follow-up — October 21, 2026

The shipped diagnostics had a reproducible wait-tracking bug. This patch fixes
that bug and targets callback delivery and history coverage. It does **not**
establish the cause of Minecraft's freeze. The follow-up delivery is Freeze2,
0.6.5 beta build 46.2, with a separate rebuilt diagnostic runtime pin.
The old GameHub directory label is treated as stale metadata.

## Findings from the actual capture

Inputs: `launch-20261021T150207.552921Z-488d1061.zip` and its adjacent launch
log, provided locally. ZIP SHA-256:
`1cb161f786b0fb20c9ae4066aa192a4abf791020acc8fd546985548b0955ca47`.
Computed observations are in `artifacts/luki-freeze-followup-analysis.json`.

- Native thread **735392**, named `MINECRAFT MAIN THREAD`, appears in the
  kernel thread summary and process sample, but not among the **71** captured
  waits. Its Wine ID and exact wait cannot be recovered conclusively from this
  archive. Thread 36 is a candidate, not an established native-ID mapping.
- The old allocator considered inactive wait slots free even though their live
  threads retained the slot index in TLS. TIDs 36 and 548 both hash to slot 36.
  The capture contains a wait for Wine TID **548**, native TID **735910**. The
  same collision is reproducible locally: the shipped code drops thread 36's
  subsequent wait. This explains a concrete route to the missing wait; it does
  not prove every one of the capture's **748 drops** has that cause.
- The 256 retained synchronization events span just **0.583 seconds**. An
  overwritten transition is different from a reported contention/capacity
  drop; the old snapshot did not retain a longer history across these writes.
- Observed GPU submissions, completions and presentations had stopped for
  about **19.4 seconds**, with **0 pending observed command buffers** and
  **0 observed CPU `waitUntilCompleted` calls**. Footprint was 3,328,403,688
  bytes and Metal resource allocation 2,372,927,488 bytes; compressed memory,
  swap use, swap-in/out counters and pressure notification were zero in this
  snapshot. These observations do not establish exhaustion or rule out opaque
  driver paths.
- The GameInput-related event wait on **0x1f8** belongs to Wine TID **392**,
  native TID **735719**, not the captured main thread. Its caller addresses map
  to `GameInputRedist.dll` RVAs `0x4185a` and `0x40f61`. It had lasted 12.210
  seconds with a finite 284.92-second timeout, and began about **7.576 seconds
  after the last GPU completion**. That particular wait is weak evidence for
  the initial stall. A separate GameInput message wait predates the stall;
  neither has an established dependency on the missing main-thread wait.
- GDK contains 172 status-observed, 104 completion-announced and 4 begin/pending
  records. **All 280 lack direct callback-delivery evidence** in the old
  format. A callback is optional. The new native probe also demonstrates a
  private provider-block alias remaining at phase 2 while the caller's actual
  callback has returned. Phase-2 counts therefore cannot be treated as a count
  of undelivered callbacks.
- The capture was manual and includes the tester's freeze confirmation.
  `foreground=false, visible=true` can occur when the tester switches to the
  launcher to capture. The archive lacks the prior focus transitions needed
  to distinguish that from deliberate background throttling. Visibility alone
  is not evidence of foreground activity.
- There is **one test at 8 chunks**, with a reported freeze and no recorded
  recovery. There is no successful reference run or established render-distance
  threshold. Its duration is the user-armed observation interval, not an
  engine-measured world-load duration.
- The approximately 16 MiB process sample ends inside repeated dispatcher
  frames, without its Binary Images section. This is not proof of recursion.

## Changes and relevant functions

| Files | Change |
| --- | --- |
| `native/diagnostics/bom_sync_trace.h` | `bom_sync_thread_register/exit/name` reserve slots for live threads and retain native/Wine mappings even without an active wait. Zero-ID bootstrap threads cannot reserve a slot. `bom_begin/end` report distinct loss causes; `bom_dump` adds syscall IDs/names, raw start times, mapped stack addresses and handle generations. The event ring grows to 8192; high-volume non-owner acquisitions are omitted. Event snapshots release their locks before file I/O. |
| `scripts/instrument-wine-sync.py`, `patches/mcsoda/0013-bounded-sync-diagnostics.patch` | Hooks thread initialization, exit and renaming; captures the saved syscall ID; adds delay and I/O-completion waits. A diagnostic-only fallback observes server waits entered outside the wrapped APIs. Syscall names come from the pinned Wine table, not Rosetta unwinding. |
| `native/diagnostics/bom_gdk_async.h`, `native/diagnostics/bom_gdk_callbacks.h`, `scripts/instrument-gdk-async.py` | Distinguish callback requested, instrumented, entered and returned, with callback thread/timestamps and actual explicit queue. Use 256 fixed completion trampolines, no locks across user callbacks, and preserve the original context, block, queue, results and scheduling. Slots survive immediate callbacks until Begin/Run also returns. A 2048-record table probes at most 16 candidates and avoids replacing pending callbacks. Private operations and unsupported coverage stay unknown. |
| Same GDK files | Read-only Windows HKL, Y/Z scan mappings and locale metadata for the thread that first queried the interface. Its role is explicitly not assumed to be Minecraft main. No keystrokes, hardware identifiers, layout changes or GameInput replacement. Publication QPC accounts for slow first-time metadata collection when estimating cross-clock times. |
| `native/metal_hang_trace.m` | Records application activation age/transitions, key/main window and minimized state alongside independent visibility. |
| `scripts/launcher_hang.py`, `scripts/launcher_wait_graph.py` | Retain up to 32768 deduplicated events over 90 seconds; export history, explicit handle relationships and focus/activity history. Require a foreground grace interval before automatic sampling. Manual capture still works in the background. Preserve manual confirmation, successful user-reported loads and unfinished observations superseded by another test. |
| `scripts/build-gdk.py` | Resolve explicit output paths before invoking tools from the build directory. |
| `scripts/package-native-backend.py` | Reject packaging a diagnostic runtime whose recorded local patch differs from the source patch. This prevents accidentally shipping the new controller with the old Wine tracer. |
| `tests/freeze_sync_slots_probe.c`, `tests/freeze_sync_probe.c`, `scripts/check-sync-thread-churn.py` | Deterministic allocator regression and real 128-thread Wine comparison, including native/Wine registry, syscall, handle, registers and rename checks. |
| `tests/gdk_threading_probe.c`, `scripts/check-gdk-callbacks.py` | Hold a manual completion queue until the pending-delivery snapshot is observed; then verify delivery, original callback identity and immediate callback deletion. Also verify disabled mode. |
| `tests/test_launcher_hang.py`, `tests/test_launcher_wait_graph.py` | History rollover/deduplication, foreground reactivation, manual confirmation, publication delay, control-run persistence, callback categories and false relationship rejection. |

Wine remains based on recipe `2e65fdd4d801` / Wine
`7fc704ef49c50e9702c9983a5250d5738697bb04`, retaining upstream patches 0001–0012.
No waited-on object is signaled automatically, callback fabricated, graphics
setting changed, or GameInput DLL replaced.

## Validation and limits

- The deterministic x86-64 allocator test fails with the committed old header
  (`main_current=-1`, shared slot 36) and passes with this header (main slot 36,
  worker slot 37, zero drops), including zero-ID bootstrap and thread release.
- The real 128-thread comparison exits 0 in both runtimes. The shipped runtime
  omits the main wait (`artifacts/sync-churn-legacy-standard/verification.json`).
  The corrected component captures Wine TID 36, its native ID,
  `NtWaitForSingleObject` / syscall 4, Event 0x34, timeout, registers and name,
  with zero drops (`artifacts/sync-churn-followup-final/verification.json`). These
  local native IDs do not retrospectively identify Luki's thread 735392.
- Native GDK callback/status separation, queue identity, callback return and
  immediate deletion passed:
  `artifacts/gdk-callback-verification-held/verification.json`.
  Disabled mode preserved the native vtable and emitted no sidecar:
  `artifacts/gdk-callback-disabled-followup/verification.json`.
- The native Metal probe completed 21 command buffers with matching shared
  event signal/wait and no pending buffers: `artifacts/metal-followup-probe.log`.
- The rebuilt ntdll component and GDK DLL compiled; the diagnostic patch passes
  reverse-application checks against the prepared pinned source.
- **403 Python tests passed**, including 16 freeze-controller and 5
  relationship tests: `artifacts/freeze-followup-regression-final.log`.
  `git diff --check` also passed.

Freeze2 packages the modified components into `Blockintosh Debug.app` with
runtime `mcsoda-2e65fdd4d801-freeze2`. The full test suite and a new interactive
Minecraft run are skipped for this handoff at the user's request; package hashes
and signatures are verified. Luki's world remains untested locally. Existing
Freeze1 ZIP/runtime artifacts remain available as the previous build.

Coverage remains bounded and best effort: contention/capacity can drop records;
foreign signalers, aliases and private GDK/GameInput/driver paths can be absent.
Matching inactivity, an initiating thread ID, or a handle value alone does not
prove the component responsible for a wakeup. Focus policy has regression
coverage; no real-world background-throttling comparison was performed here.

## The keyboard hypothesis and next tester controls

Luki's log confirms Minecraft observed `de_LU`; it does not identify a physical
keyboard or establish a keyboard-dependent failure. The GameInput lead remains
open. Windows HKL and Y/Z mappings are useful separate measurements of layout,
but are not physical keyboard identification.

For the next targeted candidate, first record a known successful reference and
the failing existing world under the same build/backend/Metal 3/input/locale
configuration, with distinct test IDs and actual render distances. Record
**World loaded / recovered** for successful runs and confirm failures; export
both. Because 8 chunks already failed, do not call it a successful baseline or
infer a higher-distance threshold from it.

If testing input, change only the input layout for a matched pair while keeping
locale, world and graphics fixed; test locale separately. Verify the captured
Windows layout actually changed. Repeat intermittent cases before attributing
causation. No keyboard or region change is applied by this patch.

Reference: Microsoft documents optional callbacks, async-block lifetime and
completion queues in [XAsyncBlock](https://learn.microsoft.com/en-us/gaming/gdk/docs/reference/system/xasync/structs/xasyncblock?view=gdk-2604).
