# Blockintosh 0.6.3-beta preparation

`release.json` owns the app version, build number and release channel. The
lower-right rail displays `VERSION-CHANNEL`; the B / M mark and duplicate
page footers are removed. The home screen’s Blockintosh article is the first
beta's feature overview and support boundary below the 0.6.2 and 0.6.1 changes, authored
in `news/launcher.json`.

## Build

```sh
python3 scripts/build-native-app.py
```

Use `--output artifacts/beta-0.6.3/Blockintosh-Beta.app` to retain a versioned
candidate separately from the default development output.

The output is `artifacts/Blockintosh-Beta.app`, locally ad-hoc signed. The
builder stages a new app and verifies its signature before replacing an
existing candidate; an older candidate is retained with a `.previous-…` name.
Failed staging folders remain under `artifacts/.native-app-*` for diagnosis.

The builder needs Xcode, the prepared launcher authentication environment,
built Xodus/GDK/WinRT DLLs and the pinned threading delegate. Its default Wine
and D3DMetal **build inputs** are the known-working local GameHub engine
10000073 and GPTK 4.0-2 component. Override those inputs with
`--runtime-source /path/to/wine-engine` and
`--python-source /path/to/framework-python` when preparing another machine.
No component is downloaded by this build script.

Release metadata and offline news can be refreshed without rebuilding code via
`python3 scripts/build-native-app.py --metadata-only`; this recomputes the backend
inventory and re-signs/verifies the existing candidate. Use a full build for code
or runtime changes. Packaging rejects a native dependency whose declared macOS
minimum exceeds `release.json`.

The completed app contains:

- Native launcher, credential helper, artwork and offline beta news.
- A native macOS file picker for Minecraft's Classic Skins import. The WinRT
  picker class is registered in each profile to a separate `blockintosh.pickers`
  module, so Wine's existing storage DLL stays intact. A private per-launch
  bridge opens `NSOpenPanel` and returns the selected Mac file as a Wine Z: path.
  No manual copies into C: are needed. Cancel returns an empty selection, and
  closing the game cleans up the bridge and any open picker.
- Backend scripts, Xodus CLI, patched GDK/WinRT modules and the verified GDK
  threading delegate.
- Wine 11 x64 and the D3DMetal component used by the working configuration.
- Python.framework, the standard library, authentication/WebSocket packages,
  native library dependencies and a CA certificate store. Copied Mach-O
  dependencies are relocated before signing; bundle symlinks cannot escape.
- Two Game Mode host apps with a pinned final ntdll hash and relative runtime
  paths, source revision/patch records, available license notices, and a SHA-256
  inventory of the shipped backend.

Video settings read and write the selected edition's options. Preview never
falls back to Release's settings, even when Release was played more recently.
Run each edition once to create its options before changing frame pacing.

Gaming Services compatibility retry is one app-wide opt-in, shared by Release,
Preview and every profile. On first use, an existing opt-in in any active
profile is migrated to `launcher-settings.json` in Application Support. The
saved global choice takes precedence thereafter; profile archives do not export
or restore it. A mismatch may trigger one retry for exactly the observed
services revision, while unsupported GDK interfaces remain rejected. This does
not rewrite Minecraft or implement missing runtime APIs.

At run time the app selects its own backend before any old saved workspace
preference. It uses its bundled Python and Wine without falling back to
GameHub, Homebrew or a source checkout. A missing bundled component is an
installation error. `--development` explicitly retains the source-folder
launcher workflow instead of making a distributable app.

## Player data

The app excludes Minecraft downloads, Wine prefixes, player worlds, accounts,
tokens, caches and development logs. These are never copied from the developer
machine into a candidate. Microsoft credentials remain in Apple Keychain.
The packaged backend writes downloads and caches below
`~/Library/Application Support/BedrockOnMacOS`, with Default’s runtime prefix
under `default/prefixes/gamehub-x64`. Managed profiles and backups retain their
existing Application Support locations. Minecraft GameInput is installed from
the player’s licensed game, including for a fresh Default profile.

Development-checkout Default data is preserved in place and is not silently
migrated. Archive it with the development launcher and restore the `.bomprofile`
in the beta to bring saves and packs across. Re-download Minecraft through
the beta with the licensed Store account. Restored profiles start Offline.

Installed add-ons can be removed through **Add-ons → Installed → pack → Remove
Pack**. Removal uses the shared operation lock and closed-game gate, validates
the exact profile/edition pack, rejects linked content, and moves it into
`<prefix>/.removed-packs/<removal-id>`. The folder includes the original
relative location and pack files for manual recovery while Minecraft is
closed. Worlds and other packs are kept. Multi-pack add-ons are removed one
component at a time. Templates can be removed without deleting worlds created
from them.

Direct-launch apps copy the bundled backend too, so they do not depend on the
development checkout. They are consequently similar in size to the main app;
existing shortcuts created by older launchers retain their old dependencies.

## Release boundary

This output is a **local beta candidate**, not a public release approval.
Developer ID signing/notarization, clean supported-Mac installation and actual
gameplay with the relocated payload still need verification. Rosetta is required
for the x64 game runtime. **This candidate requires macOS 26.4+**: the copied
D3DMetal framework links `libdxccontainer.dylib`, whose Mach-O minimum OS is
26.4. The native UI itself targets macOS 14+, but that does not establish
compatibility for the included renderer. Packaging/isolated setup were checked
on macOS 26.5.2. Supporting older macOS versions requires a compatible renderer
build and gameplay testing; lowering the app’s minimum version alone is not a fix.

Before public distribution, complete component redistribution review for the
copied GameHub Wine build, Apple D3DMetal/GPTK and GDK threading delegate; retain
the exact corresponding source/build inputs and required license materials
for shipped Xodus/Wine derivatives. Source revision records and patches alone
are not a completed release source package. The local bundle’s inventory
records exactly which bytes were included. Minecraft and user credentials are
excluded from distribution.

Realms, Marketplace, end-to-end invites, sustained performance, repeated
shutdown/recovery and more account combinations remain beta validation work.
Controller navigation, self-update, full prefix rebuild and relocation are
not included. These boundaries also appear in the in-app news article.

## Original 0.6.0 validation on 2026-10-10

- Native Swift release compilation and strict/deep local signature verification
  passed. Home and the full first-beta article were inspected in the running UI;
  the single lower-right version label is visible and the old footers are gone.
- 178 Python regression tests: 169 passed, with nine remaining failures in
  Friends/DXMT tests from the previously confirmed baseline. The compatibility
  tests cover app-wide migration, both editions and profile types, exact-revision
  retry limits, unsupported interfaces, and archive independence. Run with
  `TMPDIR=/private/tmp artifacts/launcher-python/bin/python3 -m unittest discover -s tests`
  to use the authentication dependencies and canonical macOS temporary paths.
- A complete copy moved to a temporary app path containing spaces passed strict
  signature verification, every backend payload hash, and internal-symlink
  checks. All copied Mach-O files were audited; absolute non-system load
  paths and stale Homebrew/Apple build-machine search paths were removed.
- The moved app’s Python imported its authentication/WebSocket and native
  standard-library dependencies with a bundled-only developer-free PATH. Its
  local CA store loaded 188 certificates. Wine 11 and both hashed native game
  hosts ran from the relocated payload. An x64 probe loaded D3DMetal and all
  its native dependencies successfully.
- An isolated fresh Default prefix was prepared from a moved copy using the
  bundled Wine/GDK/WinRT components and the existing licensed game’s GameInput
  installer. Setup passed and the scratch wineserver was stopped. No account
  sign-in, actual game launch, or existing player-world changes were performed.
- Edition-specific video tests cover both save orders and missing Preview
  options. Picker tests cover filters, Unicode/spaces in host paths, Cancel,
  per-game directory lifetime and helper termination. The real macOS dialog
  opened in an isolated Wine probe; in-game skin application still needs a
  gameplay retest. The `NtQueryWnfStateData` log also occurs in previously
  confirmed successful sessions and is not used as proof of the skin failure.

Repeat relocation checks with
`python3 scripts/verify-native-beta.py artifacts/Blockintosh-Beta.app`.
Add `--setup-game /path/to/licensed/Minecraft` for the disposable GameInput/prefix
setup check. This verification helper requires Xcode and Rosetta on the build
Mac; these compiler tools are not app run-time dependencies. Logs for this run
are under ignored `artifacts/beta-*.log`.

### Runtime preparation and Repair in 0.6.1 (build 10)

The original beta could report a successful MSI installation while GameInput
landed under a literal `%SystemDrive%` directory rather than the prefix's
`drive_c/Program Files`. A tester recovered by copying that payload into the
correct directory. The original ZIP does not contain the misplaced tree; an
MSI run can create it relative to its working directory, including inside the
app backend. The `/etc/machine-id` warning also appears in successful runs.

Prepare and Repair now read the licensed game's MSI as an archive using olefile
and macOS libarchive. They validate the File/Component/Directory tables and
cabinet file sizes, then copy the x64/x86 GameInput tree into the canonical
prefix directory without executing MSI installation actions. The input service
DLL registers its COM interfaces and the input service registers from the
correct C: path. The x64 redist continues to be installed under both system32
import names.

Normal Prepare/Play reuses an existing GameInput installation, including a
manual copy. Repair takes the existing mandatory Minecraft-data backup, extracts
fresh files from the selected licensed game, restores damaged or missing runtime
files, and refreshes service registration. Extraction failure stops before any
installed GameInput files are changed. Worlds, packs and account selections are
preserved. No Microsoft GameInput binaries are added to the app payload.

The packaged Wine engine now lives under `runtime/wine` to shorten built-in
module paths during App Translocation. Minecraft's environment disables the
unused Mono/Gecko automatic installers. The relocation verifier uses a deep
path containing spaces and checks fresh setup, repeated setup and real repair
of damaged GameInput components with Minecraft-data backup verification.

0.6.1 validation on October 10, 2026:

- All 60 targeted tests passed: payload extraction, prefix setup, packaging,
  news history, profile backup/lifecycle and account handling.
- The licensed Release and Preview MSIs both extracted five matching GameInput
  payload files. The x64 redist is 895,376 bytes, matching the tester's payload.
- The signed build passed the deep relocation verifier with bundled Python,
  Wine, D3DMetal and both game hosts. Fresh setup succeeded; repeated setup kept
  the installed redist's inode and modification time.
- The real Repair command restored corrupt x64 redist/service files, a missing
  x86 redist, both system32 input aliases and the GDK DLL. A synthetic test world
  was unchanged and present in the verified pre-repair `.bomprofile` backup.
- The complete original 0.6.0 article is retained below the 0.6.1 notes.
  Gameplay and the tester's macOS 27.1 system were not exercised. The standalone
  GameInput object-release probe still hits the previously documented lifecycle
  failure; these checks establish preparation and repair, not gameplay behavior.

The distributable candidate is `artifacts/Blockintosh-0.6.1-beta.zip`, containing
`Blockintosh-Beta.app` version 0.6.1, build 13. Its source app is retained at
`artifacts/beta-0.6.1/Blockintosh-Beta.app`. Build, regression and relocation logs
are `artifacts/beta-061-clean-{build,regression-tests,verification}.log`.

Build picker modules with `python3 scripts/build-winrt.py`. For an interactive
WinRT-to-NSOpenPanel check, run
`python3 scripts/probe-native-file-picker.py --app artifacts/Blockintosh-Beta.app`.
Use `--cancel` to verify cancellation, or `--transport-only` to test the real
Wine API and file-reading path using a scripted host response without a dialog.
Add `--save` to exercise Minecraft's export ABI and verify Wine writes to the
selected host `.mcworld` file; `--save --existing` also checks that picking an
existing file does not truncate it before the caller writes. `--wine PATH`
selects an installed engine when testing from a checkout without a packaged
runtime. Probes use disposable prefixes and synthetic files, without starting
Minecraft or accessing accounts/player worlds.


## Editor and native save picker in 0.6.2

The source launcher now has a secondary icon button next to Play for **The
Editor**. It launches the selected Retail or Preview build using the same
profile, Store sign-in, Xbox preparation and runtime checks as Play. The
activation argument is `minecraft://creator/?Editor=true`, or
`minecraft-preview://creator/?Editor=true` for Preview, as documented by
[Microsoft](https://learn.microsoft.com/en-us/minecraft/creator/documents/bedrockeditor/editorinstallation).
Normal Play clears inherited Editor activation state.

Minecraft's export path activates the legacy
`Windows.Storage.Pickers.FileSavePicker`; Classic Skins uses the separate
WinAppSDK `Microsoft.Windows.Storage.Pickers.FileOpenPicker`. Both now route
to `blockintosh.pickers.dll`. The native helper uses `NSOpenPanel` for imports
and `NSSavePanel` for exports. The bridge carries extension filters, suggested
locations, commit button text, suggested save names and default extensions.
The save panel provides macOS overwrite confirmation. Cancel completes with
no selected file, and game exit terminates any owned panel.

A confirmed save creates a missing destination without truncating an existing
file. The save result implements the `IStorageFile`/`IStorageItem` path handoff
Minecraft consumes, and Minecraft writes the export after receiving the Wine
Z: path. Imports also register `Windows.Storage.StorageFile` in the isolated
picker DLL, implementing `GetFileFromPathAsync` and the file's Name and Path.
Unrelated StorageFile stream/copy/move operations return `E_NOTIMPL`.
Open and save pickers return completed async operations on the calling
apartment when the native panel closes. This avoids Wine's unsupported
cross-apartment continuation path, including when the user cancels.
While a native panel is open, the bridge dispatches Windows messages and
disables its owning game window as a modal picker does. It restores the
window before completing the operation. A queued `WM_QUIT` aborts the
picker and remains queued for the game to process.

The regression probe covers cancel → select → cancel → select on the same
picker, callback-time GetResults/Close, StorageFile conversion, Unicode paths
and missing files, plus queued message delivery while the owner is disabled
and restoration after selection/cancellation. `--quit` checks shutdown message
preservation. Add `--multi` for the multi-file result vector. Run
`python3 scripts/probe-native-file-picker.py --transport-only --sequence`;
add `--sta` to exercise a single-threaded caller.

Rebuild with `python3 scripts/build-winrt.py` and
`python3 scripts/build-native-app.py` to include these changes in a new app.
The 0.6.2 candidate includes these changes; the retained 0.6.1 archive above is historical.
Validation covers native panels and Wine read/write probes using synthetic
files, Unicode names, Cancel and preservation of existing file contents before
the caller writes. The completion regression passes for both single-threaded
and multithreaded callers, plus repeated multi-file picks. The previous DLL
fails the completion check; the bridge before the modal-loop fix also fails
the queued-message/owner-restoration regression. Editor launch has been
confirmed with the licensed 26.52 build; Editor content import still needs
validation. Skin file loading and application have been confirmed by the user,
including the model preview and main-menu avatar. The custom-skin tile refresh and normal completion without
leaving the editor still need in-game retesting after the modal-loop fix.

## 0.6.2-beta (build 15)

This candidate includes the current Editor/native picker changes above and
launcher-owned Discord Rich Presence using application `1558843816000360539`.
Presence follows launcher pages, installation, launch, Release/Preview gameplay,
detected local/Xbox game activity and The Editor. Settings provides immediate
global sharing controls; Offline profiles work independently of Xbox presence.
The local worker handles reconnects, bounded/coalesced updates and shutdown
cleanup without blocking gameplay. See [Discord setup](discord-presence.md)
for the application artwork keys and remaining live profile checks.

Build 15 uses the supplied `blockintosh_colin.icon` Icon Composer design for
the macOS application icon. The SVG artwork displayed inside the launcher
is unchanged. This candidate supersedes 0.6.2-beta build 14.

The app is built at `artifacts/beta-0.6.2-build15/Blockintosh-Beta.app`; the
shareable local archive is `artifacts/Blockintosh-0.6.2-beta-build15.zip`.
The adjacent `.release.txt` record identifies the status, exact ZIP SHA-256
and system requirements. This remains an ad-hoc signed local candidate with
the release boundary described above.

## 0.6.3-beta download progress and runtime preparation

Minecraft Release and Preview acquisition now reports byte progress through an
opt-in Xodus JSON stream (`BOM_XODUS_PROGRESS=1`). Ordinary interactive Xodus
commands retain their terminal bars. The launcher replaces Play with an animated
ring during installation and shows a linear bar, percentage and byte counts in
Builds. Download preparation, build verification and runtime preparation have
distinct states; success is reported only after both the completed-build check
and the selected profile’s runtime setup succeed. Activity and the
CLI console retain readable percentage/byte updates. Reduce Motion disables
ring rotation and progress interpolation.

Rebuild Xodus with `python3 scripts/build-xodus.py` before building the app to
include the byte progress emitter. The current source metadata is 0.6.3-beta,
build 17; the 0.6.2 candidate paths above are historical.

The Install Build action runs the existing setup-only runtime path immediately
after verifying the download, using that exact build, the selected profile’s
prefix, its runtime engine and graphics backend. WinRT, native GameInput and
required prefix components are prepared under the same operation lock as the
download. It does not launch Minecraft or perform Xbox gameplay preparation.
Existing valid runtime components are reused by the normal setup checks.

During setup the install indicator shows “Preparing runtime” and profile/launch
actions remain disabled. A setup failure preserves the downloaded build,
reports that runtime preparation failed and directs the user to retry
installation or use the existing Prepare runtime action in Settings. The
manual action remains available for another profile or a later retry.
