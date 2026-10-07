# MetalSharp / Bedrock experiment — 2026-10-07

Tested on this Apple M1 using GameHub x64 Wine 11/Rosetta, with new graphics
probe prefixes and a separate game diagnostic prefix. Player profiles and
graphics selection were not changed. D3DMetal remains the baseline.

| Test | MetalSharp v1.0 | ABI-corrected diagnostic | D3DMetal control |
| --- | --- | --- | --- |
| D3D12 12_1 creation | pass | pass | pass |
| Root CBV + DRAW signature | pass | pass | pass |
| Direct draws, GPU pixel readback | pipeline E_INVALIDARG | pass | pass |
| Root-CBV indirect draws, same pixel check | blocked at pipeline creation | fail: both samples black | pass |
| Licensed Minecraft | swapchain, then CPU access violation | graphics pipelines, then GPU device lost | existing verified baseline |

Working menus/worlds and performance have not been established. Signature
creation is a false-positive prerequisite here, not evidence of execution.

## Provenance

[Release v1.0](https://github.com/metalsharp/VKD3D-Proton-MacOS/releases/tag/v1.0):
`vkd3d-proton-macos.tar.zst`, 11,681,143 bytes, SHA256
`f1eabd729a65f0a62bcba9a3a8054bdef9895981351dc8896993a8cffa12299c`.
All bundled SHA256SUMS verified. Originals are preserved in
`artifacts/graphics-investigation/vkd3d-proton-macos`.

Tests stage matched DXGI/D3D12/Core DLLs and load bundled universal MoltenVK
directly through WINE_SONAME_LIBVULKAN. Environment:
`MVK_PRESENT_MODE=1`, `VKMT_ALLOW_NON_SINGLE_TEXEL_ALIGNMENT=1`,
`VKD3D_CONFIG=force_raw_va_cbv`.

The runtime contains capability relaxations: traces allow non-single-texel
alignment and disable unsupported stream-output behavior. Device creation does
not prove complete feature-level implementation. DGC is disabled because the
driver does not expose all required indirect shader stages.

## Confirmed legacy graphics descriptor ABI defect

Microsoft's [legacy graphics descriptor](https://learn.microsoft.com/en-us/windows/win32/api/d3d12/ns-d3d12-d3d12_graphics_pipeline_state_desc)
contains five shader bytecodes (VS/PS/DS/HS/GS), then StreamOutput at x64 offset
0x58. Mesh/amplification shaders do not extend this public legacy structure.

MetalSharp's [probe header](https://github.com/metalsharp/VKD3D-Proton-MacOS/blob/main/scripts/probes/d3d12_pso_desc_ms.h)
inserts MS and AS into the legacy descriptor and claims this is the real ABI.
Disassembly confirms its released converter reads extra bytecodes at 0x58/0x68
and StreamOutput at 0x78. All later input fields are shifted 32 bytes. Ordinary
Windows applications have stream-output/blend bytes interpreted as shaders and
pointers. This bug precedes DGC.

Minecraft originally faults at core RVA 0x794b0 in
`vkd3d_pipeline_cache_compat_from_state_desc`, reading stream-output strides.
The caller is `d3d12_pipeline_state_create` (return RVA 0x88750).

`scripts/repair-metalsharp-pso-abi.py` creates a new diagnostic bundle, requiring
the exact original core hash. It verifies and records all 34 instruction edits:
zero internal MS/AS bytecodes and read subsequent public fields 32 bytes earlier.
Internal mesh state and capability checks remain intact. `abi-repair.json`
records edits; upstream checksums remain under `UPSTREAM-SHA256SUMS`.

Original core SHA256:
`78ab917a20dbc050ba3d0def8c0241e53c90ded0a036462955108e0ef78022a8`.
Derived core SHA256:
`5f18f30c01ab9fcc9fe62291a970dee1d7ee8be47a4e0ed0dad5651015f7c4fc`.

This is a version-specific binary experiment. A maintainable fix must restore
the public legacy descriptor in the runtime's source/header and converter,
then rebuild. The extended application probe struct is not an application fix.

## Reproduce

```sh
# Output must be a new directory.
python3 scripts/repair-metalsharp-pso-abi.py \
  artifacts/graphics-investigation/vkd3d-proton-macos \
  artifacts/graphics-investigation/metalsharp-abi-repaired

MVK_PRESENT_MODE=1 VKMT_ALLOW_NON_SINGLE_TEXEL_ALIGNMENT=1 \
VKD3D_CONFIG=force_raw_va_cbv python3 scripts/probe-graphics.py \
  --backend dxvk --api d3d12 --execute-indirect --vkd3d-debug trace \
  --vkd3d-dir artifacts/graphics-investigation/metalsharp-abi-repaired \
  --dxgi-dll artifacts/graphics-investigation/metalsharp-abi-repaired/dxgi.dll \
  --vulkan-library artifacts/graphics-investigation/metalsharp-abi-repaired/libMoltenVK.dylib \
  --output artifacts/graphics-investigation/metalsharp-repaired-indirect-repeat

python3 scripts/probe-graphics.py --backend d3dmetal --api d3d12 \
  --execute-indirect --output artifacts/graphics-investigation/d3dmetal-indirect-repeat
```

`tests/graphics_indirect_probe.h` uses two 256-byte-aligned CBVs with different
colors/transforms. Direct draws change the root binding explicitly. An indirect
stream contains two 24-byte CBV-address + DRAW records. Both paths copy the render
target to readback memory and verify red on the left and green on the right.
D3DMetal passes both; corrected MetalSharp passes direct and returns black for
indirect. The probe exits nonzero if either pixel check fails.

## Game attempt and remaining work

`launch-experiment.py --experimental-vkd3d-runtime DIRECTORY` stages the external
bundle only for an explicit diagnostic prefix and x64 Wine through the existing
licensed-image RAM-disk handoff. It is not an enabled player backend.

Game tests used WinRT, native GameInput and the GDK threading delegate. The fresh
prefix also logs GDK version warnings and an unimplemented NtQueryWnfStateData
call; it is not a clean non-graphics compatibility baseline.

After ABI correction Minecraft creates many graphics pipelines, then MoltenVK
reports `kIOGPUCommandBufferCallbackErrorInvalidResource` (Metal error 9) and
vkd3d reports VK_ERROR_DEVICE_LOST / DXGI_ERROR_DEVICE_REMOVED. This error has
not been proven to share a cause with the isolated indirect failure.

Next work needs actual state-changing ExecuteIndirect implementation and a
separate invalid-resource diagnosis. Advertising more DGC stages cannot replace
the red/green indirect readback requirement. The previous conversation usefully
identified the missing operation, but signature creation can succeed without
usable DGC and proposed capability flags alone do not implement it.

Evidence under `artifacts/graphics-investigation`:

- `metalsharp-root-cbv-host`: original device/signature results and hashes.
- `metalsharp-indirect-trace`: original pipeline rejection and DGC-disabled log.
- `d3dmetal-indirect-pixels`: passing control.
- `metalsharp-repaired-indirect`: direct pass / indirect failure.
- `metalsharp-game-startup.log`, `metalsharp-game-wine.log`: original game crash.
- `metalsharp-repaired-game-startup.log`, `metalsharp-repaired-game-wine.log`: corrected attempt.

Python modules compile and the C probe builds with MinGW without warnings.
Player graphics selection remains D3DMetal.

## Welcome-screen freeze: Metal attachment and resource validation

The user confirmed that the panorama and buttons both stop updating. Metal API
validation identified a separate, concrete pipeline defect: the pipeline has
Invalid depth/stencil formats while the framebuffer uses Depth32Float_Stencil8.
VK_EXT_dynamic_rendering_unused_attachments is absent from this driver.

`native/MetalSharpCompatibility/DepthAttachmentCompatibility.mm` implements an
explicit diagnostic interposition library. It captures pipeline descriptors and
creates cached variants for framebuffer depth/stencil attachments whose pipeline
formats were omitted. Shaders and other pipeline state are preserved. Four
synchronous/asynchronous pipeline creation paths are covered. This corrects the
observed Metal mismatch without advertising additional Vulkan capabilities.

Build with `python3 scripts/build-metal-compatibility.py`. Its GPU regression
probe draws red with unused depth/stencil attachments and verifies pixel readback.
All four paths pass with Metal API validation on ARM64 and Rosetta. The output
dylib is universal and ad-hoc signed. Use it only through the explicit
`launch-experiment.py --metal-compatibility-library PATH` option, together with
the repaired experimental runtime and a separate prefix. Injection occurs in the
final Wine subprocess environment, after the licensed-image RAM-disk handoff.

`BOM_METAL_TRACE_FRAMES=1` enables optional presentation counters. They observe
both command-buffer presentation completion and CAMetalLayer drawable presentation;
the latter counts only positive presentedTime values. Minecraft still reaches
at least 60 displayed frames and subsequently fails with Metal Invalid Resource
error 9 / VK_ERROR_DEVICE_LOST. The attachment fix therefore does **not** resolve
the entire freeze.

Metal API validation also reports shader argument-buffer reflection lengths near
8 MB while an actual bound allocation is 5,324,800 bytes, with nonzero offsets.
Logging errors with `MTL_DEBUG_LAYER_ERROR_MODE=nslog` and enabling GPU shader
validation permits continued draw submission during the 90-second diagnostic.
This does not establish correctness of descriptor indexing or a playable menu.
The reflection-length warning has not been proven to cause the resource fault.

Two isolated configuration comparisons also fail with the same GPU resource
fault: `MVK_CONFIG_LIVE_CHECK_ALL_RESOURCES=1` and `MVK_CONFIG_USE_MTLHEAP=0`.
Neither is enabled in player settings. They do not substitute for correcting the
driver's resource handling or implementing root-CBV state-changing indirect draws.

Evidence:

- `metalsharp-validation-wine.log`: original depth/stencil validation assertion.
- `metalsharp-attachments-wine.log`: specialization succeeds, argument-buffer assertion next.
- `metalsharp-resources-wine.log`: API warnings logged with GPU shader validation.
- `metalsharp-frames-wine.log`: ordinary run still loses device after specialization.
- `metalsharp-live-resources-wine.log`: drawable presentation and failed lifetime workaround.
- `metalsharp-no-heaps-wine.log`: positive-time presentation counters and failed heap comparison.

These bounded game diagnostics exit through the existing 90-second tracer timeout
and eject the Xodus RAM disk. Working menu interaction and world rendering remain
unverified. Source for MetalSharp's exact modified MoltenVK/runtime is not present
in the public release/repository examined here; the local Mesa alternative and its
remaining gates are recorded in [KosmicKrisp investigation](kosmickrisp-bedrock-investigation.md).

The existing launcher graphics unit suite ran 17 tests: 10 pass, 7 fail/error
because they still expect DXMT to be available/savable. DXMT was already absent
from BACKENDS before this experiment. These stale expectations were left alone;
the suite is not reported as passing. The corrected game run timed out with exit
124 after device loss; Xodus unmounted/ejected its RAM disk successfully.
