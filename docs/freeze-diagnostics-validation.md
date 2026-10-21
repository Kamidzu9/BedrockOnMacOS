# Freeze1 validation — 2026-10-21

Delivered identity: **Blockintosh Debug 0.6.5 beta, build 46.1**, diagnostic ID
`freeze1`, bundle ID `dev.bedrockonmacos.launcher.debug`. The app and ZIP are
under `artifacts/`. The installed production application was not overwritten.

Distributable: `artifacts/Blockintosh-Debug-0.6.5-build46.1.zip` (482,489,413
bytes), SHA-256
`afb0ff3427fb6f60f8846f6a53e27b1b5b52c0f469e0443614ad187d816b94c4`.
ZIP CRC, all packaged payload hashes and packaged/source controller equality
passed after the final build. The matching `.zip.sha256` file is adjacent.

The complete file/function map, build instructions, capture bounds, evidence
interpretation and tester instructions are in [freeze-diagnostics.md](freeze-diagnostics.md).
That map covers every diagnostic source, test, patch and packaging change.
`docs/mcsoda.md` and `docs/launch-recheck-2026-10-21.md`, and the normal runtime
pin changes in `sources.lock.json`, also contain the preceding upstream-launch
recheck work. No commits or remote publication were performed.

## Executed checks

| Check | Result / evidence |
| --- | --- |
| Python regression suite | 393 tests passed, including 11 freeze controller tests; `artifacts/freeze-regression-final.log`. Run with `TMPDIR=/private/tmp artifacts/launcher-python/bin/python3 -m unittest discover -s tests`. The system Python lacks the project's cryptography dependency; its failed run is not the validated environment. |
| Diagnostic mcSoda | Built from pinned recipe `2e65fdd4d801f6df18b96966db5cd93d4f6782b7`, Wine base `7fc704ef49c50e9702c9983a5250d5738697bb04`, upstream patches 0001–0012 plus local 0013. Archive SHA-256 `d90b7005ce798521e01cd4a0b71299fa3afb1c513ac8079973d6a5a903f7ab7c`. |
| Real Wine wait | A normally signaled event remained outstanding for about 6.5 seconds, exposing its handle, signaler, saved registers, DLL/RVA callers and successful completion. The actual packaged x86-64 native host was sampled for five seconds and exited 0. `artifacts/freeze-integration-final/verification.json`. |
| Clock regression | Live Minecraft exposed Darwin CLOCK_MONOTONIC versus mach-absolute uptime divergence after sleep. The controller now retains native timestamps and maps their epoch using paired clock reads. Both the dedicated regression and repeated real host integration passed, including clock alignment and five-second sampling: `artifacts/freeze-integration-clock-final/verification.json` (PID 17830, wait 6504.127 ms, signal thread 332). |
| Metal probe | 21 real command buffers completed; a CPU shared-event signal and GPU wait at value 21 used the same recorded event identity. Pending work and CPU waits returned to zero; no dropped records. `artifacts/freeze-metal-probe-final.log`, `artifacts/freeze-metal-probe-final-verification.json`. Review also fixed publication of each original forwarding IMP before exposing its hook to concurrent calls. |
| GDK proxy | Native threading delegate ABI, forwarding, callback/result 42, cleanup and COM identity checks passed. Diagnostic operation snapshots persisted. `artifacts/freeze-gdk-probe.log`. |
| Diagnostics off | GDK native vtable/behavior test passed with diagnostic flags absent and no sidecars emitted. Default Wine debug syntax emitted the expected runtime channel marker. `artifacts/freeze-gdk-disabled-probe.log`. |
| Final real-game diagnostics-off launch | The final app reached the rendered signed-in menu. All four flags were absent, no diagnostic session was created, GPTK 3 / Metal 3 settings were preserved, Wine/Xodus both exited 0, and the RAM disk was ejected. `artifacts/freeze-disabled-game-verification.json`. The local Debug preference was left off after testing. |
| Relocated application | Deep-path app copy, signatures, payload hashes, native dependency relocation, private Python/TLS, GDK ABI, D3D11/12 feature checks, profile initialization, real GameInput repair/backup/world preservation, registry views and HiDPI off/on/off passed. `artifacts/freeze-beta-verification-delivery.log`. |
| Final reviewed bundle | Relocated verification repeated after the final Metal hook changes: signature/payload/internal links, GDK, graphics, and native host/bootstrap checks passed. `artifacts/freeze-beta-verification-final-bundle.log`. |
| Real Minecraft | UI launch of licensed release 1.26.5203.0 reached a rendered, responsive main menu and Xbox sign-in succeeded (`hr=0`, user present). Saved GPTK 3 / Metal 3 fallback settings were preserved. All four flags and the exact default Wine channel string reached native host PID 12899. No world was loaded. |
| Live capture and UI export | Manual capture retained sync, GPU, GDK and over 53 seconds of memory history. NSSavePanel export produced a 13-file ZIP with valid JSON and passing CRC, copied to `artifacts/freeze-live-game-diagnostics.zip`. The live ten-second sample exceeded its 25-second timeout; the failure was recorded and other evidence survived. This is not a claim of successful real-game stack sampling. |
| Normal shutdown | Closing the Minecraft window returned Wine code 0 and Xodus code 0; the Xodus volume was unmounted and its disk ejected. No game termination was initiated by the diagnostic controller. |

Local testing used an **Apple M1 on macOS 27.0.1**. GPTK 4 graphics checks were
performed in the relocated verifier; the actual account/game smoke test used
the player's saved GPTK 3 configuration. Luki's M4, de_LU locale and developed
world freeze have not been reproduced on this machine.

## Remaining limits

This beta collects evidence; it does not establish which operation causes
Luki's stall. Wine handle aliases, foreign-process ownership and private
D3DMetal fences can remain unknown. Private GDK callbacks/WinRT operations can
bypass the observed interface. Raw registers and mapped stack addresses are
preserved because Rosetta samples may unwind incorrectly. A GPU allocation
spike is never classified as proof of exhaustion. Automatic stall candidates
require an explicitly armed observation and additional activity evidence;
tester confirmation is recorded separately.

The game is never automatically killed, resumed, or signaled. Sampling can fail
or time out under load; the UI's manual capture remains available, within the
three-capture limit. The app is ad-hoc signed using the existing workflow;
Developer ID notarization and installation on Luki's machine were not tested.

## Luki's next run

1. Open **Blockintosh Debug**, keep **GPTK 4 + Metal 3 fallback**, and enable
   **Advanced Freeze Diagnostics** in Settings → Advanced compatibility.
2. At the world-selection screen, enter test ID `Luki-A-01` and the actual
   render distance in Launcher activity. Click **Begin world-loading test**,
   return to Minecraft and load the existing world.
3. If frozen, click **Confirm game is frozen**; allow automatic capture or use
   **Capture now (10 seconds)**. Leave the game running to observe recovery.
   Click **World loaded / recovered** if it succeeds or recovers.
4. **Export Diagnostics** to a new ZIP; review it before explicitly sharing.
5. Repeat the same world at 8 chunks (`Luki-B-01`), then consistent increments
   to find the lowest failing distance. Keep all compatibility settings fixed.

The distance field records the setting; change render distance in Minecraft.
