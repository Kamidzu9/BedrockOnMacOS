# Blockintosh 0.6.0-beta preparation

`release.json` owns the app version, build number and release channel. The
lower-right rail displays `VERSION-CHANNEL`; the B / M mark and duplicate
page footers are removed. The home screen’s Blockintosh article is the first
beta’s feature overview and support boundary, authored in `news/launcher.json`.

## Build

```sh
python3 scripts/build-native-app.py
```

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

## Validation on 2026-10-10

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

Build picker modules with `python3 scripts/build-winrt.py`. For an interactive
WinRT-to-NSOpenPanel check, run
`python3 scripts/probe-native-file-picker.py --app artifacts/Blockintosh-Beta.app`.
Use `--cancel` to verify cancellation, or `--transport-only` to test the real
Wine API and file-reading path using a scripted host response without a dialog.
