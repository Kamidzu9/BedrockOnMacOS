# 0.6.8 beta build 82 release validation

Prepared 2026-11-18 from `f7ff759`, including the existing build-deletion and
DLL-injection changes. Release notes remain editable in
`docs/build82-release-notes.md`; the bundled launcher article matches them.

## Inputs and packaging

- Both Wine 4.0 archives were downloaded from `aaf2tbz/blockintosh-wine` v4.0
  and matched its published SHA256SUMS and GitHub asset digests.
  ARM64: `9e00b4c05075fde1ca77e81d5e5f93267d9d57f98990c470d47c991be6bd18b7`.
  x86_64: `05c88e7de33e822044dc1643123f4862208efdb2df448431fffd5a1905cb3b80`.
- The runtime records, core/driver/IME hashes, source commits and vendor
  converter hashes are pinned in `sources.lock.json` for both architectures.
- Fresh optimized Swift build using Xcode 27.1's complete toolchain and SDK.
  The command-line-only SDK lacks the SwiftUI State macro plugin.
- A freshly compiled DLL-injection helper is included in the production
  products, their provenance record, and the packaged backend.
- The final ZIP excludes Finder metadata and Python bytecode. The candidate
  was compared with all 7,168 archive files/symlinks and regular-file modes
  after test-generated caches were quarantined from the build candidate.
- The runtime bundles and all four matching game hosts retain their original
  signatures and FEX provisioning profiles. No Wine binary was edited or
  re-signed. The two unused FEX core/driver build paths are accepted only for
  the exact pinned files, when the directory is absent and every non-system
  dependency resolves inside the runtime through earlier loader-relative paths.

## Checks

- All 623 Python regression tests passed. Renderer installation tests now
  isolate their fixtures even when a development runtime bundles GPTK.
- The packaged app passed deep signature verification, complete backend hash
  verification, internal-link and native dependency/minimum-OS checks after
  relocation to a long path containing spaces.
- Bundled Python/TLS/dependencies, all four game-host preflights, Discord worker
  startup/shutdown, and frame-pacing/native-picker bootstrap checks passed.
- Existing-profile/account discovery and legacy-prefix preservation passed
  using synthetic accounts; real player data was not migrated or modified.
- Fresh signed FEX and Rosetta Wine 4.0 prefixes initialized successfully.
  The launcher completed fresh GameInput and prefix setup from the existing
  licensed Minecraft 1.26.60.5 installation at the normal candidate path.
- Direct3D 12 probes through the final packaged hosts created a feature-level
  12_1 device on FEX/VKD3D, FEX/Mullion, Rosetta/Mullion, GPTK 3 and GPTK 4.
  These are device/loader smoke tests, not gameplay or performance claims.

## Limits and release state

The optional fresh-prefix setup check at an exceptionally long runtime path
fails in Wine with exit 53 / `could not load kernel32.dll`. The same isolated
test against the shipped Wine 3.0 reproduces the failure at the same path
length; this is not introduced by Wine 4.0. Normal-path setup succeeds.

Minecraft gameplay, controllers and the input-method fix were not manually
retested for this candidate.

## Signed update artifacts

The full ZIP and direct deltas from published builds 81, 80, 79.5, 73 and 72
use the existing Sparkle Ed25519 identity. Each baseline ZIP matches GitHub's
published SHA-256 digest. Every delta is applied to its exact published source;
the resulting app must match the candidate and pass deep signature verification.
Each signature is independently verified against its source app's public key.

Uploaded ZIP/deltas are downloaded back and their hashes, lengths and signatures
checked before publication. The appcast preserves every older item and adds the
five delta enclosures to build 82. Modified installed copies retain Sparkle's
full-download fallback; they are not used to construct public delta baselines.

Logs, signing records and the candidate are under `artifacts/release-0682/`.
