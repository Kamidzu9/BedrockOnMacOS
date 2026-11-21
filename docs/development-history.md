# Development history (former README)

This is the project README as it stood before the open-source release. It is
kept as a record of the original investigation and early launcher builds. Many
runtime names, versions and limits below are historical snapshots. The current
overview is the [README](../README.md).

Current integration at the time: [Blockintosh Wine 2.0 for Rosetta and FEX](runtime-selection.md),
with [optional LeviLamina, BetterRTX and native RTX tuning](optional-enhancements.md)
in Add-ons → Enhancements. The notes below include historical runtime snapshots.

**Current development runtime policy:** mcSoda/Rosetta supports D3DMetal
with DirectX 12 and an optional Rosetta-only DXMT/DirectX 11 fallback.
FEX with VKD3D-Proton/MoltenVK is experimental. Mullion is excluded
from normal launches. See [runtime selection](runtime-selection.md).
The release and investigation notes below describe their original snapshots.

**Blockintosh 0.6.5-beta:** both launchers use the community-patched
[mcSoda recipe `2e65fdd4d801`](https://github.com/koels-net/mcsoda/commit/2e65fdd4d801f6df18b96966db5cd93d4f6782b7).
Build 56 adds the verified Wine hostname initialization fix and uses a local source archive; follow [runtime setup](mcsoda.md), then
run `python3 scripts/setup-mcsoda.py` before `python3 scripts/build-native-app.py`.
The packaged app includes the backend, Python, Wine and required runtime
components. Existing profiles and saves keep their paths. macOS requirements
remain 15.0 for the launcher, 15.4 for GPTK 3 gameplay and 26.4 for GPTK 4.
See the [patch audit and runtime setup](mcsoda.md) and
[beta packaging](beta-release.md). Earlier investigation results below
refer to the runtimes used at the time.

The [Metal RT and MetalFX audit](metal-rt-upscale-audit.md) includes native
GPU controls and an opt-in GPTK MetalFX bridge experiment. Minecraft visual
correctness and 60+ FPS ray-traced gameplay remain unverified.

For the DirectX 11 fallback, disable **Use FEX (Experimental)**, then enable
**Settings → Runtime → Advanced compatibility → Use DXMT fallback (Rosetta only)**.
Turn DXMT off for mcSoda/Rosetta with D3DMetal/DirectX 12. FEX/VKD3D is a
separate experimental option and retains its own prefix. Explicit low-level graphics diagnostics still use
`launch-experiment.py` with the desired `--engine` and `--graphics` arguments.

Experimental work toward running Minecraft Bedrock for Windows/GDK on
Apple Silicon using a macOS Wine engine. **A singleplayer world, working inputs and Vibrant Visuals have been
confirmed by the account owner on this Mac. Xbox sign-in and a successful
server join are also owner-confirmed with the pinned threading delegate.**
Release and Preview friends lists and in-game joining are owner-confirmed.
Sustained performance and Realms remain to test. One real-game
shutdown exited successfully and released the RAM disk; repeat shutdown
reliability has not been checked.

GameHub 0.8.613 on this Mac includes macOS Wine/Proton 10 and 11, an
ARM64EC engine, and native Mach-O FEX libraries. Its FEX component is a
Wine CPU backend; it does not establish a Linux VM. The inspected engines
have no WINE_DLL_FILE_MAP marker in ntdll and no xgameruntime.dll.

The pinned Xodus source already includes macOS authentication, native Apple
Keychain storage and a RAM-disk implementation for encrypted images.
We built the CLI natively with BedrockOnLinux's five downloader fixes.
Microsoft sign-in, package resolution and licensed extraction passed.
A patched xgameruntime.dll also loaded successfully under both GameHub's
x86_64 engine and its native ARM64EC/FEX engine.

## Use

Python 3.9+, Rust 1.98+ and protoc are required. The build helper uses the
existing nightly Rust toolchain. Set BOM_RUST_TOOLCHAIN=stable to use an
installed stable toolchain new enough to build Xodus.

    python3 bedrock_macos.py doctor
    python3 scripts/build-xodus.py
    python3 bedrock_macos.py xodus-help
    python3 bedrock_macos.py login
    python3 bedrock_macos.py resolve
    python3 bedrock_macos.py download --destination "/path/to/Minecraft"

Use --edition preview with resolve/download for Minecraft Preview.
Downloads use your own Microsoft account and license. The native backend
uses Apple Keychain and preserves your real home directory. The download
command writes the game to the specified destination; resolve prints
package information without downloading it.

doctor --json reports installed engine formats and capability markers
without executing Wine or reading accounts. Marker presence alone does not
prove loader compatibility. --xodus selects another native binary and
--engine-root selects another wine-engine directory.

## Runtime experiment

    python3 scripts/build-gdk.py
    python3 scripts/build-winrt.py
    python3 scripts/build-gameinput.py

Xbox-linked launches also require the separate Windows GDK threading delegate.
Download the pinned [GDK-Proton 10-32 archive](https://github.com/Weather-OS/GDK-Proton/releases/tag/release10-32)
to artifacts/runtimes/downloads/GDK-Proton10-32.tar.gz, then run:

    python3 scripts/prepare-threading.py

The script checks the archive and DLL hashes and extracts only that delegate.
Continue with the runtime probes or game launch:

    python3 scripts/launch-experiment.py --winrt-probe
    python3 scripts/launch-experiment.py --engine gamehub-fex --winrt-probe
    python3 scripts/launch-experiment.py --winrt --native-gameinput

The build helpers require Homebrew's x86_64-w64-mingw32-gcc and the installed
community mcSoda engine's WIDL/winebuild tools. Modules are compiled in isolated
copies of pinned WineGDK source. Prefix registry updates and added DLLs are
experimental setup, not an installer for an existing GameHub game.

**The x64/D3DMetal route now loads a singleplayer world with working inputs
and Vibrant Visuals**, confirmed by the account owner. The missing-component
screen was resolved by selecting the installed Microsoft GameInput runtime.
Metal HUD screenshots measure 60.00 FPS with a 16.67 ms frame interval at
1440×766. The owner-confirmed Vibrant Visuals scene reports 10.49 ms GPU time.
A subsequent owner-tested VSync-off screenshot measures 124.62 FPS, 8.02 ms
frame interval and 5.12 ms GPU time at 1440×767. Its graphics mode was not
separately recorded. These are snapshots; sustained performance is unmeasured.

The default engine is community mcSoda v0.1.2-blockintosh (Wine 11 x64 through Rosetta), with
the pinned GPTK 4 beta 3 D3DMetal component. Install it with
`python3 scripts/setup-mcsoda.py`; see [mcSoda integration](mcsoda.md). Select --engine gamehub-fex for
native ARM64EC/FEX or --engine gamehub-10 for Wine 10. FEX uses built-in
graphics because installed D3DMetal has an x64 Unix library. A real-game
FEX test faulted; passing module probes do not establish gameplay.

Use --wine "/path/to/wine" --prefix artifacts/independent-prefix to test
another macOS Wine. A custom executable requires an explicit separate
prefix. Gcenx Wine 11.18 was downloaded, checksum-verified and game-tested;
its built-in renderer rejected the requested graphics feature levels.
See [runtime candidates](runtime-candidates.md).

An isolated [(Not)Proton 1.1.4 / CrossOver 26.3 + D3DMetal experiment](notproton-bedrock-investigation.md)
passes D3D12 12_1 and GPU indirect-draw readback checks and loads a world
with working input. Its paired D3DMetal 3.0 measured an owner-reported
49–50 FPS with Vibrant Visuals on Performance. The helper also accepts an
external GPTK 4.0b2 pair in a separate runner, whose rendering probes pass;
in-game functionality is also owner-confirmed. VSync and Game Mode differences
prevent a fair FPS comparison so far. The launcher default is unchanged.

Optional input routes:

DualShock 4 and DualSense now use mcSoda's SDL Xbox-compatible mapping
automatically. See [controller setup and hardware validation](controllers.md)
for Bluetooth pairing and the isolated input probe. Physical Sony controller
gameplay validation is still pending.

    python3 scripts/launch-experiment.py --winrt --native-gameinput
    python3 scripts/launch-experiment.py --winrt --winegdk-gameinput

--native-gameinput uses the game's Microsoft redistributable already
installed in the selected experimental prefix. It currently fails the
object-release probe. --winegdk-gameinput uses our standalone module; its
lifecycle probe passes, but its real device input still needs testing.
The Microsoft route is the one confirmed working in Minecraft.
--gameinput-probe runs tests/gameinput_probe.c's compiled executable instead
of Minecraft; compile it to artifacts/gameinput_probe.exe with MinGW,
-municode, -lole32 and -luuid. Use a separate prefix for comparisons.

For startup diagnostics, compile tests/startup_trace.c with MinGW and
-municode to artifacts/startup_trace.exe, then pass --startup-trace and
--trace-log. --trace-rva adds a one-shot main-image function breakpoint;
--inspect-rva disassembles a small RVA interval on the verified RAM disk.
This debugger is diagnostic and software-breakpoint execution under FEX
has stalled. Use ordinary launch mode for play testing.

For the next performance check, after closing the current game normally:

    python3 scripts/launch-experiment.py --winrt --native-gameinput --metal-hud --debug-channels=-all

--metal-hud sets MTL_HUD_ENABLED=1 only for the launched processes, using
[Apple's documented HUD control](https://developer.apple.com/videos/play/tech-talks/110339/).
HUD visibility is verified by the supplied in-world screenshots. This command
launches the working configuration without the startup debugger or its
inactivity timeout. Performance logging and frame pacing are future checks.

Relaunches check the saved prefix registry values and DLL contents. Completed
setup is reused; missing or changed registrations are imported in one bounded
Wine command. --setup-only verifies this setup without launching Minecraft.
The /etc/machine-id warning also appeared during the successful game test;
it does not by itself indicate a launch failure.

The RAM disk is detached when the game exits. The installed executable
remains encrypted. Singleplayer evidence comes from the owner's actual in-world test, not an
exit code or DLL load. The owner also confirms Xbox sign-in and a successful
server join. Friends lists and in-game joining work in Release and Preview;
Realms and repeated graceful shutdown reliability remain unverified; an earlier recorded real-game run exited 0 and detached its RAM disk.
[Validation results](validation.json) and
[the investigation](runtime-investigation.md) record evidence.

[sources.lock.json](../sources.lock.json) pins upstream commits, patch hashes
and the independently downloaded runtime. Source/build trees are ignored
by Git; scripts/prepare-sources.py --gdk recreates the pinned modules.

## Native SwiftUI launcher

    python3 scripts/prepare-launcher-auth.py
    python3 scripts/build-native-app.py
    open artifacts/Blockintosh.app

Open native/BedrockOnMacOS/Package.swift in Xcode to edit the native app. The
build script honors the selected Xcode, explicitly resolves its macOS SDK,
and ad-hoc signs a local development app. macOS 15+ is targeted. The launcher
uses the Sense reference's visual language throughout all seven native SwiftUI
pages: a blurred desktop wallpaper, compact icon rails, nested cards, green controls,
and staged page transitions. Cards show real installed builds, saved worlds,
the active profile and account. Installed Minecraft artwork and world thumbnails
are loaded locally when available. Account portraits use the selected readable
classic skin or a cached Xbox gamerpic, with a neutral initial as the fallback.
Use the rail tooltips or Command–1 through Command–7 to navigate. Window
content scrolls at smaller sizes, and motion respects Reduce Motion.
The background follows the wallpaper on the launcher window’s display and
refreshes when it or the system’s light/dark appearance changes. HEIC wallpapers
use their appearance metadata to select the matching image. An unavailable
wallpaper uses a neutral background. Light appearance uses pale cards and rails
with dark text; dark appearance uses dark cards and mint controls. The wallpaper
wash adapts to image brightness so exposed text stays readable in both modes.

The 0.5.0 preview detects the existing licensed build and connects Play, Microsoft
Store sign-in, Release/Preview acquisition, build-catalogue selection,
runtime/HUD settings, setup verification, and live Activity output to the
working local backend. Profiles adds separate Wine prefixes; shared accounts
provide saved Xbox and Xodus credential references. Default preserves the existing setup. New profile data and backups
live in ~/Library/Application Support/BedrockOnMacOS. Prepare runtime installs
the licensed game’s bundled GameInput payload directly into a fresh profile. Profiles
inherit the selected account’s Store sign-in for licensed launch. Acquisition remains through your Microsoft license.
Historical builds use BedrockOnLinux's indexed official-CDN validation.

In 0.6.6, **Download options** controls concurrent Xodus transfers (1, 4, 8 or
16; default 8). Latest downloads can select Minecraft for Windows, the
Java & Bedrock PC bundle, or another Microsoft Store product ID. The known
bundle resolves to its Bedrock component and still requires Microsoft's license
verification. Alternate products install alongside existing builds and must
match the selected Release/Preview edition. Numbered versions keep using their
validated catalogue URLs. Xodus streams and decrypts files concurrently;
aria2 is not required.

In the game window, Command-C/X/V/A/Z/Y map to the corresponding Control
editing shortcuts. Wine's native clipboard bridge handles macOS text exchange.
The mapping preserves other macOS shortcuts and leaves native launcher fields
to AppKit. Live clipboard and game acceptance checks remain on the
[0.6.6 readiness checklist](release-0.6.6-readiness.md).

Use **Profiles → Minecraft version → Update or change version** to
update an existing profile or choose another installed/catalogued build. The
launcher remembers a build for each profile and keeps its worlds, settings,
skins, packs, and account. Updates install alongside existing shared builds and
select the downloaded build only after verification and runtime setup succeed.
Back up the profile first using the action in the version sheet: worlds saved
by newer Minecraft versions may not work in older versions. Release and Preview
use separate game data. Existing direct-launch shortcuts keep their configured
build; recreate a shortcut to follow a changed version choice.

The world-loading test controls in Activity appear only while **Advanced Freeze
Diagnostics** is enabled in Settings.

Xbox gamerpics are retrieved from Microsoft's profile service during sign-in,
once for a missing picture when opening the launcher/Accounts, or through
Accounts → account menu → Refresh gamerpic. Picture loading uses the existing
Xbox cache without triggering Keychain or refreshing credentials during status
polling. An expired token requires Refresh Xbox sign-in. Local classic-skin
lookup matches the account's options, selected pack UUID and skin name; encrypted
Marketplace packs and Character Creator appearances fall back to the gamerpic.

Accounts provides **Xbox online sign-in**, separate from Store sign-in.
Complete the Microsoft device code in your browser. The saved account's refresh
token is stored in Apple Keychain; the launcher prepares the Xbox profile,
PlayFab, multiplayer and Realms tokens before launch. Gamertag display after
sign-in has been confirmed by the owner. Xbox-linked launch exposed a stock
JSON-runtime stub and unsafe WineGDK error cleanup. Corrected patch application
now includes the upstream Store-error and threading fixes. Adding the pinned
threading delegate cleared the earlier generic server-join failure: the owner
confirms the game is signed in and successfully joins a server. The delegate
also passes focused queue/async probes. The owner confirms Friends lists and
in-game joining in Release and Preview. Realms remains untested. The launcher
now publishes Xbox presence while playing; a real Preview session was read
back as Online. Accounts can disable this per profile, and Offline selection
never publishes presence. The dashboard reads real online friends; use the
in-game Friends tab to join.
Removing an Xbox account clears its Wine token copies and online caches;
worlds and Store credentials are preserved.
See [Xbox port and credential lifecycle](xbox-auth.md).

The launcher also updates **Discord Rich Presence** for launcher activity,
Minecraft Release/Preview, The Editor and detected game sessions, with elapsed
time, artwork and a project button. Settings → Discord Rich Presence controls
sharing immediately, including for Offline profiles. Discord desktop must be
running. See [Discord setup and privacy controls](discord-presence.md).

Settings includes an experimental VSync/frame-limit control. Apply only
while Minecraft is closed; it writes a backup beside options.txt and changes
only gfx_vsync and the two saved frame-limit values. A lower cap such as 30
FPS checks whether the game limiter works; VSync off plus Unlimited tests
whether the 60 FPS presentation cap can be removed. Measure both with the
HUD. The owner confirmed VSync off removes the original 60 FPS cap; individual
lower/higher frame-limit values still need recorded measurements.

Worlds lists the active account’s saves and supports timestamped backups,
.mcworld exports, and world/pack/addon/template/skin-pack imports. Existing
saves and exports are never overwritten. Finder’s Open With can send
Minecraft content files to the launcher. Settings can create a direct-launch
.app for the selected profile/build/runtime; it can also be added to Steam
as a non-Steam app. These shortcuts still depend on the source checkout.

Earlier development previews required this checkout, Python, built
modules/Xodus, and externally installed Wine/GPTK. The 0.6.0-beta candidate
packages these runtime dependencies; public distribution checks remain open.
[Launcher port scope](native-launcher-port.md) records implemented
features, checks, and remaining work.

## Sources and licensing

- [BedrockOnLinux](https://github.com/Wyze3306/BedrockOnLinux), MIT.
- [Xodus](https://github.com/xodus-gaming/xodus), GPL-3.0.
- [WineGDK](https://github.com/Weather-OS/WineGDK), Wine licensing.

No Minecraft files, account data or third-party binaries are committed.
Distributing a built Xodus binary requires the corresponding patched
source and GPL license.

### Shared Xbox accounts (launcher 0.4.0)

Open **Accounts → Add Xbox account**, then choose the global account in the
sidebar. **Profiles → Account for this profile** can inherit that selection,
pin a saved account, or stay offline. Existing Xbox sign-in is adopted without
moving credentials. The Play card shows the account that the selected profile
will use. Xodus Store credentials use the same saved account's namespace reference;
the Accounts page shows whether they are saved. Complete Store sign-in with the
same Microsoft account when needed. Xbox and Store tokens remain separate.

Account selection persists across restarts. Close Minecraft before changing
accounts. Removing an Xbox account preserves worlds and Store credentials.

### Profile deletion, archives, recovery and repair

Profiles provides **Archive profile**, **Restore archive**,
**Delete profile**, **Archive on this Mac**, **Recover**, and **Repair runtime**. Close Minecraft before
using these operations. `.bomprofile` archives contain Minecraft worlds, packs
and settings for every engine, including all saved Minecraft account folders.
They include Release, Preview, legacy UWP and local-account save locations.
New exports use archive format 2; this launcher also imports format 1 archives.
They exclude Wine registries, runtime binaries, Xbox token caches and saved
Keychain credentials. Archives are verified and never overwrite an existing
file; imports reject unsafe paths, links, Unicode/case collisions and excessive
expansion. Empty directories are preserved.

Restoring publishes a new profile with a new identifier and **Offline** selected.
Prepare its runtime, then explicitly choose a saved account or complete Store
sign-in for licensed play. Finder Open With can restore one `.bomprofile` file.
Deleting a managed profile permanently erases its local directory and its
local backups, then removes its saved profile/account and build references.
Shared game builds and saved global accounts remain available. The confirmation
also offers **Keep archive instead**. Archived profiles have **Recover** and
**Delete** actions.

Archiving on this Mac retains the complete local directory under
Application Support/BedrockOnMacOS/removed-profiles; **Recover** returns it to
its original identity and account binding. Default cannot be deleted. Local archiving
preserves shared accounts, Store credentials and separate world backups.

Repair first creates a verified `.bomprofile` backup in the selected profile's
backups folder, then verifies the port's DLLs/registrations and reinstalls the
licensed game's bundled GameInput runtime. Repair stops if backup creation
fails. It repairs runtime components in place; full prefix rebuild and data
relocation remain future work. Offline launch now also stops the prefix and
removes any registry refresh token left behind by an interrupted online session.

Run regression checks with the prepared launcher Python, which includes the
required authentication dependencies:

    artifacts/launcher-python/bin/python3 -B -m unittest discover -s tests
    artifacts/launcher-python/bin/python3 -B scripts/check-profile-lifecycle.py

The second command exercises archive/restore, fresh setup, runtime repair and
removal/recovery with real Wine in temporary scratch profiles. It launches no
game and performs no sign-in. See [UI overhaul readiness](ui-overhaul-readiness.md)
for backend contracts and the remaining validation/release boundary.

## Remaining port work

The core launch path now works on this Mac: Minecraft reaches a singleplayer
world with working input and Vibrant Visuals, the launcher can sign in to Xbox,
and one server join succeeded. The remaining work is to validate the new
account UI, finish online feature coverage, port the remaining useful
BedrockOnLinux features, and prepare a distributable macOS app.

### 1. Validate accounts and profiles in the game

- Add a second Microsoft account and confirm the global picker survives a
  launcher restart and selects the intended identity at the Minecraft menu.
- Try global selection, a profile pinned to a different account, and Offline.
  Confirm the selected profile uses the matching Xbox identity and Store
  license, and changing accounts never leaks a previous identity into a game.
- Confirm Xbox and Microsoft Store sign-in belong to the same Microsoft
  account. The launcher currently shows whether Store credentials are saved;
  it does not verify that the Store identity matches the Xbox gamertag.
- Play, download or verify a licensed install from a newly created profile,
  then check its worlds and GameInput setup. Scratch setup and data round-trips
  passed, but normal play from a new managed profile still needs confirmation.
- Exercise reauthentication, cancellation, expired credentials, account
  removal, and the Offline fallback. Confirm they preserve worlds and any
  Store credentials the user kept.

### 2. Finish online gameplay and shutdown checks

- Extend Friends testing and validate Realms, invites and Marketplace. Friends
  lists and in-game joins are owner-confirmed in Release and Preview; the
  remaining Xbox services have not been validated. The current WineGDK
  Marketplace path is unsupported, and the native Gaming Services class is
  still unregistered, so identify which service-dependent features need code
  and which need a documented support boundary.
- Test a wider mix of public and private servers, reconnects, and account
  switching between sessions.
- Repeat normal online shutdowns and confirm Wine stops, temporary RAM disks
  detach, and the Wine registry refresh token is removed. Recovery after a
  forced quit or crash also needs checking.

### 3. Measure graphics and finish integration testing

- Record lower and higher frame limits, Unlimited, and VSync on/off with the
  Metal HUD, using the same world and graphics mode. VSync off has reached
  124.62 FPS in an owner-provided snapshot; sustained frame pacing and the
  game's lower frame-limit controls still need measurement.
- Extend Preview and test historical licensed downloads. Preview 1.26.6030.0
  launches and joins after the WineGDK services-version update; Release
  1.26.5203.0 remains the baseline. Settings offers one bounded, opt-in Preview
  services compatibility retry; a newer GDK interface still needs runtime code.
- Compare enabled experimental DXMT with D3DMetal on the same world and
  settings. DXVK remains disabled pending DX12 support. Installed-component availability is not a
  claim of successful game rendering or performance. The
  [startup investigation](graphics-startup-investigation.md) records the
  DXMT helper-crash fix and the remaining DXVK/DX12 capability failures.
- Use the built app to exercise content import/export, Finder Open With,
  backup/restore of a real world, and direct-launch/Steam shortcuts. Unit and
  scratch checks cover archive safety and byte-for-byte world round-trips;
  several of these native UI flows and an actual shortcut launch remain open.

### 4. Port remaining launcher features

- Add reversible data relocation and full prefix rebuild/recovery. Data-only
  profile archive/restore, recoverable removal and in-place runtime repair
  are implemented in 0.5.0.
- Add runtime discovery, installation and update management. The current
  launcher uses the pinned community mcSoda runtime and separate GPTK renderer.
- Port controller navigation, accessibility polish, release notes and
  self-update support. Launcher-owned Discord Rich Presence is implemented;
  live application/artwork validation remains part of release checks.
- Decide whether each BedrockOnLinux feature has a useful macOS equivalent.
  Wayland/X11, UMU, ntsync, OptiScaler and Linux driver controls are
  platform-specific and are not currently part of this macOS port.

### 5. Package and release

- Make the app self-contained. The development preview still depends on this
  source checkout, Python, built backend modules and an externally installed
  Wine/GPTK runtime; generated shortcuts depend on the checkout too.
- Settle runtime, Xodus and WineGDK packaging and updates, include required
  source and license notices, and make installation/recovery safe for user
  worlds and credentials.
- Add release signing and notarization, then test install, update, rollback
  and removal on a clean supported Mac without the development checkout.
