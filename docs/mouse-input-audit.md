# Mouse jitter and cursor alignment — build 45 candidate

The tester reports camera/input jitter during movement and rapid clicking, in
both windowed and fullscreen modes. A second report confirms that the visible
pointer and the menu highlight/click location do not agree. The exact monitor
layout, HiDPI setting and transition that triggers the offset are unknown;
moving to an external monitor is a hypothesis, not a reproduced cause.

## Verified button/wheel defect

Patch 0008 separates cooked motion from NSEvent relative raw motion. It leaves
button and wheel events on the old combined path, however. That path sends an
absolute cursor position and permits Wine to generate raw input from its
difference to the server cursor. Patch 0007 reports this difference as relative
movement. After clipping/warping, a click or scroll can therefore generate raw
movement even when the device has not moved. Interleaving clicks with motion
can cancel or add to the legitimate raw displacement.

Patch `0012-winemac-separate-button-raw-input.patch` sends the original cooked
position with `SEND_HWMSG_NO_RAW`, then sends a raw-only button/wheel packet
with zero movement. Button identity, release state, X-button data, signed wheel
values and timestamps are preserved. Motion still uses NSEvent deltas. No
display origins, DPI conversions, cursor clipping rectangles, window frames,
or physical cursor locations are changed by this patch.

## Validation and limits

```sh
python3 scripts/probe-mouse-raw-input.py --wine-source ~/Developer/mcsoda/work/wine --arch arm64
python3 scripts/probe-mouse-raw-input.py --wine-source ~/Developer/mcsoda/work/wine --arch x86_64
```

The probe compiles the actual Wine button/move/scroll handlers against a small
hardware-input sink modeling the server's cursor delta and raw/cooked routing.
It covers five buttons and releases, stationary and displaced positions,
negative monitor coordinates, both wheel axes and directions, and 10,000
motion/click pairs with recentering. Each architecture passes 10,217 checks;
reversing patch 0012 produces 10,078 failures. The full x86_64 driver builds
with Mach-O `minos 15.4`.

These tests establish the input defect and its correction. They do not measure
Minecraft latency or prove the menu offset is fixed. Build 45 is a local test
candidate, not a public release. Its derived fs4 runtime retains patches
0009–0011. No installed app or player data is replaced.

## Cursor alignment diagnostic

`tests/cursor_alignment_probe.c` is a standalone Win32 window, compiled to
`artifacts/fullscreen-memory-audit/cursor-alignment-probe.exe`. It draws a
green cross at GetCursorPos converted to client coordinates and a red cross
at the latest WM_MOUSEMOVE/button coordinates, beside nine target circles.
Click logs include desktop/client/message coordinates, client size and DPI.
It opens no Minecraft, accounts or saves.

Run it through the same candidate Wine runtime in a disposable prefix. Move
the window between displays, resize it, and exercise both native fullscreen
and the diagnostic's G-key borderless fullscreen toggle. Test HiDPI on and off
in separate Wine sessions. Check left/right/above/below monitor arrangements
and mixed display scales where hardware permits. A stationary pointer and
both crosses should agree; a click should report matching client coordinates.
Motion messages may trail the live cursor while it is moving.

If this diagnostic agrees but Minecraft does not, collect the game's display
geometry and GameInput readings rather than shifting Wine's global origin or
applying the destination monitor's backing scale to global Wine coordinates.
The second report remains open until reproduced or confirmed fixed by testing.
