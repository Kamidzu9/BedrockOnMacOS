# KosmicKrisp private index and indirect fetching

The newer [ABI-96 sparse-image build](kosmickrisp-sparse-image.md) extends this
preserved ABI-64 package with a private R32_UINT image path. The source, driver
and evidence described below remain frozen.

The private paging backend now accepts index, indirect and conditional-rendering
buffer usage. Metal's native fetches and the precompiled draw helpers consume
resident addresses, so these paths gather tagged input into command-buffer-owned
scratch storage on the GPU. Gathering occurs when the draw, dispatch or DGC
preprocessing operation executes. It sees mappings changed after recording and
writes from earlier GPU operations. Missing pages read zero through the existing
paging shader pass.

Draw gathering covers bound indices, indirect command spans, indirect-count
values and conditional predicates before predication, index promotion, topology
unrolling, tessellation and geometry setup. Dispatch gathering covers indirect
group counts and predicates. DGC preprocessing gathers its input stream and
sequence-count value; generated index-token addresses continue through the
existing shader-based index fetch. Generated index-buffer tokens with emulated
vertex stages remain rejected.

The copy saves and restores compute shaders, descriptors and push constants. It
temporarily clears the active generated-root address so meta dispatches use their
own copy parameters. Compute barriers order the gather, and existing encoder
transitions order native Metal fetching. Ordinary resident addresses keep their
existing path.

The implementation currently gathers the whole bound index view per draw. Large
views and many draws can therefore consume substantial transient memory and
bandwidth. Direct-draw range trimming and GPU-sized indirect gathers remain
performance work. Command spans larger than UINT32_MAX fail recording rather
than truncating their scratch allocation.

## Separate build and evidence

The ABI-56 baseline remains preserved in `mesa-kosmickrisp-source` and
`kosmickrisp-texel-local`. The fetch checkout is
`artifacts/graphics-investigation/mesa-kosmickrisp-fetch-source`; its signed
ARM64/x64 driver is under `kosmickrisp-sparse-fetch-local`. Both use Mesa commit
`0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af`. The fetch patch is a complete
39-file patch against that clean commit, not an incremental patch over the
baseline patch. Its cache ABI is 64, with flag bits keeping all eight private
modes separate.

```sh
python3 scripts/build-kosmickrisp.py \
  --source artifacts/graphics-investigation/mesa-kosmickrisp-fetch-source \
  --output artifacts/graphics-investigation/kosmickrisp-sparse-fetch-local \
  --patch patches/kosmickrisp/bedrock-sparse-fetch.patch
python3 scripts/probe-kosmickrisp-sparse-fetch-suite.py
python3 scripts/probe-kosmickrisp-sparse-fetch-binding.py
python3 scripts/probe-kosmickrisp-sparse-fetch-transfer.py
python3 scripts/probe-kosmickrisp-sparse-fetch-buffer.py
python3 scripts/probe-kosmickrisp-sparse-fetch-vertex.py
python3 scripts/verify-kosmickrisp-sparse-fetch.py
```

The fetch matrix has passed 672 GPU cases on M1: 16-, 32- and 8-bit indices;
native, tessellation and geometry rendering; generated index tokens; generated
vertex state; execution sets; ALL_GRAPHICS layouts; compute dispatches;
sequence/state tokens and dispatch-base restoration. It records before remapping,
rotates physical pages, writes native indices on the GPU, crosses page boundaries,
and checks missing index, stream and count pages. Ordinary indexed, indirect,
indirect-count and conditional draws check later graphics state. Compute cases
also check zero group counts, conditional dispatch and restored ordinary state.
The initial conditional-draw oracle was corrected to preserve the previously
rendered green pixel when the later blue draw is skipped.

Raw sparse API tests use Metal validation with Vulkan sparse features still
unadvertised. The separate ordinary-resource suite passes 1,286 GPU cases and two
expected shader rejections with Khronos and Metal validation. Queue/descriptor
regressions pass 92 GPU cases and 11,862,544 comparisons; transfers pass 72 cases
and 56,641,536 comparisons; paging passes 50 cases and 7,307,312 comparisons.
Pixel and sample interlock pass 32 scenarios and 163,840 memory-value comparisons.
The Wine diagnostic passes direct/ExecuteIndirect pixel readback and 2,560 ROV
values using the same driver. Paged-vertex regressions pass 288 scenarios across
four attribute formats and native/tessellation/geometry rendering, including
tagged storage reads in all five graphics stages. The aggregate checksum audit
passes for 2,492 native GPU cases, two expected shader rejections and the Wine
readbacks. Its report is
`artifacts/graphics-investigation/kosmickrisp-sparse-fetch-integration-verification.json`.

Reports use the `kosmickrisp-sparse-fetch-*` directories under
`artifacts/graphics-investigation`. The fetch patch cleanly applies and all 39
files byte-match the build source. Driver SHA256:
`03c0d0d2b567db681e8c85d4c94fc391c83875defa9d9bd3d2e11f593ffd733c`.
Patch SHA256:
`9fc65f5fac24099d5fb61d3cf237b14de6f883d26d713b840311465941451f0f`.

## Remaining gameplay requirements

This is still a default-off private backend. Public sparse features and sparse
queue flags remain false. Texel-buffer views and sparse images are still missing;
geometry storage writes still reject. Ordered paged-buffer operations and broader
graphics storage writes need direct tests. Sparse images must implement physical
aliasing, tile/mip-tail layout, filtered sampling, residency feedback, minimum LOD
and min/max filtering before tiled resources tier 2 is available. M1 currently
reports native minimum LOD, with residency feedback and min/max filtering false.
Conservative rasterization tier 1 is a separate requirement. Wine still reports
`tiled_resources=0`, `conservative_rasterization=0`, and rejects Minecraft's
required 12_1 device. No gameplay or full Vulkan conformance is claimed.
