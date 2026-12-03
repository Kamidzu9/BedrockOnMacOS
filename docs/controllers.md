# Controllers

Blockintosh maps controllers through WineBus's SDL backend. This page covers
the Sony mapping, the WineBus/SDL setup, and the generic-HID workaround.

The launcher configures the runtime's bundled SDL2 controller backend for DualShock 4
(both revisions and Sony's wireless adapter), DualSense and DualSense Edge.
SDL handles USB/Bluetooth input reports and maps the standard buttons, sticks,
D-pad and analog triggers to Wine's Xbox-compatible gamepad interface. Minecraft
may display Xbox button labels: Cross → A, Circle → B, Square → X, Triangle → Y,
L1/R1 → LB/RB, L2/R2 → LT/RT, Share/Create → Back, Options → Start.

For DualShock 4 Bluetooth, hold **Share + PS** until the light flashes, then
connect **Wireless Controller** in macOS Bluetooth settings. For DualSense, hold
**Create + PS**. A USB data cable is also usable through SDL. Pair/connect before
pressing Play. Existing profiles receive the controller setup automatically on
their next launch; no runtime rebuild or separate mapper is needed.

The launcher enables SDL controller mapping and disables raw HID preference only
for the known Sony product IDs. This avoids Wine exposing the raw Sony device in
place of the mapped gamepad. If the engine's SDL library is missing, the raw-HID
policy is left usable instead of being disabled without a replacement. Setup
restarts only the selected profile's Wine session when these settings change.
Other devices keep their WineBus HID policy. Custom `SDL_GAMECONTROLLERCONFIG`
mappings are preserved.

Touchpad gestures, gyro, adaptive triggers, controller audio and PlayStation
button artwork are outside this change. Rumble is provided by the existing
Wine/SDL implementation and has not been hardware-tested here.

## Generic HID gamepads

The bundled SDL 2.32 build enables its MFi backend on macOS. Its IOKit driver calls `IOS_SupportedHIDDevice()`, an iOS
check: when GameController reports a generic HID gamepad as supported (`+[GCController supportsHIDDevice:]` returns
true), the driver returns before adding it. GameController can report support without exposing a usable `GCController`,
and the MFi driver has nothing to add, so SDL reports no joystick and WineBus reports no controller. The report is not
limited to macOS 27; it has also been reported on macOS 15, and the fault is in the SDL 2.32 build rather than one macOS
release.

Blockintosh sets `SDL_JOYSTICK_MFI=0` for the Wine session by default: WineBus enumerates generic HID pads through
IOKit, while DualShock 4 and DualSense remain on the HIDAPI drivers above. The setting is applied on all four launch
paths: Bedrock, Dungeons, Dungeons II and Legends. The experimental Windows 10 Edition (UWP) path is unchanged. The
setting covers every pad in the session, so an MFi-native controller that only works through GameController may not be
detected; start Blockintosh with `SDL_JOYSTICK_MFI=1` in its environment to keep the GameController path. This is a
workaround for [libsdl-org/SDL#16473](https://github.com/libsdl-org/SDL/issues/16473); the SDL2 fix is
[libsdl-org/SDL#16648](https://github.com/libsdl-org/SDL/pull/16648). Remove this default when the bundled SDL includes
the upstream fix.

Verified on macOS 27.0.1 with a Bluetooth 8BitDo Ultimate 2C Wireless (2dc8:301b): SDL reports zero joysticks by
default and one with `SDL_JOYSTICK_MFI=0`, on both the x86_64 and arm64 SDL builds. That was a raw SDL probe; live game
input was checked on the x86_64 build under Rosetta.

## Blockintosh Wine 6.0

Wine's controller service (WineBus) loads SDL by its bare name, `libSDL2-2.0.0.dylib`. Blockintosh Wine 6.0's
x86_64 `winebus.so` looks only in its own folder, not in `lib/` where the engine keeps SDL, so on Rosetta the SDL bus
never started and, with raw Sony HID turned off, no controller reached the game. The arm64 (FEX) engine finds SDL
through its rpath.

`launcher_controllers.sdl_search_path` puts a launcher-owned folder holding only a link to the engine's SDL
(`controller-sdl/` in the data folder) first on `DYLD_FALLBACK_LIBRARY_PATH`, so no other library the engine loads
by bare name is found anywhere new. macOS strips `DYLD_*` variables on the way through system binaries, so
`wine-handoff.py` sets it again before anything there runs Wine: the first Wine process of the hosted session
(LeviLamina's PeEditor when it is installed, otherwise the game host) starts WineBus, and the game inherits that
service. Verified on November 10, 2026 with a Bluetooth DualSense in Minecraft on Rosetta and FEX.

## Source-tree input check

With the pinned mcSoda runtime installed and MinGW available, run:

```sh
python3 scripts/probe-controllers.py --seconds 30
```

This creates a disposable Wine prefix without game/account data, verifies that
the controller settings persist across restart, and polls the Xbox-compatible
interface. Move both sticks, use the D-pad, press the face/shoulder buttons, and
squeeze L2/R2. The output should show changing axes, button bits and independent
trigger values. Disconnect/reconnect within the test interval to check hotplug.
Exit 0 means a controller was detected; exit 2 means none was detected. An Xbox
pad also passes this probe, so disconnect other pads when checking Sony support.
The probe does not establish in-game GameInput behavior by itself.

On October 22, 2026, the controller setup tests passed and the mcSoda probe
verified persisted settings across restart. A Bluetooth DualShock 4 v2
(054c:09cc) was detected as an Xbox-compatible controller in slot 0, with its
initial neutral state readable. Button/axis changes, DualSense, USB, reconnect
and Minecraft gameplay still require validation. The full regression suite
passed 428 of 429 tests; the remaining existing failure is the release-news
heading expectation in `test_launcher_news.py`.

SDL documents its [PS4 HIDAPI driver](https://wiki.libsdl.org/SDL2/SDL_HINT_JOYSTICK_HIDAPI_PS4)
and [PS5 HIDAPI driver](https://wiki.libsdl.org/SDL2/SDL_HINT_JOYSTICK_HIDAPI_PS5).
