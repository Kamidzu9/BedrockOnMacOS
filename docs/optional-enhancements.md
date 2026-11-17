# Optional enhancements

Add-ons → Enhancements contains four independent, opt-in tools. Nothing is
installed by default. Close Minecraft before changing an enhancement. The page
shows the current profile and build and refreshes its state after each operation.

DirectX 12 is recommended. BetterRTX needs ray tracing and an activated RTX
resource pack; the DirectX 11 DXMT fallback cannot run RTX shaders. Installing
an enhancement does not change renderer, graphics preferences or pack activation.

## LeviLamina

The initial client integration installs LeviLamina 26.60.5 for **Minecraft
1.26.60 Release**. Other versions and Preview are disabled, with a reason shown
on the card. This is an experimental Wine integration, not a claim that all
client mods work. It does not install the Bedrock Dedicated Server variant.

The installer reads the tagged official client tooth manifests and their pinned
dependencies (PreLoader, PeEditor, CrashLogger, localization and client runtime
data), verifies the release assets with GitHub's SHA-256 digest and applies only
their file placements. It never executes downloaded manifest scripts. Client
mods can be added using Open Mods Folder; they must match the loader/game.

At launch, public loader dependencies are linked from the profile into the
verified RAM-disk game stage, and
PeEditor injects PreLoader into the licensed, decrypted RAM-disk executable.
Neither that plaintext image nor its backup is saved outside the RAM disk.
After a successful image transfer, the handoff releases the anonymous duplicate
inherited from Xodus so PeEditor has room for its temporary rebuilt executable.
Only unlinked regular files on that verified RAM volume can be reclaimed. The
temporary patch backup is removed after PeEditor succeeds.
AppxManifest.xml and MicrosoftGame.Config are copied into the stage as well:
LeviLamina changes the app display name, which must not invalidate the shared
download's installation inventory.
Loader payloads and mods are scoped to profile, runtime and build. Removing the
loader removes that build's loader payload, keeps player-supplied client mods
and persistent configuration in a recovery folder, and keeps worlds and resource packs. Updates to a build require reinstalling its loader.

Official client installation reference:
https://docs.levimc.org/LeviLamina/user_guides/install_on_client/

## BetterRTX

Browse presets opens https://bedrock.graphics/install/. Download a compatible
`.rtpack`, then choose Install Preset. The launcher requires all three RTX
material files, checks archive paths, rejects symbolic links and duplicate names,
and limits both compressed and expanded sizes. Presets are supplied by their
authors; choose one made for your exact Minecraft version.

Shader files are stored as a per-profile/runtime/build overlay and copied into
the RAM-disk stage. The original downloaded game files stay intact for Xodus
integrity verification. Remove returns subsequent launches to the vanilla
materials. Build version changes block stale overlays until reinstalled.

## Vanilla RTX Tuner

The current upstream Vanilla RTX App is distributed through the Windows Store
and uses Windows UI APIs. This integration provides **native, focused tuning
controls**, not the full Windows app or its shader upgrader, RTX Reactor or DLSS
manager. No Windows Store app is downloaded or launched.

Install enables fog-distance, emissivity and roughness multipliers (0–4×) for
installed, unlinked resource packs. Fog uses numeric `fog_start`/`fog_end` values;
MER tuning supports uniform numeric RGB values and non-interlaced 8-bit RGB,
RGBA and indexed PNG textures referenced by `.texture_set.json`. Metalness and
alpha are retained. Unsupported image formats fail before changes are applied.

Tuning is shared across builds within a profile/runtime, just like its packs.
Each pass starts from the first backed-up original, so multipliers do not stack.
Set all multipliers to 1 and apply to reset a pack, or remove the tuner to restore
all tuned packs. Originals for packs that were removed or upgraded are retained
in a recovery folder instead of being restored over a different pack version. Restart/reload Minecraft to see modified pack assets.

Upstream project and full feature set:
https://github.com/Vanilla-RTX/Vanilla-RTX-App

## DLL Injection

Loads player-chosen 64-bit Windows DLLs into Minecraft once it is running,
separately from LeviLamina: no loader, no PE patching, and the licensed image is
not touched. It works on any Release or Preview build, on FEX and Rosetta.

Add DLL… copies the file into the profile's enhancement store for the selected
build (`<store>/<build>/dll-injection/dlls`, beside LeviLamina's payload), so the
original can be moved or deleted. Only x64 DLLs are accepted; 32-bit, ARM64 and
non-DLL files are refused with the reason. Adding the first DLL turns injection on.
Each DLL has its own checkbox, and Disable leaves all of them out of launches
without removing them. "Load after start" waits 0–60 seconds (default 10)
after the game process appears, for DLLs that expect the game to be initialised.

At launch, `wine-handoff.py` starts `artifacts/dll-injector/blockintosh-injector.exe`
(source: `native/dll_injector/blockintosh_injector.c`, built by
`scripts/build-dll-injector.py`) with the game's own Wine and prefix, without
the game-host routing variables. It waits up to 240 seconds for
`Minecraft.Windows.exe`, then loads each enabled DLL in order with `LoadLibraryW`
on a remote thread. Activity shows one line per DLL (loaded, or why not); the
helper is stopped when the game exits. A failed injection never stops the game.

The approach follows Injectosh (https://github.com/NaySurGithub/Injectosh), a
standalone injector app for Blockintosh. The helper here is a separate
implementation of the same standard technique; no Injectosh code is bundled.

Validated with Blockintosh Wine 3.0 on both the arm64/FEX and x86_64/Rosetta
builds against a stand-in `Minecraft.Windows.exe` and a probe DLL. Not yet
validated with real Minecraft and real client DLLs.

## Validation limits

Automated tests exercise profile isolation, archive rejection, RAM-only loader
patching, shader overlays, PNG channels, non-stacking tuning and restoration.
Real-game LeviLamina/client-mod and third-party preset compatibility still need
manual testing with the new signed Wine 2.0 runtime archives.

Both Wine 2.0 release archives were downloaded and matched their published
SHA-256s. Their embedded core/driver records match the release pins. The assembled
debug app passes deep signature verification. Live build 77 testing successfully
patched the licensed RAM image and loaded LeviLamina and Arke; the Arke run then
exited with a FEX DXGI exception during additional swapchain creation. Successful
loader installation does not establish graphics or shader compatibility.

Build 78 reached the Minecraft 1.26.60.5 main menu with LeviLamina 26.60.5 on
FEX/Mullion, with no Arke installed. All 12,898 downloaded game files still
passed the installation inventory check afterward. No worlds were opened;
Arke/shader compatibility remains unresolved. The focused automated suite has
141 passing tests, including anonymous RAM-file reclamation and manifest isolation.

Build 75 uses the standard library-and-management column layout. Installed
Windows package versions are decoded for display and loader compatibility: for
example, package 1.26.6005.0 is Minecraft 1.26.60.5. The raw packageVersion is
retained for identity checks and new receipts; existing raw-version receipts
continue to match the same installed game. No game files are rewritten.

Build 76 pins SHA-256 checksums for each client dependency archive. Older GitHub
releases can return a null asset.digest; PeEditor 3.9.0 uses the checksum published
in its release notes. Pinned files download directly without release-API calls;
unpinned or changed files still require verification. HTTP and metadata failures
produce actionable errors instead of a Python traceback.
