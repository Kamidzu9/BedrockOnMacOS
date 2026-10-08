# KosmicKrisp Bedrock implementation — 2026-10-07

The private KosmicKrisp patch now implements single-texel buffer-view alignment
and an experimental GPU-preprocessed DGC subset. Native GPU readback passes on
Apple M1 in ARM64 and x86_64/Rosetta, with Metal API and Khronos Vulkan validation.
This is driver implementation progress; Minecraft compatibility is not established.

The source is official Mesa pinned to `0b2fa0445c2cdf6ab5e3a00214954670f0e0d2af`.
The reproducible changes live in
[`../patches/kosmickrisp/bedrock-texel-dgc.patch`](../patches/kosmickrisp/bedrock-texel-dgc.patch),
including the new `kk_cmd_generated.c`. The patch applies cleanly to copies of
the pinned originals, and all 23 patched files match the tested checkout.
It has not been submitted upstream.

## Implemented behavior

Texel-buffer views align the underlying Metal texture-buffer offset down to
16 bytes. A 16-byte descriptor carries the original view's texel offset and
length. Shader lowering adjusts uniform/storage buffer coordinates, returns
the original view size, and maps logical out-of-bounds accesses outside the
underlying Metal view. Prefix and suffix texels remain protected. Single-texel
alignment properties are enabled following GPU verification. Maximum view size
reserves space for alignment padding.

The DGC subset accepts pipeline EXECUTION_SET, PUSH_CONSTANT, SEQUENCE_INDEX, VERTEX_BUFFER, INDEX_BUFFER,
DRAW, DRAW_INDEXED and DISPATCH layouts. A GPU kernel copies root tables, applies per-sequence push
constants/root-CBV addresses, reads the GPU-generated sequence count, and writes
ordinary indirect commands. Disabled sequences get zero draw/dispatch counts.
Execution binds each generated root table and restores the normal root afterward.
Graphics preprocessing gathers root state without starting a render encoder.
Vertex-buffer tokens update attribute addresses, bounds and binding strides on
the GPU, using the same view calculations as KosmicKrisp's ordinary vertex fetch.
Both ordinary and indexed draws can use these generated bindings. Indexed draws
without an index token use the already-bound index buffer. Push-constant/sequence-index
updates retain token order. Generated dispatches clear inherited workgroup base state.
Compute root snapshotting no longer starts an encoder on the state command buffer.

Index-buffer tokens now carry GPU-selected addresses, view sizes and index types.
Preprocessing records these fields in each generated root table and converts the
indexed action to a non-indexed Metal indirect draw. Vertex shader lowering fetches
the selected indices on the GPU, honors firstIndex and signed baseVertex, and
preserves baseInstance. There is no CPU stream readback. The implementation supports
Vulkan 8/16/32-bit indices and DXGI R16_UINT/R32_UINT encodings. Out-of-range
index reads return zero, including empty/truncated views. Generated index bindings also work with GPU-generated
vertex-buffer tokens.

Pipeline execution sets support up to 64 entries. Slot zero initially contains
an indirect-bindable pipeline; host updates populate or replace other entries.
GPU preprocessing compares each sequence's pipeline index against populated
candidates and masks inactive draws/dispatches. Execution preserves sequence
order, binds the selected compiled shaders and restores the original shaders.
The compute tests switch between different local workgroup sizes; graphics tests
switch fragment output, update slot three, leave slots one and two unpopulated,
and draw overlapping triangles to verify sequence order. No CPU stream readback
is used. Shader-object execution sets remain unsupported.

Generated draws also run through KosmicKrisp's existing tessellation emulation,
including bound indices, generated vertex buffers and pipeline execution sets.
The control and evaluation shaders independently check the generated root-CBV
address, and the final ordinary draw verifies restored state. Generated
INDEX_BUFFER tokens with tessellation or geometry remain explicitly rejected because their
vertex-fetch lowering does not support the emulated compute vertex stage.

Geometry shaders now use Mesa's shared `src/poly` lowering with new KosmicKrisp
integration. Input vertex shaders run as compute, geometry setup allocates output
storage on the GPU, and a hardware vertex variant reconstructs geometry output
for rasterization. Tessellation evaluation can feed this geometry path. Pipeline
compilation, serialization, descriptors and draw scheduling carry the added
variants. Geometry output selects the final Metal primitive type. Emulated stages now use
Metal 4's indirect thread-dispatch API with six-word thread/grid arguments. The
previous threadgroup call multiplied the intended grid and could corrupt output
memory; the tessellation grid storage and workgroup sizes now match the actual
shader stages. Dynamic output
counts, empty output, invocations, bound indices, generated vertices and array
layers have native GPU tests. Shaders with memory side effects return
`VK_ERROR_FEATURE_NOT_PRESENT`: rerunning those operations in the raster variant
would be incorrect. Transform feedback and general geometry conformance remain
unimplemented.

ALL_GRAPHICS layouts now work with narrower actual graphics pipelines. Execution-
set token stages are validated independently against the initial pipeline, rather
than requiring them to equal the layout's stage mask. Generated index bindings
are checked against actual bound stages at execution, so a VF pipeline can use
an ALL_GRAPHICS layout while tessellation/geometry pipelines remain rejected for
that index-binding path.

DGC is disabled by default. Explicit opt-in is
`MESA_KK_EXPERIMENTAL=bedrock_dgc`. Supported stages are vertex, tessellation
control/evaluation, geometry, fragment and compute; the private stage mask now
includes ALL_GRAPHICS. Geometry exposure also requires the private opt-in.
Remaining action tokens are not implemented.
Primitive restart is
explicitly rejected for generated index bindings, and their GPU verification
currently covers triangle lists. Sequence indices and separately recorded compute state
command buffers now have dedicated GPU tests. This subset is not a conformant implementation of
VK_EXT_device_generated_commands and must remain a private experiment.

The pipeline-cache and shader-binary UUIDs include the DGC opt-in setting, because
it changes vertex shader compilation. The suite verifies distinct pipeline-cache
UUIDs and default-off/opt-in extension exposure on both architectures.

Preprocessing is performed on the GPU. Execution currently encodes up to the
maximum sequence count on the CPU using existing indirect entry points. With
execution sets it encodes each populated candidate for each sequence, and the GPU
executes only the candidate matching the selected index. Preprocess memory scales
with maximum sequence count times execution-set capacity. This does not implement
Metal indirect-command-buffer execution or establish performance at large counts.
The probes use two sequences. Separate compute state snapshotting is tested,
including resetting that state command buffer before submitting generated work.
Preprocessing and execution still share a command buffer; separate submissions,
complex vertex formats/multiple attributes and graphics state snapshots need
further verification.

## Build and reproduce

```sh
python3 scripts/build-kosmickrisp.py
python3 scripts/probe-kosmickrisp-texel.py --suite --validate \
  --output artifacts/graphics-investigation/kosmickrisp-dgc-geometry-final-suite
```

The builder requires the pinned source checkout, local Vulkan SDK, LLVM 23.1.2,
matching SPIR-V LLVM translator, Ninja, and Python Mako/packaging/PyYAML/Meson.
It applies the private patch or verifies that it is already applied. `--no-patch`
builds a supplied checkout without applying it; that option does not undo an
already-applied patch. C, C++ and Objective-C compilation uses Xcode clang via
`xcrun`, while Homebrew LLVM supplies shader compiler dependencies. ARM64 shader
generators serve the x64 cross-build. SPIRV-Tools is linked statically from the
universal SDK. A persistent SDK alias under `/private/tmp` avoids spaces in
pkg-config flags and remains available for incremental Ninja builds.

The universal driver, ICD, architecture logs and provenance are under
`artifacts/graphics-investigation/kosmickrisp-texel-local`. The older
`kosmickrisp-local` build directory is superseded: its cached Homebrew Objective-C
compiler caused an ARM64 runtime crash. Do not reuse it as an acceptance build.
The runner selects the local driver before the SDK library directory to prevent
dyld from substituting the SDK driver with the same basename.

## Verification

All final tests use the same universal driver with patch SHA256
`e2c02d716134f9578ff3515748b0767d5615d25876ec828e0eed61c7abe426e4`.
Its driver SHA256 is
`d1e47c6455183dab277582fda94d6071d9b04a75f4cf399d38126bc927232374`.

| GPU test | Cases across both architectures | Result |
| --- | ---: | --- |
| R8UI/R16UI/R32UI/RG32UI/RGBA32UI view offsets, sizes, reads, writes, bounds; R32UI atomics | 62 | PASS |
| GPU-generated root-CBV dispatches, counts 0/1/2/3, implicit/explicit preprocessing, state restoration | 16 | PASS |
| GPU-generated root-CBV draws, red/green pixel readback, counts and state restoration | 16 | PASS |
| GPU-generated root-CBV indexed draws with a bound index buffer, same pixel checks | 16 | PASS |
| GPU-generated vertex addresses, sizes and strides, non-indexed draws, empty views and zero stride | 24 | PASS |
| Same generated vertex-binding checks with indexed draws | 24 | PASS |
| Sequence-index tokens, separate compute state snapshots and reset before execution | 16 | PASS |
| Generated dispatches after nonzero dispatch base (7,3,2) | 16 | PASS |
| GPU-selected Vulkan 16/32-bit index bindings, firstIndex, signed baseVertex, baseInstance, bounds and repeated indices | 32 | PASS |
| Same index-binding checks using DXGI R16_UINT/R32_UINT formats | 32 | PASS |
| Generated Vulkan 16/32-bit index and vertex buffers together | 32 | PASS |
| Generated Vulkan 8/32-bit index bindings | 32 | PASS |
| Generated Vulkan 8/32-bit index and vertex buffers together | 32 | PASS |
| Pipeline execution sets: compute, compute state snapshot, graphics, ordering, indexed, generated vertex/index variants (7 variants) | 224 | PASS |
| Tessellation: draw, bound indices, generated vertices and both together (4 variants) | 80 | PASS |
| Tessellation execution sets: draw, ordering and generated vertices with bound indices (3 variants) | 96 | PASS |
| Geometry: static/dynamic output, bound indices, generated vertices, execution sets and sequence order | 192 | PASS |
| Tessellation followed by geometry, including dynamic counts, execution sets and vertices/indices | 120 | PASS |
| Geometry points, lines, instancing, empty output and array layers, including bound indices | 112 | PASS |
| ALL_GRAPHICS layouts with VF pipelines, generated index bindings and execution sets | 112 | PASS |
| Unsupported geometry memory writes: pipeline compilation explicitly rejects them (not GPU readback) | 2 | PASS |

Geometry logs use `geometry-*` and `execution-geometry-*`; broad layout tests use
`all-graphics*` and `execution-all-graphics*`. The point/line cases verify the final
output topology. Instancing checks multiple invocations, empty-output checks
redraw absence, and layer tests check both target pixels and cross-layer isolation.

The GPU producer writes stream addresses and sequence counts; CPU-side streams
start empty. Count 3 is clamped to the maximum of 2. A subsequent ordinary draw
or dispatch checks restoration using a separate blue CBV. Graphics explicit
preprocessing occurs before dynamic rendering begins. Final logs contain no
Khronos validation errors. Logs are `{arm64,x86_64}.log` under each output path
above. `kosmickrisp-dgc-geometry-final-suite/verification.json` and
`kosmickrisp-verification.json` record 1,286 GPU readbacks and two shader-rejection checks, linked to the
driver, patch, test source and log checksums. The expanded suite logs live under
`{texel,compute,graphics,indexed,vertex,vertex-indexed,sequence-state,dispatch-base,index-binding,index-binding-dxgi,index-binding-vertex,index-binding-uint8,index-binding-uint8-vertex}`.
Additional pipeline logs use the `execution-*` directories; tessellation logs
use `tessellation*` and `execution-tessellation*`. Execution-set tests use counts
0 through 7: values above two are clamped, while their selection pattern and host
updates exercise alternate pipelines. Counts 4/5 replace the alternate entry with
the original pipeline; counts 6/7 restore it. Ordinary draw/dispatch blue output
checks shader and root-state restoration after pipeline switches.
Vertex cases 4 and 5 use a zero stride and zero view size respectively.
Index-binding cases 4/5 test empty/truncated views; case 6 uses positive baseVertex
and case 7 repeats the same valid index to produce degenerate triangles. Other
index cases use negative baseVertex and baseInstance 3. Cache-mode logs and
checksums in the report verify default-off exposure and cache isolation.

## Remaining Bedrock gates

A fresh dedicated x64 Wine/vkd3d probe enables the EXT DGC fast path and passes
both direct and root-CBV indirect red/green GPU pixel readback at feature level
11_1. The probe's explicit `--indirect-feature-level 11_1` selects the diagnostic
requested device level; it does not change vkd3d's reported capabilities or
Minecraft's requirement. The old texel-alignment and DGC graphics-stage
rejections are removed, and unsupported SPIR-V Geometry warnings no longer
appear. Both 12_0 and 12_1 still return E_INVALIDARG. Evidence:
`artifacts/graphics-investigation/kosmickrisp-geometry-dgc-x64-wine/summary.json`
and `dxvk-d3d12-wine.log`. This uses the earlier explicit no-transform-feedback
experiment and does not establish complete 11_1 compliance. Player graphics and
prefixes were not changed.

vkd3d's feature-level checks require tiled resources tier 2 for 12_0, then
rasterizer-ordered views and conservative rasterization tier 1 for 12_1.
KosmicKrisp currently rejects sparse-resident image creation, returns no sparse
image formats or memory requirements, and has no Vulkan sparse buffer/image
mapping implementation. Shape properties alone cannot fix the tiled-resource
check. Apple M1 lacks the Apple8 placement-sparse path; any M1 solution needs an
implementation compatible with its hardware, potentially software address
mapping. Fragment interlock/ROVs and conservative rasterization also need real
implementation. These requirements were not bypassed.

The local vkd3d source requires ALL_GRAPHICS plus COMPUTE for EXT DGC. The new
private geometry stage integration satisfies that stage-mask check, and the Wine
log confirms EXT DGC is enabled. The BedrockOnLinux
`restore-nv-dgc.patch` restores NV DGC in vkd3d-proton 3.0.1; it does not provide
a Metal driver implementation and cannot directly activate this EXT-only subset.
The earlier referenced chat likewise contained an implementation proposal.
MetalSharp and BedrockOnLinux remain comparison sources; current development
is solely KosmicKrisp. No player graphics backend or player prefix was switched.


## Primary implementation references

[NVIDIA's DGC sample](https://github.com/nvpro-samples/vk_device_generated_cmds)
provides EXT/NV token layouts, vertex/index bindings, push-address shader parameters
and explicit preprocessing examples. Its original GPU backend was not run on
this Mac and is not presented as a validated KosmicKrisp implementation.

The pinned Mesa common `vk_device_generated_commands.c` is reused for layout
allocation/metadata. RADV's existing vertex descriptor generation and KosmicKrisp's
`kk_calculate_vbo_clamp` informed the bounds calculation; AMD packet code cannot
be copied into Metal. The new Metal path is verified by the native tests above.
No third-party code was copied into the new kernel.

The [Khronos DGC specification](https://docs.vulkan.org/spec/latest/chapters/device_generated_commands/generatedcommands.html)
defines state snapshot lifetime, matching preprocessing/execution state, token
payloads and dynamic vertex-stride requirements. The tests enable the required
dynamic stride state and validation. Broader online samples remain reference
material until their relevant behavior passes locally.

Khronos defines the address, byte range and index type in the
[index-binding payload](https://docs.vulkan.org/refpages/latest/refpages/source/VkBindIndexBufferIndirectCommandEXT.html).
Its [index-token mode definition](https://docs.vulkan.org/refpages/latest/refpages/source/VkIndirectCommandsIndexBufferTokenEXT.html)
specifies the binary-compatible D3D12 index-buffer-view format. These are layout
references; the GPU index-fetch implementation and its local validation are new.


The [Khronos execution-set definition](https://docs.vulkan.org/refpages/latest/refpages/source/VkIndirectExecutionSetPipelineInfoEXT.html)
and [update requirements](https://docs.vulkan.org/refpages/latest/refpages/source/vkUpdateIndirectExecutionSetPipelineEXT.html)
define initial slot zero, indirect-bindable pipelines and compatible pipeline
state. The implementation uses Mesa's existing compiled pipeline shaders and
KosmicKrisp's existing attribute bounds calculation; execution-set tests validate
GPU selection, host updates, workgroup sizes, ordering and state restoration.

[Apple's Metal feature tables](https://developer.apple.com/metal/Metal-Feature-Set-Tables.pdf)
distinguish classic sparse textures from placement-sparse buffers/textures.
These hardware capabilities are references, not evidence of an implemented
Vulkan sparse backend. The geometry implementation now reuses Mesa's shared
`src/poly` lowering unchanged, with shader variants, parameter lowering, GPU
allocation and compute/raster scheduling implemented in KosmicKrisp. The private
geometry subset has local GPU verification; storage-memory side effects and
transform feedback remain unsupported.

[Khronos geometry processing](https://docs.vulkan.org/spec/latest/chapters/geometry.html)
defines invocation order and the input/output primitive relationship. The
[generated-command requirements](https://docs.vulkan.org/refpages/latest/refpages/source/VkGeneratedCommandsInfoEXT.html)
separate layout stages from execution-set token stages; the tests cover vkd3d's
ALL_GRAPHICS layouts with narrower pipelines and enable Khronos validation.

[Apple's indirect thread-dispatch API](https://developer.apple.com/documentation/metal/mtl4computecommandencoder/dispatchthreads(indirectbuffer:))
uses `MTLDispatchThreadsIndirectArguments`, containing three grid dimensions and
three workgroup dimensions. The implementation matches the installed SDK layout.
A targeted development stress run passed 160 additional tessellation/geometry
execution-set GPU readbacks; its driver and log checksums are recorded separately
under `kosmickrisp-geometry-thread-dispatch-stress/verification.json`.
