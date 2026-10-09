# KosmicKrisp private sparse images

The newer [ABI-112 color build](kosmickrisp-sparse-color.md) extends this
preserved R32 package to 20 formats with 32-bit texels. Its driver and evidence
are separate from the accepted full rendering regression below.

The ABI-96 build adds a software sparse-image path for `VK_FORMAT_R32_UINT`
2D images and 2D arrays on Apple M1. It extends the accepted ABI-64 fetch
backend. The complete patch is
[`bedrock-sparse-image.patch`](../patches/kosmickrisp/bedrock-sparse-image.patch).
This implements image paging and residency for a restricted format and usage
contract. It does not establish tiled resources tier 2 or Minecraft compatibility.

Opt in with
`MESA_KK_EXPERIMENTAL=bedrock_sparse_buffer,bedrock_sparse_image`, adding
`bedrock_dgc,bedrock_interlock` for the combined diagnostic. Public Vulkan sparse
features and sparse queue flags remain false. The private API tests therefore
disable Khronos sparse validation and retain Metal API validation. Ordinary
rendering regressions retain both validation layers.

## Implemented behavior

Images use 64 KiB physical pages, with 128 by 128 R32_UINT texels per tile.
Top-level tiles use tile-major storage with row-major texels within each tile.
When either mip dimension becomes smaller than 128, the remaining levels are
packed into a linear mip tail. Each array layer has a separate page-aligned tail.
Image requirements and private sparse-format queries report this layout.
Allocation is limited to a 32-bit logical byte range and fewer than 16 mip levels.

Each image owns a tagged page table and immutable layout metadata. Descriptors
carry the layout address, view level/layer ranges and component swizzle. The
image does not allocate a native Metal texture. Shader descriptor lowering
chooses between the software paged path and the existing native texture path.
The storage-image descriptor is now 64 bytes; cache ABI 96 isolates this layout
from earlier builds and separates the four experimental flag bits.

Rectangular image binds map full physical pages, including partial edge tiles.
Opaque binds map mip-tail pages. Buffer, image and opaque binds are validated
before any page-table update is submitted. Immutable upload buffers update the
page table on the GPU after semaphore waits, using the existing two private
queues. Physical aliases, remapping after command recording, delayed mappings,
and unmapping use the same page table without rewriting recorded commands.

Integer texel fetch, size/level queries, storage loads/stores and integer
atomics use checked logical addresses. Missing memory returns zero for stored
components; R32_UINT's natural alpha is one. Missing stores are discarded and
missing atomics return zero. Sparse fetch/load returns a residency code, which
the sparse-residency intrinsic interprets. Out-of-range coordinates and LODs
are checked before memory access.

Point sampling implements normalized and unnormalized coordinates, sampler
LOD clamps, array-layer selection, and repeat, mirrored repeat, edge clamp,
border clamp and mirrored edge clamp addressing. Explicit LOD nearest sampling
is GPU-verified across all 25 U/V address-mode combinations and two levels.
Implicit LOD, gradients and bias have a lowering path but have not received
equivalent GPU coverage. Linear, trilinear, anisotropic and min/max filtering
are not implemented by this private path.

Buffer/image copies split rows at tile boundaries and use the paged copy
kernels. Dense-to-sparse, sparse-to-dense and sparse-to-sparse copies stage
through command-pool scratch. They preserve buffer row padding and compute
state. Color clears fill the selected logical mip/layer ranges; an isolated
mip-tail clear verifies that neighboring levels remain unchanged. Meta work
saves and restores the DGC root address and uses Metal compute/blit barriers.

The accepted contract excludes other formats, dimensions, multisampling,
external memory, attachment usage and unsupported sparse flags. Image creation
rejects these cases rather than constructing an unusable native texture.

## Build and reproduction

The separate source is
`artifacts/graphics-investigation/mesa-kosmickrisp-image-source`, pinned to Mesa
`0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af`. Its universal signed driver is under
`kosmickrisp-sparse-image-local`. The previous ABI-56 and ABI-64 sources, drivers,
patches and evidence remain preserved.

```sh
python3 scripts/build-kosmickrisp.py \
  --source artifacts/graphics-investigation/mesa-kosmickrisp-image-source \
  --output artifacts/graphics-investigation/kosmickrisp-sparse-image-local \
  --patch patches/kosmickrisp/bedrock-sparse-image.patch
python3 scripts/probe-kosmickrisp-sparse-image.py \
  --output artifacts/graphics-investigation/kosmickrisp-sparse-image-final
python3 scripts/probe-kosmickrisp-sparse-image-regression.py \
  --suite --validate --sparse-addresses --sparse-image \
  --icd artifacts/graphics-investigation/kosmickrisp-sparse-image-local/kosmickrisp-local.json \
  --output artifacts/graphics-investigation/kosmickrisp-sparse-image-regression-final
env MESA_KK_EXPERIMENTAL=bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer,bedrock_sparse_image \
  DYLD_LIBRARY_PATH="$PWD/artifacts/graphics-investigation/kosmickrisp-sparse-image-local" \
  MTL_DEBUG_LAYER=1 python3 scripts/probe-graphics.py \
  --backend dxvk --api d3d12 --wine-dxgi \
  --vkd3d-dir artifacts/graphics-investigation/patched-vkd3d-dlls \
  --vulkan-library artifacts/graphics-investigation/kosmickrisp/sdk/macOS/lib/libvulkan.1.4.363.dylib \
  --vulkan-icd artifacts/graphics-investigation/kosmickrisp-sparse-image-local/kosmickrisp-local.json \
  --allow-no-transform-feedback --execute-indirect --indirect-feature-level 11_1 \
  --rov-pixels --output artifacts/graphics-investigation/kosmickrisp-sparse-image-wine-final
python3 scripts/verify-kosmickrisp-sparse-image.py
```

The patch contains 45 files. It cleanly applies to copies of the pinned originals
and byte-matches the tested source. Patch SHA256:
`21d00399487f86d4b4515de3be10dbf613eae34798f394e94c2594bda33a5c2c`.
Driver SHA256:
`6edca8f03406d20c85805baa502ae89a2c7793755bc1f2384e956b4ebcc8e5ed`.

## GPU evidence and remaining gates

Sparse-image acceptance passes 236 GPU readbacks, grouped into 136 scenarios,
and two default-off rejections on ARM64 and x86_64. Each architecture runs
image-only and combined modes. All 134,448,808 checked values match. Coverage
includes non-power-of-two dimensions, both array layers, rotated physical pages,
physical aliasing, a missing tile, all mip levels, address-mode combinations,
array texel offsets, subset views, component swizzles, atomic aliasing, padded
tile-crossing copies, a dense-image round trip, isolated tail clears, and
cross-queue timeline-delayed remap/unmap. The report is
`kosmickrisp-sparse-image-final/verification.json`.

The ordinary rendering suite passes 1,286 GPU cases and two expected shader
rejections with both Khronos and Metal validation. The aggregate auditor links
all 1,522 native GPU cases, signatures, patch/source/binary/test/log hashes and
the Wine diagnostic to the same driver. Its report is
`kosmickrisp-sparse-image-integration-verification.json`.

Wine passes direct and ExecuteIndirect red/green readbacks and 2,560 ROV values
with this same driver. It reports `tiled_resources=0 rovs=1
conservative_rasterization=0` and rejects feature levels 12_0 and 12_1.
The diagnostic runs in a separate test prefix. No player launch or gameplay
success is claimed.

Before exposing tiled resources tier 2, the image path still needs the required
color formats and compressed formats, filtered sampling with per-tap residency,
minimum-LOD operands and software min/max filtering, additional views and image
operations, attachment behavior and alias/coherency coverage. Sparse texel-buffer
views also remain missing. Conservative rasterization tier 1 is a separate,
unimplemented gate; triangle expansion alone does not establish its clipping,
depth, culling, interpolation or multisample behavior. The inherited DGC and
geometry subsets retain their documented limitations.

The layout follows the
[Vulkan sparse-memory specification](https://docs.vulkan.org/spec/latest/chapters/sparsemem.html).
Apple's
[Metal feature tables](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf)
do not provide the newer placement sparse-memory and native min/max features
needed by this M1 backend. The tested
[MageVK implementation](https://github.com/dttdrv/magevk)
uses Metal 4 placement memory and Xcode 27 for its sparse implementation; its
published game evidence does not establish an M1-compatible replacement here.
