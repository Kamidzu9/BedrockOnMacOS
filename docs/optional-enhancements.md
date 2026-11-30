# Optional enhancements

Add-ons → Enhancements contains four independent, opt-in tools. Nothing is
installed by default. Close Minecraft before changing an enhancement. The page
shows the current profile and build and refreshes its state after each operation.

DirectX 12 is recommended. BetterRTX needs ray tracing and an activated RTX
resource pack; the DirectX 11 DXMT fallback cannot run RTX shaders. Installing
an enhancement does not change renderer, graphics preferences or pack activation.

## LeviLamina

Each LeviLamina release is made for one Minecraft build. Blockintosh keeps an
index of every release and offers the ones made for the selected Release build;
other builds and Preview show the newest supported build instead. This is an
experimental Wine integration, not a claim that all client mods work. It does
not install the Bedrock Dedicated Server variant.

### Release index

The index (`scripts/launcher_levilamina.py`) lists every release of
`github.com/LiteLDev/LeviLamina` from its GitHub releases and reads the package
manifest each release tags: `tooth.json` (formats 2 and 3) up to v26.60.7,
`lip.toml` (format 4) from v26.60.8. A release's client build is the `client`
variant in `tooth.json`, or the default variant's `side = "client"` entry in
`lip.toml`. Its Minecraft build is the one its client variant's
`github.com/LiteLDev/bedrock-runtime-data` dependency names:

| Runtime data | Minecraft build | Matches |
| --- | --- | --- |
| `26.60.5-client.20` | 1.26.60.5 | 1.26.60.5 only |
| `1.21.132-client.11` | 1.21.132 | any 1.21.132.x |

Minecraft's 2026 versions are named 26.x, but their Windows packages (and the
launcher's build versions) are 1.26.x, so `26.60.5` is Minecraft 1.26.60.5. A
release without a client variant (LeviLamina before v1.8.0) or without its
client archive is listed but never offered. The index also records each
release's tag date, pre-release flag, Bedrock Dedicated Server version, client
dependencies and the client archive's SHA-256 from GitHub.

A copy of the index ships with Blockintosh (`levilamina-index.json`, built by
`launcher_levilamina.build_index()`), so the picker works offline. When the
LeviLamina card is opened the launcher refreshes it into its data folder
(`levilamina-index.json`) if it is more than six hours old; only new tags'
manifests are read, since a tag's files do not change. A failed refresh keeps
the copy on disk and says so under the picker.

`launcher_service.py enhancement-levilamina-versions --game-dir <build>
[--refresh auto|force|never]` prints the picker's data: the releases for the
build (newest first), the recommended and installed versions and the builds
LeviLamina supports.

### Choosing, upgrading and downgrading

The recommended release is the newest full release for the build; a
pre-release is recommended only when nothing else supports it. The Version menu
chooses another one before installing. Once installed, Change version installs
another release for the build in place of the installed one, after a
confirmation: the new release is downloaded and verified first, the player's
mods, their files, LeviLamina's `config` folder, the played-worlds record and
the on/off state are copied across, and only then is the installed release
replaced. A failed download or check leaves the installed release as it was.
The card notes when a newer release than the installed one is available.

`enhancement-install --id levilamina [--loader-version <version>] [--replace]`
does the same from the command line; a version made for another build is
refused.

### Downloads

The installer reads the chosen release's client manifest and installs its
client dependencies (PreLoader, PeEditor, CrashLogger, localization and client
runtime data). A wildcard dependency such as `1.4.*` resolves to the newest full
release that matches; `#client` dependencies use that package's client variant.
Only packages under `github.com/LiteLDev/` are accepted, and each archive must
be a release download of its own repository. Every archive is checked against a
SHA-256: the pins in `sources.lock.json` first, then LeviLamina's digest from the
index, then GitHub's published digest for the dependency; an archive with none
is refused. Only the manifests' file placements are applied; downloaded
manifest scripts are never executed. The receipt records the LeviLamina version,
the build it was made for and each dependency's version. Client mods can be
added using Open Mods Folder; they must match the loader/game.

### Mod library

With LeviLamina installed, the LeviLamina page lists the client mods of the
LeviMC catalogue (<https://levimc.org/mods/>) under Mod Library, searchable,
with each mod's logo, stars, downloads and the LeviLamina range of its newest
version. The catalogue is JSON published by levimc.org and read by LeviLauncher
and lip: `api/v4/mods/index.json` lists every mod, and
`api/v4/mods/<id>/index.json` has one mod with every version, each version's
variants (side, platform and dependencies) and where its package file is.
Blockintosh keeps the list in its data folder (`levimc-mods.json`) for an hour.

A mod is listed when its newest version has a Windows x64 client entry, and is
marked by how it fits this build:

| Mark | Meaning | Action |
| --- | --- | --- |
| Works with LeviLamina X | Its range admits the installed LeviLamina | Install |
| Needs LeviLamina Y | Its range admits another LeviLamina release for this build | Use LeviLamina Y (the version switch) |
| Its newest version needs another LeviLamina | It is listed for this Minecraft build | Install (the newest version that fits) |
| Made for Minecraft Z | None of the above | Shown under All client mods |

Ranges are read as lip reads them (Semver for .NET's ranges, npm's syntax:
`||`, comparators, `^`, `~`, `26.60.*`, hyphen ranges); a pre-release only
matches a range that names a pre-release of the same version.

Installing follows lip's package protocol (`lip-package(7)`, `lip.toml(5)`,
`lip-compatibility(7)` in github.com/LiteLDev/lip): the newest full release
(then pre-release) whose client entry admits the installed LeviLamina, read
from the package file at its version tag (`lip.toml`, or a format 3
`tooth.json` read as one), in the default variant or else `client`. Blockintosh
installs less than lip does, and refuses the rest with a reason:

- GitHub repositories only; an entry must declare a LeviLamina range.
- Assets of type `mcmod` (written whole into `mods/<manifest name>/`) and `zip`
  (placed as its `place`/`placements` say), downloaded only from a release of
  the mod's own repository, each checked against the SHA-256 GitHub publishes
  for it. `self`, `tar` and other types, and placements outside `mods/` or into
  `mods/LeviLamina/`, are refused. Hooks are never run.
- The mods it depends on are installed first, unless one installed from the
  library already satisfies the range. Everything is downloaded and checked
  before anything is written.

Updating a mod works as lip updates a package: the files the installed version
wrote are removed, the new version's are written, and everything else in the
folder stays, such as Arke's `shaderpacks` and logs. The mod's `config` and
`data` folders are kept even where the new version ships its own defaults.
`library.json` beside the loader's receipt records which folders came from the
library (catalogue id, version, LeviLamina range, the files it wrote). The
installed-mods list shows a library mod's release version (a mod's own
`manifest.json` can lag behind: Arke 0.1.7's says 0.1.0) and marks
a library mod whose range does not admit the installed LeviLamina, for example
after a version switch, and the library offers an update when a newer version
fits. Removing a mod forgets its record.

Commands: `enhancement-mod-library --game-dir <build> [--refresh auto|force|never]`
prints the list; `enhancement-mod-library-install --game-dir <build> --mod <id>
[--version <version>]` installs a mod.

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
and persistent configuration in a recovery folder, and keeps worlds and resource packs. Updates to a build require reinstalling its loader, choosing a release made for
the new build.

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
