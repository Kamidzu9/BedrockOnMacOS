# Arke shutdown cleanup — build 79.4

This candidate restores the normal bundled blockintosh-wine GPTK renderer
and GPTK 4 DXR restriction. The abandoned DXR/reference-renderer experiments
are removed. FEX retains its working Arke import bridge and RTX controls.

## Shutdown handling

For a launch with Arke installed, the handoff observes the current game output
directly. After the main child exits, it stops only the selected Wine prefix
with that runner's adjacent wineserver, then waits for the server to exit.
Each command has a five-second timeout. This also stops leftover Wine clients
such as a crash reporter before Xodus disposes of the decrypted RAM stage.
The native file-picker helper is still closed by its existing context manager.

A known exit error is normalized only when all these conditions hold:

- Arke was enabled in this child, then LeviLamina announced disabling all mods
  and subsequently disabling Arke.
- The observed shutdown exception matches either the exact FEX
  `dxcompiler.dll+0x3ca320` flight-record pattern, or the Rosetta TaskQueue leak
  warnings followed by an access violation and fail-fast exception `c0000409`.
- No earlier access violation, unhandled exception, flight-record exception,
  or assertion was observed, and no unrelated fatal error follows shutdown.
- The main child returns 9 or -9 within fifteen seconds of the shutdown marker.
- The selected Wine server has been stopped and its exit successfully waited.

The raw return code, crash output, and a separate `arke-shutdown` event remain
in the diagnostics. The outer worker honors normalization only for the same
launch attempt and only if Xodus itself completes successfully. A gameplay
crash, startup failure, unrecognized exception, or failed cleanup stays visible.

This does not repair Arke's or GDK's destructors and does not disable a mod while
the game is running. The bridge's executable entries are process-local and
remain valid until process exit because existing COM objects can retain them.
Their memory, handles, and the game's address space do not survive process
termination. This is distinct from proving there are no leaks during gameplay;
the TaskQueue warnings alone do not establish cross-launch memory retention.

## Test

1. Quit earlier test apps and open build 79.4.
2. Launch the same Arke profile. FEX/Mullion is suitable for the working shaders.
3. Quit Minecraft normally after visiting a world.
4. For the known teardown failure, Activity should end with
   `Minecraft closed. Known Arke teardown error retained in the launch log; Wine session stopped.`
5. The launch events must retain the raw Wine code and record
   `cleanupComplete: true` and `suppressed: true` for that attempt. Launch again
   to check that the profile starts normally.

Regression checks cover both known teardown patterns, gameplay/startup failures,
missing/late shutdown markers, cleanup failure, stale launch events, and handoff
status propagation. Offline replay identified the known pattern in six retained
shutdown logs while preserving the genuine exit-1 failure.

Live Wine execution and the system process list are unavailable inside this
session's sandbox. Consequently neither a post-exit process inventory nor a
live memory profile has been measured here. The candidate records the actual
server-cleanup result on the user's next run instead of assuming success.
