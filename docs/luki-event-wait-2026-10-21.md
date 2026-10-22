# Luki event 0x47C — focused follow-up, October 21, 2026

The matching bundled Wine binary resolves the strongest caller candidate to a
pending synchronous Winsock send. This does not yet identify why its completion
is missing. No keyboard, GDK, callback or event-signaling behavior was changed.

## Evidence from the supplied capture

Input: `launch-20261021T191629.351029Z-231ed5e1.zip`, build 47.2 / Freeze2,
runtime archive SHA-256 `e32d2824a315164d6475e6e4bcb2d349629a002a345daf967bd2fe39dd5381f0`.
Computed details and hashes are in `artifacts/luki-event-47c-analysis.json`.

- Main native thread 896093 / Wine thread 36 waits indefinitely in
  `NtWaitForSingleObject` on event `0x47c`, generation 154431, wait ID 362336.
  The two snapshots show the same wait at 29.4 and 42.7 seconds. They are two
  captures of one launch/test, not independent reproduction runs.
- The launcher history has 32768 records; 106426 / 108824 older records were
  evicted. Its earliest retained event starts about 9.065 seconds after the
  wait began. It contains no retained operation for `0x47c`.
- The last client-observed signal on that handle predates wait entry by about
  four seconds. This is not the expected completion signal of the current send.
  Missing client signals cannot exclude server-internal signaling or aliases.

## Resolved callers and expected completion

DWARF in the matching bundled `ws2_32.dll` maps RVA `0x483e` to
`WS2_sendto`, `socket.c:1090`. Disassembly shows this is exactly the return
address of `WaitForSingleObject(event, INFINITE)`. The source reaches that call
when `NtDeviceIoControlFile(IOCTL_AFD_WINE_SENDMSG)` returns `STATUS_PENDING`
without an `OVERLAPPED`. The send IOCTL is `0x120338`, also present among the
captured stack words. `get_sync_event()` supplies a per-thread manual-reset
synchronization event. The source-derived completion dependency is Wine AFD
async I/O: `server/async.c:async_set_result` calls `set_event(async->event)` when
the pending operation completes. This is an expected path, not an observed
server signal or proof of a specific socket/server failure.

Other mapped words resolve to `sendto` (`0x13372`), `setsockopt` (`0x13900`)
and `inet_ntop` (`0x1237b`). These are bounded mapped stack words, not an unwound
call chain; they must not be promoted into a causal sequence.

Local `v8.dll` has the captured image size, but the original capture contains
no module timestamp, checksum, CodeView identity or file hash to establish an
exact binary match. Its RVA `0xa00c49` is at a small function's return site; its
private function name remains unresolved. The local CodeView identity is
`D20F68CD6C054DE8AEE5598A2FC1976D`, age 1, `v8.dll.pdb`. The checked Microsoft
public symbol-server path returned HTTP 404. No nearest-export guess is used.

## Focused change in Freeze3 (build 48.3)

The global bounds remain 8192 native / 32768 launcher events. Eight dedicated
main-thread wait-object histories are seeded at wait entry from stable creation/
open and latest signal/reset/I/O anchors plus eight recent per-object records.
Each pins its first 64 and latest 64 operations independently of global traffic.
Closed/reused handle generations are distinct; observed local duplicates share
an object identity while retaining separate handle generations. Capacity,
contention and pre-wait/middle overwrites remain explicit. Completed long waits
are retained for up to 90 seconds within the eight-slot limit.

`event-lifecycle.json` records creation/open, reset/set, close, duplication,
wait entry/completion and event-associated device-I/O status/control code/socket
handle. Pending I/O records can include an off-path best-effort IOSB read while
the wait is active; pointer lifetime and event signaling remain qualified.
No network payloads/endpoints, authentication material or keystrokes are read.

Only pinned operations copy up to eight stack words safely. Exported words must
map to PE modules. A small map for the exact bundled ws2_32/kernelbase/ntdll
binaries resolves function names using PE function ranges and COFF symbols,
requiring binary hashes and captured module identities to match. New snapshots
include PE timestamp/checksum and CodeView GUID/age for future V8 matching.

Server-internal event resets/signals, aliases obtained outside the observed
interface, foreign processes and dropped records remain coverage limits.
Existing GameInput/thread/layout and GDK diagnostics are unchanged. QWERTZ
causation remains unproven; no input or GDK behavior was modified.

## Focused verification

- Deterministic native probe: create/reset/I/O ancestry and wait/duplicate/
  cross-thread signal/close/end survive 240000 unrelated operations. Initial and
  tail history survive target-ring overflow; numeric handle reuse is excluded.
- Real isolated Wine probe: a main-thread event wait completes through a worker's
  duplicate handle; 111959 global records are overwritten. Dedicated history
  preserves relevant transitions, reports zero history drops, and process exits
  normally. `artifacts/freeze3-event-lifecycle-native/verification.json`.
- Actual lifecycle caller names resolve against matching native PE identities;
  `artifacts/freeze3-symbol-native-verification.json`.
- Focused controller/clock mapping, generation/alias graph and symbol identity/
  range regressions pass. Full suite and a new Minecraft run were not repeated.

## Subsequent workaround report and build 49

Luki subsequently reports repeat-launch menu freezes that recover when both
Flighting and treatments are renamed before each launch. This narrows the
persistent-state trigger without identifying which cache/file is responsible
or proving a Winsock, V8, keyboard or regional cause. Build 49 / Debug 49.3 adds
a separate, opt-in profile/edition setting and one-time backed-up clear action.
See `treatment-cache-workaround.md`. The Freeze3 runtime above is unchanged.
Further diagnostics should compare controlled successful and failed runs with
and without those caches before changing input handling or async behavior.
