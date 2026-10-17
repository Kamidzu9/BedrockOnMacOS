# McSoda raw mouse input

Build 22 replaces only `lib/wine/x86_64-unix/winemac.so` in the pinned
McSoda 11.0-4 runner. Its Wine core, loader, server and Windows DLLs remain the
upstream binaries. `sources.lock.json` records the original and patched driver
hashes, source inputs and local patch.

The original Mac driver sent screen pixels as absolute raw mouse coordinates.
Native Microsoft GameInput interpreted those coordinates as normalized values;
relative movement remained zero even while Win32 mouse messages and keyboard
input worked. The patch sends the normal cursor event without raw input, then
sends relative raw movement separately without a duplicate window message.
Fractional deltas survive integer conversion, coalesced events sum their raw
movement, and Retina cursor scaling does not scale raw deltas. Button and wheel
flags are delivered once to each event stream.

## Evidence

`tests/mouse_input_probe.c` is an interactive diagnostic using the native
GameInput DLL from a licensed game. Compile it with
`x86_64-w64-mingw32-gcc -Wall -Wextra tests/mouse_input_probe.c -o mouse_input_probe.exe -lole32 -luuid`.
Run in a disposable prepared prefix; arguments are log path, duration in seconds,
and optional window title. Move/click in the window and press Escape. Logs contain
counts, coordinates and button states, without key values or player data.

On October 16, 2026, the human-operated baseline recorded 238 window mouse moves,
five clicks and keyboard input, but GameInput v0/v1/v2 relative positions stayed
zero. The patched run recorded 303 moves, 12 clicks and keyboard input, with
relative positions changing in all three interfaces (X -704 through 174, Y -404
through 0). v1/v2 absolute coordinates then matched the window cursor instead of
being reduced to tiny values. D3DMetal D3D11 and D3D12 device creation passed with
the patched driver. These diagnostics establish live input delivery; actual
Minecraft menus and captured camera movement were subsequently confirmed working
by the user in build 22 on October 16, 2026. Sustained stability and repeated
relaunch testing remain pending.

## Source and rebuild

The beta source archive includes `mcsoda/prepared-mcsoda-source/`, the exact
prepared Wine source used for this Mac driver, including generated headers and
configure files. It also includes the pinned Valve Wine, Wine-TKG, Bottles build
tools and McSoda recipe archives. The base and CrossOver FOSS layer revisions
are recorded in `sources.lock.json`.

Preparation applied the McSoda macOS patches to the pinned Valve tree and then
`patches/mcsoda/0001-separate-relative-raw-mouse-motion.patch`. Unrelated upstream
patch hunks in ntdll, Android configuration and win32u display configuration
did not apply to this tree. Those modules were **not rebuilt**: the driver was
linked against the original pinned McSoda ntdll/win32u binaries. The prepared
source archive is authoritative for this component; this is not a full McSoda
runtime rebuild. Original Wine copyright and LGPL notices are retained.

Use Xcode command-line tools, an x86_64 MinGW compiler, flex and GNU Bison 3.x
(Apple's Bison 2.3 is too old). Put source/build paths outside folders with spaces:

```sh
python3 scripts/build-mcsoda-mouse.py \
  --source /private/tmp/prepared-mcsoda-source \
  --build /private/tmp/mcsoda-driver-build \
  --runtime artifacts/runtime/engines/mcsoda-11.0-4 \
  --bison /path/to/bison
```

The helper verifies the pinned driver source files and unchanged core binaries,
then builds only the Mac driver. It leaves the runtime untouched. Copy the
result into an isolated runner, ad-hoc sign it and run input/graphics probes
before promotion. Signing changes the file hash; update the pinned input hash
only for the reviewed component. Packaging verifies it before relocation and
signing the final app. Source records accompany the beta; public redistribution
review remains a separate release requirement.

## Build 23: resizing the D3DMetal render view

The human-operated Win32 diagnostic received 99 resize messages and reported
1440×900 on entering macOS fullscreen. A D3DMetal probe then successfully resized
its backbuffers while the Mac client surface received only its initial geometry
update. The bridge creates surfaces outside win32u's OpenGL/Vulkan attachment
path, so the core's resize-update list does not include them.

`patches/mcsoda/0002-update-d3dmetal-surfaces-on-resize.patch` refreshes the
bridge-owned client surfaces after window geometry changes. It snapshots and
retains the surfaces under the driver window lock, then updates/releases them
after unlocking to preserve the core's surface/window lock order. Updates are
event-driven; rendering does not poll geometry every frame. This also covers
child views whose position depends on another window's geometry.

The D3DMetal probe now updates its native render view through successive
712×386, 1092×666, 532×316 and 892×566 client sizes, with successful backbuffer
resizing and presentation. HiDPI on/off runs use the same test. The diagnostic
is `tests/window_resize_probe.c`; build with MinGW and `-ld3d11 -ldxgi -luuid`.
Arguments are a log path, duration, optional `metal` for real rendering, and
optional `auto` for three timed resizes. A Metal window should be entirely blue.
On October 16, 2026, the user confirmed that Minecraft edge resizing, macOS
title-bar fullscreen and returning to windowed mode all work correctly in
build 23. The mouse fix from build 22 remains included. Sustained stability
and repeated relaunch testing remain pending.
