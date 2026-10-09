# KosmicKrisp private filtered sampling

The ABI-144 source extends the preserved ABI-112 color backend with bilinear and
trilinear sampling, per-contributing-texel sparse residency, component-wise min/max
reduction, and sampler, shader and image-view minimum-LOD clamps. Dense 2D/array
textures use native texel reads for software min/max reduction and fractional
image-view minimum LOD. These paths require the private sparse-image opt-in.
Public sparse and sampler-min/max capabilities remain unchanged.

Source is `artifacts/graphics-investigation/mesa-kosmickrisp-reduction-source`;
driver is `kosmickrisp-sparse-reduction-local`; the complete patch is
[`bedrock-sparse-reduction.patch`](../patches/kosmickrisp/bedrock-sparse-reduction.patch).
Mesa remains pinned to `0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af`.

Every contributing texel is wrapped, looked up, decoded and swizzled separately.
Residency codes are combined across both mip levels. Zero-weight neighbors are
excluded from min/max reduction and from page accesses. Border replacement now
applies the format's absent-component zero/one values before view swizzling.
Mesa's earlier texture pass already applies sampler LOD bias, so the software
path consumes the resulting instruction operands without adding that bias again.

The implementation follows the [Vulkan sampling rules](https://docs.vulkan.org/spec/latest/chapters/textures.html)
for filtering, border replacement, minimum LOD and nonzero-weight min/max reduction.

## Verification

The final signed universal driver passes the aggregate audit: 3,870 native GPU
scenarios, two expected shader rejections, two default-off rejections, Wine
direct/ExecuteIndirect pixel readbacks and 2,560 Wine ROV values. The ordinary
1,286-case rendering suite was rerun on this exact ABI-144 driver with Vulkan
and Metal validation enabled. Private sparse API probes use Metal validation;
public sparse capabilities remain false.

The sampling runner passes 2,108 scenarios and 207,224,832 comparison flags across
13 sparse float/normalized
formats and 18 dense formats, including R8 and R16 single-component formats.
Seventeen scenarios cover nearest/bilinear/trilinear sampling, min/max reduction,
five address modes, different minification/magnification filters, sampler bias,
sampler LOD bounds, fractional view minimum LOD and the SPIR-V MinLod operand.
Each scenario checks 1,024 coordinates, twelve LOD values and two layers, with
explicit missing-page boundaries, zero-weight neighbors, border texels and
physical aliases. ARM64 and x86_64 each run image-only and combined private flags.

The primary oracle filters texels decoded independently by native Metal textures.
All 1,244 software scenarios use relative/absolute tolerance 0.000002. The
remaining 864 dense scenarios check existing native weighted sampling against
the hardware precision bound. For sparse
sRGB, native texels are round-tripped to their 8-bit codes and decoded with the
standard transfer function before the analytic filter runs. Dense software
sampling is compared with the native texel values it actually reads.

The ordinary native weighted-filter control additionally allows the advertised
weight quantization, one output-format unit and the measured sRGB decode error
of its contributing texels. Min/max controls exclude interpolation/output-rounding
allowances. The format-sensitive precision model is informed by the
[Khronos explicit-LOD tests](https://github.com/KhronosGroup/VK-GL-CTS/blob/main/external/vulkancts/modules/vulkan/texture/vktTextureFilteringExplicitLodTests.cpp);
these local probes do not establish CTS conformance.

The precision diagnostic is preserved under
`kosmickrisp-sparse-reduction-native-precision-diagnostic`. For one RG16 UNORM
sample, software and analytic R both equal 0.223507643; native R is 0.223514155.
The difference is below half of one 16-bit UNORM unit. This affects only the
secondary native-control bound; the primary software comparison stays strict.

The original image probe had expected white border G/B values of one for R32.
The new `sparse_reduction_image_probe.c` corrects those to zero, matching Vulkan's
format component substitution. Its 236 GPU cases and 134,448,808 values pass on
the new driver, alongside all 240 original color cases and 84,625,920 color
comparison flags. The preserved original tests and accepted ABI-112 artifacts
are unchanged.

Driver SHA256:
`2faa5f33d59ceb77317d0f4510f9023e328a7a74bf6058159436438cad49db70`.
Patch SHA256:
`53ccc69e6c6cfff9a729815a540af082399eb41595cb2272522d3b2f3bcfe1b8`.
The complete 45-file patch cleanly applies to the pinned originals and
byte-matches the tested source. The aggregate report is
`artifacts/graphics-investigation/kosmickrisp-sparse-reduction-integration-verification.json`;
it checks source/test/log hashes, architecture slices, signatures and Wine
component provenance.

```sh
python3 scripts/build-kosmickrisp.py \
  --source artifacts/graphics-investigation/mesa-kosmickrisp-reduction-source \
  --output artifacts/graphics-investigation/kosmickrisp-sparse-reduction-local \
  --patch patches/kosmickrisp/bedrock-sparse-reduction.patch
python3 scripts/probe-kosmickrisp-sparse-reduction.py
python3 scripts/probe-kosmickrisp-sparse-reduction-color.py
python3 scripts/probe-kosmickrisp-sparse-reduction-image.py
python3 scripts/probe-kosmickrisp-sparse-image-regression.py \
  --suite --validate --sparse-addresses --sparse-image \
  --icd artifacts/graphics-investigation/kosmickrisp-sparse-reduction-local/kosmickrisp-local.json \
  --output artifacts/graphics-investigation/kosmickrisp-sparse-reduction-regression-final
env MESA_KK_EXPERIMENTAL=bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer,bedrock_sparse_image \
  DYLD_LIBRARY_PATH="$PWD/artifacts/graphics-investigation/kosmickrisp-sparse-reduction-local" \
  MTL_DEBUG_LAYER=1 python3 scripts/probe-graphics.py \
  --backend dxvk --api d3d12 --wine-dxgi \
  --vkd3d-dir artifacts/graphics-investigation/patched-vkd3d-dlls \
  --vulkan-library artifacts/graphics-investigation/kosmickrisp/sdk/macOS/lib/libvulkan.1.4.363.dylib \
  --vulkan-icd artifacts/graphics-investigation/kosmickrisp-sparse-reduction-local/kosmickrisp-local.json \
  --allow-no-transform-feedback --execute-indirect --indirect-feature-level 11_1 \
  --rov-pixels --output artifacts/graphics-investigation/kosmickrisp-sparse-reduction-wine-final
python3 scripts/verify-kosmickrisp-sparse-reduction.py
```

## Minecraft gates

This is still a private implementation, not full tiled-resource tier 2. Sparse
texels remain 32 bits in the twenty existing color formats. Additional texel
sizes, compressed formats, gather/shadow/cube sampling, anisotropy, other view
semantics and attachment/alias coherency remain incomplete. Dense software
min/max is currently limited to 2D/array sampling. Float16 texture results and
implicit fragment derivatives need dedicated validation.

Conservative rasterization tier 1 remains absent. vkd3d requires both full tiled
resources tier 2 and conservative rasterization tier 1 before accepting 12_1.
Wine exits successfully with all diagnostic readbacks passing at 11_1, but
reports `tiled_resources=0 rovs=1 conservative_rasterization=0` and rejects both
12_0 and 12_1. No feature-level override or capability spoof is used. Minecraft
gameplay has not been verified.
