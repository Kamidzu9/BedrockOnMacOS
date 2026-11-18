# Blockintosh Wine 4.0 (local, unsigned) on MetalSharp Wine 7.0

Historical local-build notes below. Superseded on 2026-11-18 by the signed
Blockintosh Wine v4.0 release, based on MetalSharp Wine **8.0**, now pinned for
Blockintosh 0.6.8 build 82. It includes Mullion alpha 4, VKD3D-Proton-MacOS 6.0
and matching signed FEX/Rosetta game hosts. Do not package the `4.0-local` builds.

Status, 2026-11-17: built locally and smoke-tested. **Not** a release, and not
wired into the launcher; `sources.lock.json` and `launcher_metalsharp.py` still pin
Blockintosh Wine 3.0. A signed rebuild needs the Developer ID and the FEX
provisioning profile, which this Mac doesn't have.

## What changed upstream

| | 3.0 (shipped) | 4.0-local |
|---|---|---|
| MetalSharp Wine | 6.0 | 7.0 (tag `7b78ed7f`) |
| arm64 Wine 11.20 source | `702b230e` | `dd1f6c2f` |
| x86_64 Wine 11.17 source | `5d534bac` | `d678dc3e` |
| FEX | `f7e653de` | `b1462efc` |
| Mullion | `5b9d0fd7` | `39d1e4a4` (7.0's own; it includes both Blockintosh fixes: `METALSHARP_DLSS_SCALE` 25867371 and the WDDM driver version for RTX 775e3885) |
| VKD3D-Proton-MacOS | 5.4 | 5.4 (6.0 is out; a separate bump through `update-graphics.py`, which needs Mullion build trees) |

blockintosh-wine `main` (including the imm32 `ImmDisableLegacyIME` fix for keys
arriving as VK 229) applies cleanly: `patches/wine.patch` to `dd1f6c2f` and
`patches/wine-x86_64.patch` to `d678dc3e`.

## How it was built

The work tree is `artifacts/bw-build` (ignored):

- `downloads/`: `metalsharp-wine-7.0-arm64.tar.xz`, `MetalSharp-Wine-7.0-x86_64.zip`
  (both match the release `SHA256SUMS`), and llvm-mingw `20261020-ucrt-macos-universal`.
- `src/wine-7.0`, `src/wine-x86_64-7.0`: shallow checkouts with the patches applied and
  `BLOCKINTOSH_VERSION` = `4.0-local`.
- `build/…`: configured as MetalSharp's `scripts/env.sh` / `docs/X86_64.md` describe,
  plus `--without-x --without-wayland --without-freetype`. Only `dlls/ntdll/ntdll.so`,
  `dlls/winemac.drv/winemac.so` and `dlls/imm32/<arch>-windows/imm32.dll` are built.
  The undefined symbols and linked libraries match 7.0's own modules, except for the
  symbols the Blockintosh patches add.
- `blockintosh-wine/`: a copy of the repo whose `scripts/build-blockintosh-wine.py` is
  updated for 7.0 (pins, archive SHA-256s, paths, `VERSION = '4.0'`, and 7.0's
  `share/wine/mono` removed on x86_64). `git diff` there shows the change.
- `dist/Blockintosh Wine.app` (1.35 GB), `dist/Blockintosh Wine x86_64.app` (1.17 GB):
  `build-blockintosh-wine.py --arch … --identity -`.

**Configure gotcha:** autoconf word-splits `CONFIG_SITE`, so MetalSharp's
`config.site` is silently skipped when its path contains a space (this checkout is
on "SANDISK SSD"). `pipe2` (macOS 27+) then gets linked in and breaks macOS 15–26.
Copy `config.site` to a path without spaces. Check for `loading site script` in the
configure log and `/* #undef HAVE_PIPE2 */` in `include/config.h`.

## Results

- x86_64 (Rosetta): `wine-11.17 (Blockintosh Wine 4.0-local)`. A fresh prefix boots,
  and the DLL-injection helper loads a probe DLL into a stand-in `Minecraft.Windows.exe`.
- arm64 (FEX): `wine-11.20 (Blockintosh Wine 4.0-local)`. 64-bit x86 programs run, and
  injection works. Without the cross-architecture entitlement, 32-bit x86 fails
  (`Assertion failed: (!status), function virtual_alloc_first_teb`), and the prefix gets
  no `syswow64` (signed 3.0: 862 files). The FEX game hosts need the same 4K-page
  entitlement, so this build can't stand in for a release.
- Minecraft itself was not launched on either 4.0 runtime.

## To make the release

On the Mac with the identity and `MetalSharp_Wine.provisionprofile`:

1. Rerun `build-blockintosh-wine.py --arch arm64` and `--arch x86_64` from the updated
   script, with the default identity and profile.
2. Rebuild the game hosts against the installed runtime (`scripts/build-game-host.py`)
   and sign them as for 3.0.
3. Zip them, write `SHA256SUMS`, and publish v4.0.
4. Here: bump `launcher_metalsharp.VERSION` / `ARCHIVE` / `SHA256` / `URL`, the four
   `sources.lock.json` keys (`blockintosh_wine_release*`, `metalsharp_blockintosh*`), and
   the "Blockintosh Wine 3.0" labels (Activity, `docs/`). Then test Minecraft on FEX
   (VKD3D, Mullion) and Rosetta (GPTK 3/4, Mullion). That includes window, mouse and
   fullscreen behaviour, because 7.0's WebView2 changes touch the same `winemac.drv`
   files as Blockintosh's patches.
