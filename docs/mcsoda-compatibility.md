# mcSoda compatibility — 0.6.5 build 46

This candidate moves from the local v0.1.2/fs4 recipe pin to koels’ upstream
commit `2e65fdd4d801f6df18b96966db5cd93d4f6782b7`, with Valve Wine base
`7fc704ef49c50e9702c9983a5250d5738697bb04`. Upstream patches 0009–0012 are
byte-for-byte identical to this repository’s local copies, covering the
fullscreen mask, fullscreen controls/menu bar, native host icon, and raw
button/wheel separation. They are applied once through the upstream series.

| Component | Compatibility target |
| --- | --- |
| Native launcher | macOS 15.0+, Apple silicon |
| mcSoda Wine and compiled libraries | x86_64 under Rosetta; macOS 15.4+ |
| GPTK 3 gameplay | macOS 15.4+; optional complete renderer pair |
| GPTK 4 beta 3 gameplay | macOS 26.4+; Metal 3 fallback remains the default on macOS 27 |
| Existing profiles and saves | Same `gamehub-x64` storage identity and player-data paths |
| ARM64EC/FEX and 32-bit applications | Not supplied by this runtime update |

## Source and build checks

The validation host is an Apple M1 Mac running macOS 27.0.1. These results do not demonstrate that
the candidate runs on macOS 15.4 or 26.4.

- All 358 Python regression tests pass.
- The native Swift launcher and complete Wine runtime compile successfully.
- All 61 native files in the installed engine declare macOS 15.4 or older.
  Packaging lowered zero deployment declarations; the installed tree matches
  the pinned complete-tree hash.
- Built ntdll, macOS window driver and wineserver declare macOS 15.4 and import
  neither `_pipe2` nor `_dup3`, the newer APIs implicated in the earlier loader failure.
- Fullscreen mask probe: 24 layouts, zero mismatched samples; the original-code
  control reproduces 126,114 mismatched samples.
- Fullscreen controls probe: 75 checks, zero failures on both arm64 and x86_64;
  the original-code control fails 36 checks per architecture.
- Raw input probe: 10,217 checks, zero failures on both architectures; the
  original-code control fails 10,078 checks per architecture.

- GPTK 4 beta 3 and GPTK 3 both create D3D11 and D3D12 devices; D3D12
  feature level 12_1 and Bedrock’s root-CBV indirect signature pass on each.
  GPTK 4 uses the default Metal 3 compatibility path for this host.
- The native GDK threading delegate and deterministic missing-certificate
  handling probes pass with the rebuilt core.
- A D3D11 swapchain presentation probe measures 30.00 and 119.98 FPS for
  requested caps of 30 and 120. These are presentation checks, not Minecraft FPS.
- The self-contained app builds and its bundled Python SQLite/decimal checks
  pass. Private macOS 15 SQLite 3.54.1 and mpdecimal 4.0.1 bottles avoid
  newer-OS libraries exposed by the build machine’s Homebrew paths.

The relocated self-contained app passes all checks in
`scripts/verify-native-beta.py`, using a disposable profile and the locally
licensed release GameInput installer:

- Deep-path relocation, signatures, payload hashes, internal links, native
  dependency minimums, and private Python imports/SQLite/decimal behavior.
- Both Release and Preview native game hosts match and load the new Wine core;
  both pass the GDK ABI probe. ARM Xodus/Python bootstrap and saved pacing load
  without contaminating the native file picker environment.
- Fresh GameInput setup, repeat-setup reuse, Windows profile/Known Folder/temp
  paths after restart, repair of deliberately damaged GDK/GameInput files,
  preservation and backup of an isolated fixture world, and both registry views.
- D3D11/D3D12 feature-level checks through the relocated renderer. D3DMetal’s
  native view follows four backbuffer sizes with HiDPI off and on.
- HiDPI off/on/off restores display dimensions:
  1440×900 → 2880×1800 → 1440×900.

No blocker was found in these automated checks. No Minecraft sign-in or game
launch was performed. This is a local test candidate.

## Artifacts and evidence

- App: `artifacts/beta-0.6.5-build46/Blockintosh-Beta.app`.
- ZIP: `artifacts/Blockintosh-0.6.5-beta-build46.zip` (with adjacent SHA-256 file).
- Runtime archive: `artifacts/mcsoda-2e65fdd4d801.tar.xz`;
  SHA-256 `8b25f5c8aabffd5fbb629d88898a48bcd2697cfc92a36e655d93c2f2232f221d`.
- Regression log: `artifacts/mcsoda-latest-tests.log`.
- Relocated-app log: `artifacts/mcsoda-latest-verification.log`.
- Renderer results: `artifacts/mcsoda-latest-graphics/summary.json`.
- Pacing results: `artifacts/mcsoda-latest-pacing/summary.json`.
- Native audit: `artifacts/mcsoda-latest-runtime-audit.json`.
- GDK probe results: `artifacts/mcsoda-latest-extra-probes.log`.

Recheck a prepared candidate with:

```sh
artifacts/launcher-python/bin/python3 scripts/verify-native-beta.py \
  artifacts/beta-0.6.5-build46/Blockintosh-Beta.app \
  --setup-game artifacts/games/release/latest
```


## Remaining validation

Rapid clicking during Minecraft gameplay, sustained performance, and the
separately reported pointer/menu alignment issue still need tester validation.
Mixed-scale external-display gameplay and monitor reconnection also remain
unverified. The earlier report that selecting a 60 FPS cap may not persist in
the launcher UI is still unconfirmed; the applied-setting presentation probes
do not test that UI persistence path. Source-derived input and fullscreen probes do not establish those
real-game results. Xbox sign-in, multiplayer and Realms have not been retested
on this build. Historical owner confirmations apply to their earlier builds.

No public mcSoda asset exists for these commits. The local source archive and
its checksum record are the install inputs; the packaged app carries the
complete runtime. Recipe/base commits, patches, patched source tree and binary
tree are recorded, but this is not a bit-reproducible build claim.
