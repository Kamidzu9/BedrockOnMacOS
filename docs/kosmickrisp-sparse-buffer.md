# KosmicKrisp paged-buffer foundation — 2026-10-08

The private driver now implements GPU address translation for software-paged
buffers on Apple M1. This is the shader memory-access layer needed for a sparse
backend. The private build now also allocates sparse buffer page tables and
updates their entries through queued sparse binding. Sparse images and native
index/indirect fetch remain incomplete, and vkd3d's tiled-resource tier stays zero.

The implementation is in `kk_nir_lower_sparse_buffer.c` and `kk_sparse.h`, saved
in the pinned Mesa patch. Enable it with
`MESA_KK_EXPERIMENTAL=bedrock_sparse_buffer`; combine it with the existing
`bedrock_dgc,bedrock_interlock` flags for compatibility testing. It remains off
by default. All Vulkan sparse feature bits remain false in all eight flag
combinations. Shader cache UUIDs include all three flags and the changed ABI.

## Implemented behavior

A stable tagged address identifies a GPU page table and a byte offset. Each
64 KiB virtual page maps to an independently supplied physical GPU buffer
address. Updating the table changes backing storage without changing the tagged
address or rebuilding the pipeline. Multiple entries and tables can reference
the same physical storage; reads, writes and atomics then share that storage.

The NIR pass lowers global loads, constant loads, stores, atomic operations and
compare/exchange. It keeps ordinary GPU addresses unchanged, splits vector
accesses into scalar pieces, and splits inadequately aligned scalar accesses
into smaller pieces. Each piece is translated independently, so accesses can
cross differently mapped pages. Loads and atomics on unmapped pages return zero;
unmapped stores and atomic updates are discarded. Bounds checks precede page
entry reads, including a zero-length table and a partially filled last page.
Nested tagged pointers read from mapped storage are translated again when used.

The private encoding currently supports buffers up to UINT32_MAX bytes and
256-byte-aligned table addresses below 512 GiB. The table holds a 16-byte header
followed by 64-bit physical page addresses. These are internal implementation
limits, not advertised Vulkan capabilities. The header's reserved field must be
zero. Applications do not receive these addresses through ordinary Vulkan buffer
creation. Private sparse buffer creation now returns them through
`vkGetBufferDeviceAddress` with the paging flag enabled.

## GPU verification

Run:

```sh
python3 scripts/probe-kosmickrisp-sparse-buffer.py
python3 scripts/probe-kosmickrisp-texel.py --suite --validate --sparse-addresses \
  --output artifacts/graphics-investigation/kosmickrisp-dgc-interlock-final-suite
python3 scripts/probe-kosmickrisp-interlock.py --sparse-addresses
python3 scripts/probe-kosmickrisp-interlock.py --sparse-addresses --samples 4 \
  --output artifacts/graphics-investigation/kosmickrisp-interlock-sample-final
```

The paging probe passes 50 cases across ARM64 and x64/Rosetta: twelve paged cases
with the paging flag alone, twelve with all three private flags, plus one dense
control on each architecture. All 7,307,312 output/backing-memory comparisons
pass with Metal API and Khronos Vulkan validation. Sixteen feature/cache queries
verify eight distinct cache modes on each architecture and confirm that sparse
features stay disabled. Evidence is under
`artifacts/graphics-investigation/kosmickrisp-sparse-buffer-final/verification.json`.

The cases cover resident/unmapped reads, page rebinding, aliased stores,
discarded unmapped stores, atomic add/compare-exchange through aliases, unmapped
atomics, cross-page vector loads/stores with resident and missing neighbors,
64-bit loads, partial-tail bounds, nested pointers, out-of-range poisoned page
entries and zero-length tables. CPU verification also checks the physical
backing allocation for unintended writes. Table changes happen after queue idle;
this does not establish asynchronous sparse-binding synchronization.

The existing DGC/geometry/texel and interlock suites also run with address
lowering enabled. Those ordinary Vulkan resources retain their physical
addresses. Separate private tests now verify tagged vertex attributes through
native vertex rendering and compute vertex emulation before tessellation and
geometry. Tagged physical storage reads also pass in vertex, fragment, tessellation
control/evaluation and geometry shaders using CBV data spanning two physical
pages. Graphics-stage storage writes and sparse-buffer interlock ordering
remain unverified.

## Remaining integration

The private buffer/queue subset is described in
[sparse binding integration](kosmickrisp-sparse-binding.md). The [transfer and vertex integration](kosmickrisp-sparse-transfer.md) now covers
copy/fill/update, dense-image staging and paged vertex attributes. Native
index/indirect fetch, texel-buffer views and the driver's precompiled helper
kernels still need translated access paths. Sparse images need
format-aware tile addressing, filtered sampling, mip tails, residency results,
minimum LOD, min/max filtering and aliasing. Only after those paths pass can the driver advertise
Vulkan sparse features or satisfy tiled resources tier 2. Conservative
rasterization is still a separate Bedrock 12_1 requirement. Minecraft remains
unverified.

[Apple's feature tables](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf)
place Metal 4 placement-sparse buffers/textures at Apple8; the tested M1 is
Apple7. Apple's older
[sparse texture mapping API](https://developer.apple.com/documentation/metal/assigning-memory-to-sparse-textures)
allocates tiles from the texture's heap. That API is useful reference material,
but does not supply the aliased sparse-buffer path required by vkd3d. The
[MageVK project](https://github.com/dttdrv/magevk) describes a placement-sparse
backend; it was inspected as a reference and was not copied or tested on this Mac.
The new compiler path above is independently GPU-tested on M1.
