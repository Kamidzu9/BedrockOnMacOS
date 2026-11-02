# Private FEX graphics update — builds 62–64

The test candidate updates VKD3D-Proton macOS to 4.9 and Mullion to
`d0745fb0bc817802e0c6dbad989dc6b9a3a58365` on `aaf2tbz/mullion`'s
`metalsharp-2.1` branch. MetalSharp Wine's latest packaged release remains 4.0.
Its FEX, Wine Windows modules, native core and original Blockintosh
window/input/relaunch patches are preserved. Build 64 adds automatic input
scaling to the driver and rebuilds Mullion's presenter/native bridge. This is
a local graphics integration, not Wine 5.0.

Upstream inputs:

- https://github.com/aaf2tbz/mullion/tree/d0745fb0bc817802e0c6dbad989dc6b9a3a58365
- https://github.com/metalsharp/VKD3D-Proton-MacOS/releases/tag/v4.9
- https://github.com/metalsharp/MetalSharp-Wine/releases/tag/v4.0

DXVK-MacOS's separate release is excluded. VKD3D's own matched DXGI/DXVK DLLs
remain part of the VKD3D lane. DLSS/NGX is not enabled. The launcher's separate
spatial MetalFX setting configures Mullion's swapchain; VKD3D retains a pending
configuration stub. See [runtime selection](runtime-selection.md).

## Mullion build

Use a full, clean checkout at the commit above, with its exact DirectX header
submodule (`9df86f2341616ef1888ae59919feaa6d4fad693d`). NVAPI/NGX are disabled
for this Bedrock build, as in the previous payload; no NVAPI submodule is needed.
The source, generated version header and both sides of the renderer match.

Build tools used locally: llvm-mingw 20261020 ucrt universal, LLVM 15.0.7 ARM64,
Meson 1.11.2, Ninja 1.13.2 and Xcode on the external SSD, with its separately
downloaded Metal toolchain. The `llvm15-static` prefix contains LLVM's headers
and only `libLLVM*.a` in `lib/`; keeping the compiler distribution's libc++ and
libunwind out of this search directory avoids importing build-tool dylibs.

With those tools on PATH and DEVELOPER_DIR pointing at Xcode:

```sh
python3 -m mesonbuild.mesonmain setup artifacts/mullion-build-arm64x artifacts/mullion-build-source \
  --cross-file artifacts/mullion-build-source/build-arm64ec.txt \
  --native-file artifacts/metalsharp-update-20261102/mullion-native.ini \
  --buildtype release \
  -Dnative_llvm_path="$PWD/artifacts/metalsharp-update-20261102/llvm15-static" \
  -Dwine_install_path="$PWD/artifacts/runtime/engines/metalsharp-wine-4.0-arm64-blockintosh2"
ninja -C artifacts/mullion-build-arm64x -j6
python3 scripts/update-metalsharp-graphics.py
```

The native file selects `/usr/bin/clang` and `/usr/bin/clang++` with `-arch arm64`
for compilation and linking. Mullion supplies its own deployment target 15.0.
Its ARM64X PE DLLs are compiled with `-marm64x` by the upstream cross file.
The assembly script verifies the clean source commit, release archive hashes,
and original patched Wine hashes, then creates a separate `blockintosh3` tree.
It copies both matched winemetal modules, adjusts the relative Vulkan manifest,
preserves upstream licenses, signs the new Unix modules, and records output
hashes. `sources.lock.json` pins those hashes; the launcher verifies them.

The recipe intentionally requires a fresh output directory and preserves the
previous runtime. The first integration remains reproducible with
`build-metalsharp-integration.py`, followed by this graphics assembly step.

## Packaging and validation

The private app is built with `build-native-app.py --test-base-app` using the
external-storage candidate as the base. Current scripts, native UI, patches,
lockfile and notices are overlaid, and all four game hosts are rebuilt against
the runtime they actually ship. Only the new FEX tree is bundled. The updater
has no feed configured, and no release is published.

Test logs and GPU reports are under `artifacts/metalsharp-update-20261102/`.
The original build-62 probes labelled VKD3D actually loaded Mullion: the
updated native DLLs were rejected by Wine's builtin search. Their successful
readbacks do not establish VKD3D behavior. The selection fix explicitly stages
the matched native DLLs, prohibits builtin fallback and supplies
`VKD3D_CONFIG=force_raw_va_cbv`. The corrected host probe identifies VKD3D's
loaded PE images and passes direct/indirect root-CBV pixel readback; evidence
is in `artifacts/vkd3d-selection-fixed/`.

Repeat-launch tests now also compare loaded D3D12/DXGI image sizes with the
pinned renderer so a successful Mullion fallback cannot pass as VKD3D. They
exercise direct and child-process launches with native app identity and a
controlled 30 FPS limit. These synthetic tests do not establish that Mullion's
previous Bedrock panorama/world corruption is fixed; it needs a gameplay
comparison using this candidate. Game Mode activation still requires native
fullscreen and a user observation.

Build 63's generated 2× Mullion config was also loaded by a real hosted D3D12
swapchain and invoked the MetalFX spatial scaler; see
`artifacts/mullion-metalfx-2x-regression/`. The small probe uses equal window
and source dimensions, so its scaler log reports equal input/output sizes;
this verifies configuration and presentation, not a performance gain.

## Automatic MetalFX input resolution — build 64

The paired `blockintosh4` driver reports native backing dimensions divided by
the selected factor to Windows window/monitor/input APIs. The game therefore
allocates smaller render targets automatically. Mullion restores native output
dimensions. Its presenter reads the current Wine window placement during
resize instead of asynchronously updated Cocoa layer bounds. This avoids
retaining the previous output size or applying the factor twice. HiDPI's
separate preference is retained and resumes when MetalFX is Off.

After constructing the clean `blockintosh3` base above, apply
`patches/metalsharp/0003-automatic-metalfx-input-scale.patch` to the existing
host-patched Wine source, and
`patches/mullion/0001-automatic-metalfx-output-scale.patch` to the clean Mullion
source. With the same native compiler, cross compiler, Meson and Ninja on
PATH (and Meson's Python package on PYTHONPATH if installed separately), run:

```sh
python3 scripts/build-metalfx-input-runtime.py
```

The recipe reconstructs the approved source edits, checks the base binaries,
builds the native Wine driver and matched Mullion modules, signs the native
modules, and creates a separate runtime. It runs Meson's builtin postprocessing
targets and checks the Wine builtin signature before packaging each PE DLL.
Its patch and module hashes are
recorded in `sources.lock.json`. Tests under
`artifacts/metalfx-automatic-input-final/` check actual input/output dimensions,
resizing and cursor round-trips for the selected factors. They do not measure
Minecraft performance or establish gameplay quality.
The active-scale probes also require GDI device dimensions to match screen
metrics, preventing the factor from being applied twice to resolution queries.
