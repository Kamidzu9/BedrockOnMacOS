# 0.6.6 beta build 72 release preparation

Prepared November 4, 2026 (America/New_York). `release.json` owns version 0.6.6,
beta channel, build 72. This record supersedes the earlier build 70 checklist.
The public release package is prepared locally; publishing the release and
updater feed remains separate.

## Included

- Command editing shortcuts and Wine clipboard integration.
- Permanent managed-profile deletion, archive alternative and recovery.
- Xodus download concurrency (1–16, default 8) and Store product IDs/bundle-child
  selection. No aria2 integration or measured download-speed claim.
- Matched MetalSharp 5.0 FEX runtime, native hosts, optional spatial MetalFX.
- VKD3D RTX/DLSS disabled in UI, service and final handoff, including stale
  preferences and inherited feature variables. Visible help and tooltips explain
  the Bedrock limitation. Mullion retains its experimental feature preferences.
- Bundled Vulkan driver pin and upstream compilation-deadlock settings retained.

## Development evidence already collected

These checks predate the final build 72 restrictions; they were not rerun.

- Python suite: 488 checks passed using the app's Python 3.13.16 outside the
  sandbox. A later dependency-audit test was added without a subsequent full run.
- Native Command shortcut probe: 136 checks passed. Real Win32 clipboard API
  fixtures passed Mac→Wine and Wine→Mac Unicode/multiline transfer on both
  x64 Wine and FEX. Full Minecraft Release/Preview shortcut matrices remain open.
- Xodus rebuilt from the pinned source and patches. Rust unit coverage passed;
  the live catalogue check resolved the known bundle to Minecraft for Windows.
- A directly owned account completed a fresh licensed download; offline inventory
  verified 12,898 files. Retries at 1/4/16 transfers passed. A credential-free
  fixture failed explicitly without publishing a game. Bundle ownership was not
  available on this Mac; the owner assigned that acceptance check to the community.
- Disposable profile lifecycle checks passed on both runtimes, including delete,
  archive/recovery, setup/repair and preservation of shared fixtures. Native UI
  archive/recovery and delete confirmation were inspected in an isolated app.
- The owner confirmed RTX as a VKD3D world-loading trigger and requested the
  final RTX/DLSS restrictions. This is user acceptance evidence, not a claim
  that every renderer, world or optional feature has passed gameplay testing.

Development evidence resides in ignored `artifacts/release-066/`. Do not
publish raw acquisition/account logs or player data.

## Final preparation scope

Compile the native launcher and helper, assemble the normal production-identity
app with pinned inputs and the production Sparkle feed/key, verify signatures
and build-time payload requirements, then create the release ZIP, SHA-256,
Ed25519 signature, release notes and a prepared appcast retaining public history.
The release record alongside the ZIP records the actual preparation results.

The owner requested skipping tests. No final regression suite, relocation
execution, Minecraft launch, update installation, clean-Mac/Gatekeeper check or
new licensing test is part of build 72 preparation. Builds use existing local
ad-hoc signing; Developer ID signing/notarization remains unavailable in this
workflow. Community beta coverage remains necessary for bundle ownership,
Release/Preview clipboard behavior, downloads under failure conditions and the
advertised macOS/renderer combinations.
