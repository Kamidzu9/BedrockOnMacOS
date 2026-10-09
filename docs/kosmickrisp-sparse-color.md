# KosmicKrisp private sparse color images

The newer [ABI-144 filtered sampling package](kosmickrisp-sparse-reduction.md)
extends this preserved baseline and reruns all color/image tests plus the full
rendering regression against its new driver. Continue development from that
package; the evidence below belongs to ABI-112.

The separate ABI-112 build extends the accepted
[R32_UINT image backend](kosmickrisp-sparse-image.md) to 20 color formats with
32-bit texels. It uses Mesa's existing `nir_format_pack_rgba` and
`nir_format_unpack_rgba` helpers for shader stores and loads, and
`util_format_pack_rgba` for clears. Layout metadata carries the pipe format and
integer/float interpretation; component swizzle ONE now uses the correct numeric
representation. The tiled layout and queue-binding implementation are unchanged.

The tested formats are R32 UINT/SINT/SFLOAT; RG16 UINT/SINT/UNORM/SNORM/SFLOAT;
RGBA8 UINT/SINT/UNORM/SNORM/SRGB; BGRA8 UNORM/SRGB; RGB10A2 UNORM/UINT;
BGR10A2 UNORM; R11G11B10 UFLOAT; and RGB9E5 UFLOAT. These all fit the existing
128 by 128 texel, 64 KiB tile layout. Image views retain the creation format;
mutable-format reinterpretation is not implemented. Sampling remains nearest.
Public sparse features and queue flags remain false.

## Evidence

The universal ARM64/x86_64 driver passes 240 color GPU readbacks: all 20 formats,
three phases, two experimental flag combinations and both architectures. Each
phase compares sparse fetch and nearest point sampling against ordinary native
Metal textures through Vulkan. All 84,625,920 comparison flags match. Tests cover
both array layers, nine mip levels, physical aliases, a missing tile and edge
tiles. The first phase uses varying physical texels; the second compares clears;
the third compares unformatted shader stores, including discarded missing-page
writes and reads through a physical alias. The alias region avoids concurrent
writes to the same physical texel. The test enables the driver's existing
storage-image-write-without-format feature.

Integer comparisons are exact. Other float comparisons use a relative or
absolute tolerance of 0.000002. sRGB RGB comparisons require the same nearest
8-bit sRGB re-encoding; alpha retains the absolute tolerance of 0.000002. An
initial overly strict sRGB comparison found M1's native decoding approximation:
at encoded value 56, software returned 0.0395462401, the standard formula gives
0.0395462353, and native Metal returned 0.0395604409. The diagnostic is preserved
under `kosmickrisp-sparse-color-srgb-diagnostic`. The software transfer calculation
agrees with the [Khronos data-format transfer function](https://registry.khronos.org/DataFormat/specs/1.4/dataformat.1.4.html);
the round-trip comparison checks the representable encoded color rather than
claiming bit-identical native float decoding.

The same driver passes the original image matrix: 236 GPU readbacks, 136 scenario
groups, two default-off rejections and 134,448,808 checked values. These cover
all 25 U/V address-mode combinations at two levels, subset views and swizzles,
R32_UINT stores/atomics, transfers, isolated tail clears and delayed cross-queue
remap/unmap. The aggregate auditor verifies all 476 native GPU cases, source and
test hashes, patch application, signatures and Wine component hashes.

Wine passes direct/ExecuteIndirect red/green readbacks and 2,560 ROV values with
this driver. It still reports `tiled_resources=0 rovs=1
conservative_rasterization=0`, rejecting 12_0 and 12_1. No Minecraft player launch
or gameplay success is claimed. The full 1,286-case ordinary rendering suite was
accepted against the preserved ABI-96 driver; it has not been repeated against
ABI-112. Its cases are not counted in the ABI-112 aggregate.

## Reproduce

Source: `artifacts/graphics-investigation/mesa-kosmickrisp-color-source`, pinned
to Mesa `0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af`. Driver:
`kosmickrisp-sparse-color-local`. The complete 45-file
[`bedrock-sparse-color.patch`](../patches/kosmickrisp/bedrock-sparse-color.patch)
applies directly to the pinned originals and byte-matches the tested source.
The accepted ABI-96, ABI-64 and ABI-56 packages remain preserved.

Driver SHA256:
`534d05c67694ba2671e415f6b5e6b24bd29cca1926bdcdb1c5fba64636416d89`.
Patch SHA256:
`af2af0e5b823dde2cc9030eb6d8257a15ac8d8bf7730905ce487befb646be6c1`.

```sh
python3 scripts/build-kosmickrisp.py \
  --source artifacts/graphics-investigation/mesa-kosmickrisp-color-source \
  --output artifacts/graphics-investigation/kosmickrisp-sparse-color-local \
  --patch patches/kosmickrisp/bedrock-sparse-color.patch
python3 scripts/probe-kosmickrisp-sparse-color.py
python3 scripts/probe-kosmickrisp-sparse-color-image.py
env MESA_KK_EXPERIMENTAL=bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer,bedrock_sparse_image \
  DYLD_LIBRARY_PATH="$PWD/artifacts/graphics-investigation/kosmickrisp-sparse-color-local" \
  MTL_DEBUG_LAYER=1 python3 scripts/probe-graphics.py \
  --backend dxvk --api d3d12 --wine-dxgi \
  --vkd3d-dir artifacts/graphics-investigation/patched-vkd3d-dlls \
  --vulkan-library artifacts/graphics-investigation/kosmickrisp/sdk/macOS/lib/libvulkan.1.4.363.dylib \
  --vulkan-icd artifacts/graphics-investigation/kosmickrisp-sparse-color-local/kosmickrisp-local.json \
  --allow-no-transform-feedback --execute-indirect --indirect-feature-level 11_1 \
  --rov-pixels --output artifacts/graphics-investigation/kosmickrisp-sparse-color-wine-final
python3 scripts/verify-kosmickrisp-sparse-color.py
```

Reports are `kosmickrisp-sparse-color-final/verification.json`,
`kosmickrisp-sparse-color-image-final/verification.json`,
`kosmickrisp-sparse-color-wine-final/summary.json`, and
`kosmickrisp-sparse-color-integration-verification.json` under
`artifacts/graphics-investigation`.

## Remaining Minecraft requirements

Tiled resources tier 2 remains incomplete. Next image work includes 8-, 16-,
64- and 128-bit texel layouts, compressed formats, linear/trilinear/anisotropic
sampling with per-tap residency, minimum-LOD operands, software min/max filtering
on M1, gathers, other views/dimensions, attachment support and alias/coherency
coverage. Explicit nearest LOD sampling is tested; implicit derivatives,
gradients and bias need direct tests. Wider integer atomics and float atomics are
not established by the R32_UINT tests. Sparse texel-buffer views remain missing.
Conservative rasterization tier 1 is still unimplemented. The inherited DGC,
geometry and transform-feedback limitations are unchanged.
