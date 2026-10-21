# Public release audit — October 20, 2026

Disposition: automated checks on this Mac support a test candidate, not an
unconditional public-release safety guarantee. Do not describe this work as
proving that Minecraft, mods, OS crashes or game-version conversions cannot
corrupt a world. No public release was published by this audit.

## Fixes included in the audit candidate

- Xodus checks extracted file presence and length before reusing cached package
  hashes. Missing/truncated assets are queued again, including the smooth-font
  archive that caused the exit-dialog white blocks. Encrypted executables retain
  their required 4 KiB block padding; the check accounts for this.
- A new offline `verify-install` command validates the extracted inventory
  without Keychain/sign-in. Downloads do not report success with incomplete
  assets. Service launches and direct launch scripts refuse incomplete installs
  before running the game. Repair is a repeat acquisition of the same build;
  it touches the installed game assets, not the separately stored worlds.
- Profile archives now include Release, Preview, legacy UWP and local-account
  data roots. Version 2 archives keep those roots separate. Existing version 1
  archives still import. Older launchers cannot read the new version 2 archives.
- Ordinary launches no longer force performance sampling and thread captures.
  Developers can still opt in explicitly through the diagnostic environment.
- The release verification script's undefined engine variable was fixed so
  the deeper relocated setup/repair checks can actually run.

## Evidence

- 382 Python regression tests pass, including unsafe archive rejection,
  backup failure preventing runtime repair, restore publication rollback,
  account isolation, separate edition/account save round trips, incomplete
  inventory rejection and an injected reset failure retaining save bytes in
  the reported recovery staging directory.
- 8 Xodus CLI tests pass, including missing/truncated extraction recovery and
  encrypted executable padding.
- Both new checksum-pinned patches apply sequentially to their prerequisite
  source and reproduce the tested source exactly. Source preparation succeeds.
- The current licensed game installation passes offline inventory verification:
  12,177 files, zero missing or size-mismatched files.
- The real mcSoda profile lifecycle test passes with six fixture content files
  across Release, Preview and legacy roots: archive/restore, fresh setup after
  restore, damaged GameInput/GDK repair, unchanged save bytes, valid repair
  backup, removal/recovery, and restored Offline account selection.
- A self-contained candidate is built at
  `artifacts/Blockintosh-Release-Audit.app`. Bundling verifies pinned mcSoda input
  hashes/tree, relocates dependencies, signs the app and records payload hashes.
- The original smooth font archive was restored and parsed (355 entries), its
  Latin PNG checksums verified, and the owner confirmed readable exit text after
  restart. This is a live visual check of that defect, not every font/language.

The complete relocated candidate verification passed: signature and payload
hashes, internal dependency links, bundled Python/TLS imports, both native game
hosts, offline inventory acceptance/rejection, fresh and repeated setup,
Windows user/temp paths, D3D11 feature-level probe, real GDK/GameInput repair
and repair backup preserving the fixture world, both registry views, D3DMetal
backbuffer resizing, and HiDPI off/on/off dimensions. No sign-in or Minecraft
gameplay was performed by this check.

## Limits and outstanding public acceptance

The integration worlds are byte fixtures, not live LevelDB worlds opened and
saved by Minecraft. A copied real world still needs repeated load/save/quit/
reopen checks, followed by restore and in-game load of its backup. Test each
supported Release/Preview/game-version transition separately; a backup does
not establish that a downgrade is safe. Do not use original user saves for
those acceptance experiments.

Run a fresh-account install/download/sign-in/play/update/uninstall/reinstall
flow on another clean Mac for each advertised macOS/renderer combination.
The relocated tests reduce dependence on the developer checkout but are not
a substitute for another machine or for Gatekeeper/notarization testing.
DXMT remains experimental and does not support this game's Vibrant Visuals
path. Renderer probes do not establish sustained gameplay, controller/input
latency, multiplayer/Realms, sleep/resume or all resource-pack compatibility.

The offline preflight verifies presence and size, not same-length bit rot or
all game-content semantics. Runtime packaging checks SHA-256 hashes; archive
backups validate paths and ZIP CRCs. None guarantees recovery from physical
disk failure, all power-loss timing or Minecraft/mod bugs. Profile archives
remain the explicit user-facing backup feature; this audit does not add a
per-launch automatic world-backup policy.

## Reproduction

```
TMPDIR=/private/tmp artifacts/launcher-python/bin/python3 -B -m unittest discover -s tests
/Users/kyle/.cargo/bin/cargo +nightly test --offline --release --manifest-path upstream/xodus/Cargo.toml -p xodus-cli
artifacts/launcher-python/bin/python3 -B scripts/check-profile-lifecycle.py --game-dir artifacts/games/release/latest
upstream/xodus/target/release/xodus-cli verify-install artifacts/games/release/latest
python3 scripts/build-native-app.py --output artifacts/Blockintosh-Release-Audit.app
artifacts/launcher-python/bin/python3 -B scripts/verify-native-beta.py artifacts/Blockintosh-Release-Audit.app --setup-game artifacts/games/release/latest
```

Close Minecraft before the lifecycle checks. Their profiles and fixture saves
live in temporary isolated storage, and they perform no game launch or sign-in.
