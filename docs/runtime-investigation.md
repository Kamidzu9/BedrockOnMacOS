# Runtime investigation — 2026-10-05

## Native macOS route

GameHub FEX is a Wine CPU backend using Mach-O ARM64 Unix libraries, not a
Linux VM. Installed Wine 11 x64 (10000073), ARM64EC/FEX (10000074), and Wine
10 x64 (10000033) are separate experimental targets. D3DMetal's installed
Unix library is x64, so it cannot serve the native ARM64 FEX process.

Native Xodus authentication, licensed extraction of Minecraft 1.26.5203.0,
and the patched macOS RAM-disk handoff work. The main executable remains
encrypted on disk. The handoff verifies the hdiutil RAM device before copying
the licensed decrypted executable and fixes its stack reserve there. Xodus
unmounts the disk after the child returns. Normal exits, diagnosed crashes,
the FEX debugger timeout, and a terminated FEX fault loop all cleaned up.
A deliberately open game retains its RAM disk until it closes.

The engine lacks WineGDK's inherited-image-map loader. The RAM-disk bridge
supplies ordinary image paths instead. No Linux ELF Unix library was loaded
into a macOS engine. Installed GameHub engines and settings are external inputs;
new DLLs and registry changes are restricted to experimental Wine prefixes.
An early `winedbg --help` invocation accidentally initialized `~/.wine`; that
side effect was disclosed and the directory was left in place. Subsequent
runs explicitly select experimental prefixes.

## Traced startup blockers and fixes

1. `MddBootstrapInitialize2` returns `E_NOTIMPL` for Windows App Runtime 1.8.
   Main-image disassembly proves Minecraft ignores that HRESULT and continues.
   It was a visible warning, not the original decisive startup failure.
2. The first internal GDK initialization returned `0x89240101`,
   [E_GAMERUNTIME_DLL_NOT_FOUND](https://learn.microsoft.com/en-us/gaming/gdk/docs/reference/system/xgameruntimeinit/xgameruntimeinit_members).
   Minecraft then cleaned up and exited 0. Placing our GDK DLL beside the game
   was insufficient: its loader searches the prefix's system runtime location.
   Installing the DLL in system32 cleared this failure; real-game logs show
   xgameruntime loading and reading TitleId 0x35760c07.
3. Stock Wine could not activate DataTransferManager. Ported the pinned
   WineGDK twinapi.appcore module and registered its classes. The local patch
   adds a valid refcounted manager, handler retention/revocation, and
   `IsSupported=false`. The Windows sharing UI remains unsupported.
4. A standalone-build mismatch linked modern `swprintf(buffer, size, format, ...)`
   to ntdll's legacy two-argument export. It crashed AnalyticsInfo version
   formatting. Filtered ntdll import libraries now contain Wine/system APIs
   only; the compiler's UCRT libraries resolve C runtime calls. Both GDK and
   WinRT modules were rebuilt. Version-formatting probes pass.
5. Stock wintypes returned `E_NOTIMPL` for the game's DataTransferManager
   method-presence query. The port now accurately advertises the implemented
   zero-argument `IsSupported` method. Unknown metadata remains unsupported,
   with output initialized. The actual feature query returns false.
   [BedrockOnLinux issue 270](https://github.com/Wyze3306/BedrockOnLinux/issues/270)
   reports a related data-transfer startup path on recent Linux builds.
6. Stock CoreInputView's `TryHidePrimaryView` raised another unhandled
   `E_NOTIMPL` exception. The pinned text-input module is ported; its patched
   show/hide probes return success with false because no Windows touch
   keyboard is available. Lifecycle probes pass.
7. The game now renders its startup panorama and missing-component dialog,
   confirmed by the owner's screenshot (`artifacts/rendered-startup.png`).
   Logs identify the missing component as stock GameInputCreate, a stub.

## Input routes under investigation

The game installed its bundled Microsoft GameInput MSI into the experimental
prefix. The optional native input route uses that Microsoft implementation
under GameInput.dll's import name. Creation and IUnknown queries succeed, but
releasing the object triggers `c0000409` even with COM initialized. This is
not a passing input test. A real-game test is used to distinguish startup
behavior from the probe's shutdown failure. The account owner confirmed the
component dialog disappeared, a singleplayer world loaded, inputs worked,
and Vibrant Visuals rendered. That real-game trace ended with
`PROCESS_EXIT code=0x0`, and the launch log recorded the RAM volume unmounted
and ejected. The standalone probe failure remains unresolved; repeated
real-game shutdowns have not been checked.

The standalone pinned WineGDK GameInput implementation also builds. Its
creation, IUnknown query, release, and process-exit probe passed in a separate
prefix. That is API lifecycle evidence, not proof of keyboard, mouse,
controller, or in-world gameplay for this alternative implementation.
The working in-world test used Microsoft's native runtime.

## Runtime comparisons

See [runtime-candidates.md](runtime-candidates.md) for primary-source links
and exact tested/candidate distinctions. Independent Gcenx Wine 11.18's
built-in renderer reports unsupported feature levels and aborts. GameHub
FEX's new WinRT probes pass but its real-game run enters a native fault loop.
The complete FEX fault log is preserved as gzip with a compact text excerpt.
An instrumented FEX run timed out after a software breakpoint; it is
inconclusive and not evidence that ordinary execution stops there.

The x64/D3DMetal route first rendered the supplied startup screenshot and,
with native GameInput selected, then loaded a singleplayer world. Working
inputs and Vibrant Visuals are confirmed by the owner. No measured FPS or
Xbox online-play claim is made. One traced real-game shutdown passed. The
ordinary HUD relaunch reached an in-world scene and released its RAM disk
when the session ended. The --metal-hud launch flag uses Apple's process environment
control for the next performance check; it does not restart a running game.

## Build and diagnostic scope

WineGDK stays at the pinned pre-Xodus-service commit in sources.lock.json.
Newest main has a different architecture and is not mixed with older patches.
GDK uses BedrockOnLinux follow-up patches 0003, 0006 and 0009. Local WinRT
patches live in patches/winegdk and are applied only to copied build trees.
Standalone modules export implemented entry points; Wine-generated server
registration/stub exports are omitted. Registry setup is explicit in the
experimental launcher. These are not complete macOS Wine distributions.

`tests/startup_trace.c` is a diagnostic Windows debugger. One-shot breakpoints
trace selected AMD64 API calls; it does not plant Intel traps into ARM64EC
modules. Stack candidates are raw stack words, not an unwound call stack.
The probe has an inactivity timeout and should not be left unattended as a
long-running game launcher. New source changes require recompiling it.

## Relaunch registry-helper stall

The owner interrupted a HUD launch while the second Wine helper was importing
the WinRT registry file, before Xodus or Minecraft started. The prefix already
contained ConsoleMode=8 and all eight requested WinRT class registrations.
The precise reason that helper stalled is not established. The only leftover
Wine process found afterward was a winedevice helper older than this test; it
was left alone. The /etc/machine-id warning also occurred in successful runs.

The launcher now compares the required values against persisted system.reg
without modifying that file, and checks DLL content hashes before installing.
Identical setup starts no registry helpers and rewrites no DLLs. Missing or
changed registrations use one import with a 60-second timeout and a clear
error. Ctrl-C is reported without a launcher traceback. Five regression
checks pass, covering satisfied/changed registrations, timeout, changed DLLs,
and replacement of symlinks without editing their targets. The actual prefix
setup check passed in under one second. The corrected HUD launch then reached
the licensed RAM-disk handoff and started Wine. The owner supplied in-world
HUD screenshots measuring 60.00 FPS and 16.67 ms frame interval; the session
ended with the RAM disk unmounted and ejected.

## First measured performance evidence

Three owner-provided screenshots show Apple M1, Rosetta x86_64, D3D12, GPTK
4.0b2, a 1440×766 drawable, and Composited presentation. All read 60.00 FPS
and 16.67 ms frame interval. The first world scene reads 7.93 ms GPU time;
the settings screen (Fancy selected) reads 8.65 ms. The scene identified by
the owner as Vibrant Visuals reads 10.49 ms GPU time, 1.66 GB Metal memory,
and 4.72 GB app memory. The raw screenshots are retained in the ignored
artifacts/performance-evidence directory. These are snapshots, not a sustained
benchmark or a claim of peak/uncapped FPS.

The persisted options.txt has gfx_vsync=1 and both frame-limit values=0.
That supports testing the game VSync setting first; it does not establish
which layer ultimately enforces the presentation cap. The native launcher
now offers backed-up saved-option edits while the game is closed. Test a
30 FPS cap, then VSync off plus Unlimited, then higher caps on the same scene.
No actual game options were edited during the launcher implementation.

## VSync-off and launcher owner validation

The owner confirmed the native launcher starts the real game, reports all
launcher options seem to work, and supplied a VSync-off HUD screenshot:
124.62 FPS, 8.02 ms frame interval, 5.12 ms GPU time, 1440×767 drawable,
1.14 GB Metal memory and 3.84 GB app memory, still using Composited D3D12
through Rosetta/GPTK 4.0b2 on M1. Saved options now read gfx_vsync=0 and
both frame limits=0. The screenshot’s graphics mode was not separately
recorded; do not label this as an uncapped Vibrant Visuals benchmark.
This establishes removal of the original 60 FPS production/presentation
cap in this configuration, not a changed physical display refresh rate or
a sustained performance result.

The 0.2 profile/content increment passed 21 Python and 3 Rust regression
checks. A fresh scratch profile initialized and installed the licensed
Microsoft GameInput MSI; a second setup reused completed registrations and
DLLs. The existing My World save was backed up, restored into that scratch
prefix, and re-exported with all 10 archive entries matching byte-for-byte.
A real direct-launch .app was generated and its ad-hoc signature verified.
New-profile sign-in/gameplay and actual shortcut launch remain owner checks.
Native UI inspection showed new navigation, but the computer-use pipe closed
again on the first attempted page click; no other UI automation was used.

### Native Xbox account port (0.3)

The native Profiles device-code flow, separate Xbox Keychain namespace, signed
host pre-auth chain and WineGDK registry/cache handoff are implemented. The
owner completed authorization and confirms the gamertag appears; account
metadata reports linked/prepared. A synthetic native Keychain round-trip
passed without accessing a user entry. Host HTTPS and x64 Wine WinHTTP both
received a live Microsoft device challenge. Scratch-prefix credential
seed/removal passed while Default's registry hash remained unchanged. An
already idle wineserver returns 1 for -k and 0 for -w; cleanup now accepts
that combination. Later runtime fixes establish in-game identity and a server
join, as recorded below; Friends and Realms remain untested.
See xbox-auth.md for the plaintext Wine/cache copies and crash-cleanup limits.


### Xbox-linked crash and threading follow-up

The JSON replacement moved the linked game to the menu. A later Store query
crashed in XTaskQueueDuplicateHandle at GDK RVA 0xBA83. The intended upstream
Store fix had been silently skipped: git apply inherited the parent repository
from the build subdirectory. Both runtime builders now stop Git discovery at
the copied tree's parent, reject skipped patches and reverse-check application.
The rebuilt Store implementation returns its unsupported-service error while
leaving caller async blocks intact. Store, JSON and WinRT probes pass; the
owner confirms stable menu and apparent in-game sign-in. Server joining still
failed with a generic error.

The pinned GDK-Proton Windows threading delegate was absent. It is now
checksum-verified and installed for linked launches. Scratch queue/async
lifecycle checks pass, although native bootstrap reports class-not-registered.
Real-game tracing confirms native delegate loading and interface forwarding.
The owner retried the same server and confirms “Server joins.” This verifies
server access in the tested native macOS configuration. Friends, Realms,
Marketplace and broader server compatibility remain untested. The diagnostic
session is still open; normal launcher Play defaults to logging disabled.
See xbox-auth.md for details.
