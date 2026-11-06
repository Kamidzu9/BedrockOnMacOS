# 0.6.6 beta build 72 release readiness

Prepared November 5, 2026 (America/New_York). `release.json` owns version
0.6.6, beta channel, build 72. The last public Sparkle release was build 57.
The final local acceptance checks described below have passed.

## Included

- Merged PR #2 (`a3e121b`), including Blockintosh Wine 1.0 for FEX and
  experimental RTX/DLSS on VKD3D and Mullion. The source remains private.
- Mac editing shortcuts, profile deletion/archive recovery, simultaneous
  downloads and Microsoft Store product choices.
- A snapshot of the actual desktop-background window, including third-party
  wallpaper renderers. Normal app windows, desktop icons and cursor are excluded.
  Snapshots remain in memory; Screen Recording permission is explained before
  requesting it, and Settings offers a plain background and access control.
- Wallpaper refreshes on display, Space and appearance changes, with periodic
  still snapshots for dynamic wallpapers. Capture failures use a neutral surface.
- Packaging accepts the runtime installer's signed-app layout, preserves both
  entitled FEX game hosts and retains their internal relative runtime links.
  Relocation verification recognizes the pinned Apple shader converter through that layout without weakening its digest checks.

## Checks performed for this release

- 491 Python regression tests passed, including runtime app staging,
  preservation/rejection of entitled FEX hosts and the pinned-converter audit.
  The suite uses canonical temporary paths and runs outside the sandbox for
  its local Discord IPC socket fixture.
- Native wallpaper checks passed: dedicated wallpaper-layer selection,
  third-party providers, display filtering, contrast, permission denial, capture
  failure, appearance refresh, polling throttle and stale snapshot cancellation.
- A live wallpaper-only snapshot succeeded at 1920×1080 on this Mac with
  WallpaperMachine. No captured wallpaper image is bundled with the release.
- Production native compilation, backend assembly, payload requirements and
  strict deep signature verification passed. The app retains its production
  identity, existing Sparkle public key and production feed URL.
- Relocated package checks passed: signatures, payload hashes, internal links,
  native dependency audit, Python/TLS, Discord worker startup/shutdown, Rosetta
  renderer loading, game hosts and saved-pacing/bootstrap helpers.
- Disposable real-Wine FEX profile checks passed: archive/restore, setup after
  restore, corrupt runtime repair, world-data preservation, backup CRC,
  remove/recover, permanent deletion and preservation of unrelated shared data.

## Real-game and updater acceptance

Microsoft Store sign-in was refreshed and licensed staging succeeded. The
real-game smoke test then found that packaging rebuilt the entitled FEX game
hosts with ad-hoc signatures. Packaging now preserves the signed release hosts
and their relative runtime layout. The rebuilt package has loaded a new Survival
world using FEX/VKD3D. Movement, inventory, typing, Command-A and Command-V were
verified in that disposable profile. Save/quit returned to the menu; native quit
returned exit status 0 and Xodus released its RAM disk. The isolated Sparkle
installation check passed from an isolated build 55 copy to build 72: the
JSON changelog rendered, the signed archive downloaded and verified, the app
replaced itself and relaunched, the home screen loaded without backend errors,
and an external-to-the-app test-data sentinel retained its hash. Both test
copies retained the production executables’ native instruction bytes; only
test identity, feed and isolated data settings differed. The first test used
player storage on the external SSD and hit a macOS access denial after
relaunch; the repeat used internal temporary storage and passed.
The final production archive must be signed with the existing Sparkle key and
independently checked against the public key in installed build 55 before the
public feed changes. Public release history through build 57 is retained.

No Developer ID signing/notarization or clean-Mac Gatekeeper acceptance is claimed.
Builds continue to use the existing ad-hoc launcher signature and preserved signed
runtime app. Full hardware/OS, renderer, Release/Preview, Realms, Marketplace and
bundle-owned licensing coverage remains broader beta acceptance work.

Ignored evidence is in `artifacts/release-066/`. Never publish raw account,
acquisition or player-data logs. Public notes are in `news/launcher.json` and
`docs/build72-release-notes.md`; final archive/signature details belong in the
release record beside the ZIP. That record tracks final publication status and
asset details separately from this preparation document.
