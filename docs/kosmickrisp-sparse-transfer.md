# KosmicKrisp private sparse transfers and vertex fetch — 2026-10-08

The M1 software paging backend now accepts transfer and vertex usage on private
sparse buffers. Public sparse features and sparse queue flags remain disabled.
This is implementation evidence for the private subset; tiled resources tier 2
and Minecraft's required 12_1 device remain unavailable.

## Transfers

Sparse buffer copies use Mesa's existing address-based meta kernels via
`kk_CmdCopyMemoryKHR`. Shader address translation handles each component and
page independently. Fill and update reuse the existing address-based wrappers.
Meta operations save and restore compute shaders, descriptors and push constants.
Ordinary dense buffer copies retain their native Metal path.

Dense-image transfers gather sparse buffer rows into resident command-pool
scratch storage, then issue native Metal buffer/texture copies. Transfers in the
other direction copy into scratch first and scatter active rows to mapped pages.
Explicit compute/blit barriers order both phases. Buffer row/layer padding stays
unchanged, missing input pages read zero, and missing output pages discard writes.
Depth-only and stencil-only copies use their aspect's actual byte size. Array
layers, 3D slices, mip levels and compressed blocks retain the existing Metal
copy layout. These are **dense images with sparse buffer staging**, not sparse
image residency.

```sh
python3 scripts/probe-kosmickrisp-sparse-transfer.py
```

The final transfer report covers 72 GPU scenarios across ARM64 and x64/Rosetta,
with paging alone and all three private flags. All 56,641,536 byte/word comparisons
pass. Cases cover dense/sparse and sparse/sparse copies, byte offsets, multiple
regions, physical aliases, missing pages, fills, updates whose host source is
changed after recording, and mappings changed after command recording. Image
cases include R8, RGBA array layers, R32 3D slices, mip levels, BC1 arrays, D32
depth, and the separate depth/stencil aspects of D32S8. Every case verifies
physical backing and guard bytes, destination padding, readback, and a subsequent
compute dispatch using the restored pipeline, descriptor and push constants.

## Vertex fetching

Vertex attributes previously used `load_constant_agx`, bypassing generic address
translation. Private paging now converts unsigned interchange-format loads into
checked global constant loads. Existing format decoding still handles half-float
and normalized attributes. Translation runs after vertex and poly lowering, so
both native vertex execution and compute vertex emulation receive it. Cache ABI
56 keeps these shaders separate from older private binaries and all flag modes.

```sh
python3 scripts/probe-kosmickrisp-sparse-vertex.py
```

The final vertex report covers 288 draw scenarios: float32, half-float, signed
normalized 16-bit and signed normalized 8-bit attributes; native, tessellated
and geometry rendering; ARM64 and x64/Rosetta. GPU-generated vertex-buffer tokens
select attributes, lengths and strides. The first float32 vector crosses a page
boundary with independently mapped physical pages. Command buffers are recorded
before remapping; physical mappings rotate, and one case removes an attribute
page. Tests also cover zero stride, empty views, implicit/explicit preprocessing,
GPU-written attributes, and restoration of a later ordinary draw's vertex state.
The root-CBV data also spans two independently mapped pages. Vertex, fragment,
tessellation control/evaluation and geometry shaders read these tagged physical
storage references; the fragment stage independently compares its paged color
with the interpolated result. Pixels verify generated red/green draws and the
restored blue draw. An extra ordinary draw uses firstVertex 0x10000000, forcing
a 4-GiB attribute offset before the valid restored draw. Robust vertex bounds
select both base and element index zero before page decoding; the invalid draw
emits degenerate zero-attribute triangles and leaves the checked pixels intact. These are read tests; ordered sparse-buffer access and
graphics storage writes remain unverified.

Both raw sparse API runners enable Metal API validation and disable Khronos
validation because they deliberately exercise unadvertised sparse entry points.
They are not Vulkan conformance tests. The ordinary-resource regression suite,
manual address paging and interlock tests retain Khronos validation. Final
reports are `kosmickrisp-sparse-transfer-final/verification.json` and
`kosmickrisp-sparse-vertex-final/verification.json` under
`artifacts/graphics-investigation`; the integration auditor checks driver,
source, shader, binary and log hashes.

## Remaining integration

Index buffers, indirect buffers, texel-buffer views, and native precompiled
helpers still reject or lack paged input. Graphics-stage storage writes and ordered sparse-buffer access need direct
tests. Geometry storage writes still reject pipeline compilation. Sparse
images still need format-aware tiles, filtered sampling, residency feedback,
mip tails, minimum LOD, min/max filtering and physical aliasing. Conservative rasterization remains
another feature-level gate. These requirements prevent exposing sparse features
or claiming Minecraft gameplay.

The pinned vkd3d tier-selection code also requires
`filterMinmaxSingleComponentFormats` for tier 2. KosmicKrisp only exposes native
min/max samplers on Apple GPU family 10; M1 is family 7. This therefore needs
a real software implementation on M1 as part of the tiled-resource work. The
feature-query report now records residency feedback, shader minimum LOD and
min/max filtering in all eight private flag modes. M1 reports residency feedback
and min/max filtering false, with native shader minimum LOD already true. Sparse
image sampling must preserve that minimum-LOD behavior. MoltenVK documents the same
native sampler requirement in its
[upstream guide](https://github.com/KhronosGroup/MoltenVK/blob/main/Docs/MoltenVK_Runtime_UserGuide.md).
The [MageVK fork](https://github.com/dttdrv/magevk) publishes a Metal 4 placement
sparse backend tested against DOOM: The Dark Ages; that is reference material,
not verified M1 support or an integrated KosmicKrisp implementation.
