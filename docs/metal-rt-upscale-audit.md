# Metal ray tracing and MetalFX audit — October 20, 2026

For the later M1 tests, actual game-host comparison and reproducible commands,
see [MetalFX through Wine on M1](metalfx-wine-m1.md). This audit's GPU
measurements below were made on M4.

## Result and limits

The local M4 supports Metal ray tracing and spatial, temporal, and temporal
denoised MetalFX APIs. The installed GPTK 4 D3DMetal renderer advertises **DXR
tier 1.1** through mcSoda's Metal 3 compatibility path. The graphics probe now
queries `D3D12_FEATURE_D3D12_OPTIONS5`; host Metal support and D3D12 feature level
12_1 alone would not establish DXR support.

Blockintosh previously did not configure Apple's experimental DLSS-to-MetalFX
bridge. The new **opt-in experimental** path provides its matched DLL/Unix
aliases and sets `D3DM_ENABLE_METALFX=1`. Both modules and NGX exports load in a
fresh mcSoda prefix. This also changes the probed vendor from AMD compatibility
mode to NVIDIA. NGX feature creation/evaluation with game buffers remains
unverified, so the bridge is not a default launcher setting.

This is **not a completed custom Minecraft ray tracer**. Neither repository
contains Minecraft's chunk meshing, RenderDragon source, DXR shaders, motion
vector generation, or HUD passes. D3DMetal is an Apple binary. Its internal
acceleration-structure policy and shaders cannot be rewritten in the Wine
window driver. **Minecraft visual fixes and 60+ FPS gameplay are unverified.**

## Code and recovery audit

Audited Blockintosh at `2003f71` and mcSoda at `2e65fdd`: local/remote branches,
stashes, reflogs, unreachable commits/text blobs, and ignored local artifact
filenames. Blockintosh has `main` and `launcher-reset`; mcSoda has `main` and
`fix-deployment-target`. Neither lists stashes. Recoverable Blockintosh objects
contain a launcher WIP stash; mcSoda's unreachable commits concern
fullscreen/display positioning. No recovered text blob matches a Metal RT
implementation. Installed RTX assets and GPTK's NGX library are present but
are not evidence of a saved custom implementation. No 19 FPS trace was found.
The user confirmed the earlier work was local and may not have been saved.
This search cannot recover unsaved work or rule out another storage location.

| Layer | Code | Responsibility |
| --- | --- | --- |
| Blockintosh | `scripts/launcher_graphics.py` | Selects a complete GPTK DLL/Unix pair |
| Launch/handoff | `scripts/launch-experiment.py`, `scripts/wine-handoff.py` | Starts Wine and stages the licensed game |
| Presentation | `native/metal_frame_pacing.m` | Layer opacity, vsync, frame cap, window/memory diagnostics |
| mcSoda driver | `work/wine/dlls/winemac.drv/d3dmetal.c`, `metal.m` | Exposes Metal devices/views/layers |
| Minecraft | Installed executable/material binaries | Owns meshes, camera, depth/motion, lighting, HUD |
| D3DMetal | Installed GPTK framework | Owns translated commands and GPU resources |
| Alternative DXMT | mcSoda `work/dxmt` | Has spatial swapchain and NGX temporal support; not the active Blockintosh renderer |

The Wine interface exposes no chunk ID, G-buffer, camera, or pre-HUD callback.
Changing layer drawable size or upscaling the final drawable cannot supply a
world-only temporal pipeline followed by a native-resolution HUD.

DXMT's local `AGENTS.md` says “AI must not be used to generate code for
contributions to this project.” Its source was inspected without modification.
The pre-existing dirty Wine tree was also preserved. No mcSoda driver change
is required for the demonstrated DXR support or DLL overlay.

| Requested diagnosis | Finding |
| --- | --- |
| Full Retina dispatch caused 19 FPS | Unknown: no previous shader or trace recovered |
| Per-frame BLAS rebuilds | Unknown inside Minecraft/D3DMetal; no launcher-owned BLAS exists |
| Bias, direction, NaN/firefly bugs | Unknown without affected shaders or a reproducible scene |
| Cutout/water/glass intersections | Unknown; the new control tests opaque triangles only |
| Synchronization defects | Unknown for game passes; control uses tracked resources and completed command buffers |
| Reversed-Z/projection/origin mismatch | Unknown for game passes; cannot infer from a Metal layer |
| Purple/transparent Simple/Fancy UI | Existing `gptk4-macos27-ui.md` documents the Metal 4 regression and Metal 3 fallback; not a proven RT shader defect |
| MetalFX bridge configuration | Missing in the previous launcher path; now explicitly testable |

## Implemented controls and experimental launch

```sh
python3 scripts/probe-metal-rt-upscale.py --frames 30
python3 scripts/probe-metal-rt-upscale.py --arch x86_64 --frames 30
python3 scripts/probe-graphics.py --backend d3dmetal --api d3d12 \
  --metalfx --output artifacts/metal-rt-upscale-probe/metalfx-bridge
```

The native control builds one opaque-triangle BLAS, compacts it, builds one
TLAS, and reuses both across a static scene. It creates one spatial scaler per
preset outside the frame loop, queries required texture usage, and uses private
textures. GPU readback checks alpha and known hit/miss colors in both input
and output. Temporal and temporal denoised APIs are support checks only.
Default output is 2880×1800; internal sizes round up at 0.67/0.58/0.50 scales.

Measured on Apple M4 / macOS 27.0.1 under x86_64/Rosetta:

| Preset | Internal size | Trace median ms | Spatial upscale median ms |
| --- | --- | --- | --- |
| Quality | 1930×1206 | 0.513 | 1.133 |
| Balanced | 1671×1044 | 0.389 | 1.091 |
| Performance | 1440×900 | 0.293 | 1.060 |

BLAS storage decreased from 640 to 528 bytes. ARM64 and x86_64 both passed all
three readback cases with no Metal API errors in the native validation logs.
Separate command-buffer GPU timestamps isolate passes after five warmup frames.
Intentional CPU waits, submission gaps, presentation and game rendering are
outside these numbers. This single-triangle control is **not gameplay FPS**.
Reports/logs, source hashes and binary hashes are under
`artifacts/metal-rt-upscale-probe/`.

The Wine probe checks bridge loading/exports, actual NGX initialization and
capability queries, and DXR. It does not call NGX feature creation/evaluation
with game textures. A temporary Wine DLL overlay aliases **both**
`nvngx-on-metalfx.dll` and `nvngx-on-metalfx.so` to `nvngx` names, pointing to
the same selected GPTK distribution. The pinned runtime and player prefix are
not rewritten. The overlay is removed when the launch returns. mcSoda's
`install-gptk-hint.sh` already creates equivalent aliases in its installer;
Blockintosh bypasses that installer when selecting its pinned GPTK runtime.

All 359 Python regression tests passed using the documented environment:
`TMPDIR=/private/tmp artifacts/launcher-python/bin/python3 -m unittest discover
-s tests`. The regression log is alongside the GPU reports. Native controls
compiled with `-Wall -Wextra -Werror` and Metal/MetalFX framework linkage for
both architectures. The ordinary system Python lacks required cryptography
dependencies, and sandboxed socket/GPU access is restricted; verification used
the bundled Python and permitted execution outside that sandbox.

For a licensed-game experiment, combine existing game/setup flags in
`scripts/launch-experiment.py` with `--graphics d3dmetal --prefix
/absolute/test-prefix --metalfx --metal-hud`. An explicit test prefix is
required. This does not change saved game options, install an RTX resource
pack, or select the game's graphics/upscale mode. Minecraft must actually make
DLSS/NGX calls. Ordinary graphics selection clears inherited MetalFX enablement.

Opening the local app with `--args --metalfx` forwards the experimental switch
when pressing Play and enables the Metal HUD for that run. This does not
persist a profile setting; reopening normally restores ordinary launch
behavior. Both complete GPTK renderer pairs are supported. Passing the local
app `--args --metalfx --metalfx-gptk3` selects the installed GPTK 3 renderer
and its own NGX bridge for that Play action, without saving a backend change.

### First Minecraft test: heap assertion during world load

The first user test reached an RTX world's player-spawn stage and then hit:

```text
The requested storage mode (MTLStorageModePrivate) is not compatible with the heap's mode (MTLStorageModeShared)
```

The launch log `launch-20261020T072854.135416Z-9853002e.log` records
`D3DM_MTL4=1` and `BOM_METAL3_FALLBACK=0`. Symbolication maps the failing
D3DMetal frames to `D3D12AccelerationStructure::GetAccelerationStructure`
and `D3D12GraphicsCommandListMPL::BuildRaytracingAccelerationStructure`.
Wine entered its debugger after the assertion; the game later exited with
SIGKILL. This is an observed AS allocation failure, not an established slow
shader/Retina rendering bottleneck. The evidence does not establish that
MetalFX evaluation caused the assertion.

New `--raytracing-build`, `--raytracing-placed`, and `--raytracing-shared`
graphics-probe options exercise actual BLAS/TLAS builds and GPU fence
completion. Committed buffers, placed default heaps, and shared placed heaps
all completed on both Metal 3 and Metal 4. These controls do not yet reproduce
the game's particular failing allocation or validate traversal/rendering.
Reports are under `artifacts/metal-rt-upscale-probe/dxr-*` (the `*-v2` placed
reports correct an earlier diagnostic cleanup bug).

The next test candidate uses Metal 3 for experimental MetalFX launches even
when the saved profile disables fallback. This is a **per-launch workaround
candidate**, not a verified game fix or proof the problem is exclusive to
Metal 4. Explicit `--gptk4-metal4` remains available for isolated comparisons.
The saved preference is unchanged. Logs now include `D3DM_ENABLE_METALFX` and
`D3DM_SUPPORT_DXR` so future captures record those switches directly.

### Second test: Metal 3 also fails; GPTK 3 allocator comparison passes

The follow-up logs `launch-20261020T073743.567252Z-7f7064b8.log` and
`launch-20261020T073917.400462Z-202e3a5a.log` confirm the same assertion with
`D3DM_MTL4=0`. Switching the backend inside GPTK 4 did not fix it.

The `--raytracing-cpu-heap` probe now triggers the same assertion in
`GetAccelerationStructure` using CPU-visible custom L0 heaps. This reproduces
the failure mechanism, but the game's exact original heap descriptors have
not been captured. A proposed metadata-only correction failed Metal validation
because the AS heap itself also must be private. That correction was removed
from source; no allocation-hook workaround is shipped.

The installed **GPTK 3.0**, with its complete matched NGX DLL/Unix pair, passes
the CPU-visible-heap BLAS/TLAS test with `MTL_DEBUG_LAYER=1`. The corresponding
GPTK 4 test asserts. GPU fence completion is verified; traversal and Minecraft
visual output remain separate acceptance work. Reproduce the passing control:

```sh
MTL_DEBUG_LAYER=1 python3 scripts/probe-graphics.py \
  --backend d3dmetal-gptk3 --api d3d12 --metalfx \
  --raytracing-build --raytracing-placed --raytracing-cpu-heap \
  --output artifacts/metal-rt-upscale-probe/dxr-cpu-heap-gptk3-metalfx
```

The next candidate is `artifacts/Blockintosh-MetalFX-GPTK3-Test.app`, opened
with `--metalfx --metalfx-gptk3`. It uses the separately installed complete
GPTK 3 distribution, not GPTK 3 files mixed into GPTK 4. The pinned mcSoda
runtime and saved backend preference remain unchanged. A successful same-world
test is still required before calling this a gameplay fix.

## Gameplay follow-up and scaler tracing

The user confirmed that the GPTK 3 compatibility build loads the RTX world.
Their six screenshots show 12–17 FPS at a HUD output size of 1800×1024,
approximately 59–82 ms GPU time, and both washed/translucent-looking surfaces
and motion ghosting. Those are remaining defects, not acceptance results.

The opt-in `BOM_METALFX_TRACE=1` diagnostic records scaler creation and actual
encode dimensions without modifying scaler inputs or rendering state. It is
enabled for experimental MetalFX launches and cleared for ordinary launches.
Its native control records successful factory/encode calls and passes texture
readback with Metal validation enabled. The packaged trace build and all 361
Python tests pass.

A controlled load of `rtx liminal space` with GPTK 3 and the bridge enabled
reproduced the washed appearance. The loaded-process memory map confirms the
trace helper and `nvngx-on-metalfx.dll`; the launch log has no scaler creation
or encode records during the observed world frames. Loading the bridge is
therefore insufficient evidence that Minecraft is using MetalFX. Internal
resolution and the reason feature creation is absent remain unresolved. The
in-game Video panel shows Upscaling greyed out while Ray Traced mode is
selected; Ray Tracing Render Distance is at its leftmost position, displayed
as 8 chunks (recommended). Thus the saved `gfx_upscaling:1` preference does
not establish feature availability in the current renderer.
The
automated UI observation also shows composited presentation and about 5 FPS;
that run is not directly comparable to the user's direct-presentation captures.
Evidence: `artifacts/metalfx-trace-game-vmmap.txt`,
`artifacts/metalfx-trace-control.log`, and launch log
`launch-20261020T075855.983961Z-06e5fdc9.log` in the application-support logs.

Further loader diagnostics on October 20 narrow the disabled-upscaling issue:

- Both complete GPTK 3 and GPTK 4 bridges return NGX success (`1`) for
  D3D12 initialization and capability retrieval. `SuperSampling.Available=1`,
  `SuperSampling.NeedsUpdatedDriver=0`, and `SuperSampling.FeatureInitResult=1`.
  Evidence: `artifacts/ngx-nvapi-gptk3/` and `artifacts/ngx-nvapi-gptk4/`.
- Setting `D3DM_DEVICE_ID=0x2684` produces the consistent NVIDIA device ID in
  the standalone probe, but the user still observes disabled Upscaling in
  the game. Staging the selected `nvngx.dll` beside the temporary game EXE
  also leaves the control disabled. Neither experiment is a gameplay fix.
- With scoped NGX logging enabled, entering `rtx liminal space` logs missing
  `_nvngx.dll` (`126`) and rejected `nvngx.dll` (`0x80092009`) for both the
  game directory and system32. These failures precede NGX initialization.
  Evidence: `artifacts/ngx-game-filtered-trace.log`. The temporary registry
  diagnostic values were restored after the game exited.
- GPTK 3's minimal NVAPI module does not provide `NvAPI_Initialize` through
  QueryInterface; GPTK 4's returns success and driver version 57602. This is
  a separate observed difference, not proof that it causes the disabled UI.

The `_nvngx` candidate exposes aliases for the same selected Apple PE/Unix
bridge pair and stages both core filenames beside the temporary EXE. It
preserves any existing game-supplied core and leaves the installed runtime
unchanged. An automated UI load of `rtx liminal space` confirmed that the
missing-file error for the staged `_nvngx.dll` changes to `0x80092009`, while
the loader still cannot initialize NGX. No MetalFX factory/encode calls occur.
Evidence: `artifacts/ngx-game-underscore-trace.log`. Thus this alias is not
a fix either. The error is `CRYPT_E_NO_MATCH`, consistent with the SDK's
cryptographic core-file checks rejecting the Wine bridge; the precise
failing cryptography API has not yet been traced. No trust-check bypass or
game-binary patch was applied. Diagnostic registry values were restored on
exit. The candidate packaging/code-sign check and 363 Python tests pass.

## Publisher tracing and real NGX submission follow-up — October 20

Two further Minecraft runs used the packaged player prefix and complete GPTK 3
stack. Both exited cleanly; all temporary logging/override registry values were
restored. Installed renderer files and app bundles were not replaced.

The first run scoped relay tracing to cryptography and NGX APIs, with Wine's
crypt/wintrust channels enabled. For each staged Apple core alias:

1. `CryptQueryObject(CERT_QUERY_OBJECT_FILE, ..., 0x400, 0x2, ...)` returns TRUE.
2. `WinVerifyTrust` with the Authenticode action returns 0 (success).
3. NGX retrieves the signer through `WTHelperGetProvSignerFromChain` /
   `WTHelperGetProvCertFromChain` and `CertGetNameStringA`; Wine resolves it to
   `Apple Inc.`.
4. NGX logs `CRYPT_E_NO_MATCH` before any bridge initialization call.

This strongly points to the embedded SDK's publisher restriction. It does not
support the earlier hypothesis that the staged bridge simply has an unreadable
signature or an untrusted chain. The system32 placeholder is a separate case:
its `CryptQueryObject` returns FALSE. Compact evidence is saved in
`artifacts/ngx-game-crypto-summary.log`; the full trace is approximately 464 MiB
and should not be pasted into reports.

The second run tried the compatibility GUID from the project's
[DLSSTweaks registry override](https://github.com/emoose/DLSSTweaks/blob/master/EnableNvidiaSigOverride.reg),
as `REG_BINARY 01` under both `HKLM\SOFTWARE\NVIDIA Corporation\Global` and
`HKLM\SYSTEM\ControlSet001\Services\nvlddmkm`. It did not change the rejection.
Both keys originally held `REG_DWORD 1`, which was restored exactly. Thus
neither existing DWORD values nor the documented binary form establish a
working loader path for this build. See `artifacts/ngx-game-override-trace.log`
and its registry backup JSON. No global trust-function replacement or signer
identity substitution was installed.

### Synthetic bridge submission

The new feature probe progresses beyond initialization: it creates a D3D12
command list, allocates NGX parameters, creates SuperSampling, uploads constant
HDR color plus depth and zero motion, evaluates, submits, waits for a fence,
and checks nine output positions. The source follows the public
[NGX parameter interface](https://github.com/NVIDIA/DLSS/blob/main/include/nvsdk_ngx_params.h).
MSVC reverses the overloaded virtual groups: Set(D3D12Resource*) is slot 1,
Set(float) slot 6, Get(D3D12Resource**) slot 9, and Get(int*) slot 11.
Resource setters/getters now round-trip exact pointers. The older capability
probe used slot 12 (unsigned-int getter); its 0/1 values were unchanged after
correcting it to the signed-int getter.

Both renderer generations reach a real MetalFX temporal factory/encode call.
However, their default output texture is shared (`MTLStorageModeShared=0`), and
MetalFX asserts that its output must have private storage. Explicitly requesting
a GPU-only custom output heap did not avoid this assertion with GPTK 3.

An experimental `BOM_METALFX_PRIVATE_OUTPUT=1` path allocates a cached private
output, temporarily assigns it during MetalFX encoding, restores the original
scaler property, and blits into the original texture on the same command buffer.
Completion handlers retain both textures across cache replacement. The adapter
does not alter input textures, scene data, or NGX core loading. It is disabled
by default, requires the trace hooks, and ordinary launches clear its flag.

With that adapter, complete GPTK 3 and GPTK 4 stacks both pass with
`MTL_DEBUG_LAYER=1`: creation/evaluation return 1, the GPU fence completes, and
nine readback points match the expected color. The center half-float RGBA is
`33fd,3800,39ff,3c00`, close to the supplied `3400,3800,3a00,3c00` within the
probe's rounding tolerance. Declaring the low-resolution motion-vector flag is
essential; without it GPTK 4 correctly fails validation because 128-wide motion
does not cover a 256-wide output.

Reproduce without touching player prefixes:

```sh
xcrun clang++ -arch x86_64 -dynamiclib -fobjc-arc -std=c++17 \
  -mmacosx-version-min=15.4 -framework Foundation -framework Metal \
  -framework MetalFX native/metal_fx_trace.mm native/metal_fx_private_output.mm \
  -o artifacts/libNGXPrivateOutputProbe.dylib
MTL_DEBUG_LAYER=1 artifacts/launcher-python-framework/bin/python3 \
  scripts/probe-graphics.py --backend d3dmetal-gptk3 --api d3d12 \
  --metalfx --metalfx-feature --metalfx-private-output \
  --metal-trace-library artifacts/libNGXPrivateOutputProbe.dylib \
  --output artifacts/ngx-feature-gptk3-final
```

Use `--backend d3dmetal` and a separate output directory for GPTK 4. The runner
records source/component hashes and returns failure if readback does not pass.
The full pacing/helper build also includes the adapter; its separate candidate
is `artifacts/ngx-private-output/libBlockintoshMetal.dylib`. Python regression:
363 tests pass, including clearing inherited private-output enablement.
The complete rebuilt helper also passes the nine-point test in
`artifacts/ngx-feature-full-helper/`. A final control with the adapter disabled
reproduces the private-output assertion and the runner reports failure in
`artifacts/ngx-feature-no-copy-control/`; the adapter is the material difference.

**Limits:** this is a one-frame constant-color smoke test, not temporal motion,
disocclusion, image-quality, world rendering, or performance verification. The
extra output copy has not been benchmarked. It proves a viable bridge submission
path after loading; Minecraft still rejects the core before that point.

The next useful loader experiment is a process-local NGX loader adapter that
recognizes the selected unmodified Apple bridge using its provenance and valid
signature, rather than pretending its signer is NVIDIA. This requires finding
and validating the embedded loader integration point. It is not implemented.
The current NVIDIA
[header-only loader](https://github.com/NVIDIA/DLSS/blob/main/include/nvsdk_ngx_loader.h)
uses `LoadLibraryW` directly, but replacing Minecraft's statically linked older
loader is a separate integration problem; dropping that header or another DLL
beside the game will not replace embedded code. Do not claim aliases, registry
values, or this synthetic adapter alone unlock the in-game Upscaling control.

## Remaining integration and acceptance work

First reproduce the affected world using Minecraft's existing DXR renderer
and the experimental NGX bridge. Record graphics mode/resource pack, internal
and output dimensions, upscale settings, CPU/GPU frame times, and a Metal
capture. Compare the same warmed-up camera path at each supported scale.
Keep the existing Metal 3 UI fallback unless a controlled comparison supports
changing it. No shader/root-cause claim follows from the reported 19 FPS alone.

A custom native pipeline requires an actual game-renderer integration exposing:

1. Chunk/submesh IDs, revisions/removals, vertex/index buffers, transforms,
   atlas/UV/material information and visibility/distance data.
2. Scene-linear color, depth, normals and motion textures, their formats and
   ownership, plus producer command queues and synchronization contracts.
3. Current/previous unjittered cameras, projection jitter injection, depth
   conventions, and world-load/camera-cut events.
4. A world completion point before HUD composition and a native-resolution
   HUD pass after upscaling.

Then implement revision-keyed BLAS caching, asynchronous static compaction,
and visible/nearby TLAS updates. Refit only when compatible with original
topology/count; rebuild when membership changes. Chunk remeshing commonly
needs a new BLAS. Retain old structures/resources until their last GPU use
finishes. Separate opaque geometry from alpha-tested intersections; water and
glass need explicit transmission handling rather than treating all
transparency as foliage. Bound rays, offset origins, normalize directions,
and reject/clamp invalid radiance before temporal accumulation.

Temporal upscaling requires real motion/depth/reactivity. For
`currentNDC - previousNDC` motion with conventional Y-up NDC, the scaler's
current-to-previous pixel mapping uses `(-inputWidth/2, +inputHeight/2)`.
Vectors already pointing to the previous pixel use `(1,1)`. Remove jitter
consistently, apply/report identical Halton(2,3) sampling offsets, match
reversed depth, and reset on cuts/resizes/world loads. Zero motion is not a
substitute for moving game geometry.

Check availability plus `supportsDevice:` for temporal denoised scaling;
otherwise use a validated denoising/temporal path or spatial fallback. The
installed SDK calls the setter `reactiveMaskTextureEnabled` (getter
`isReactiveMaskTextureEnabled`). The usage getter is `reactiveTextureUsage`
before macOS 27 and `reactiveMaskTextureUsage` on macOS 27. Deployment builds
need the corresponding availability guards. Query initialized scaler usage
requirements. Tracked resources on a correctly ordered queue need no arbitrary
extra fences; untracked heaps and cross-queue producers require explicit
ordering. A fence alone does not order independent queues.

Implement in-game debug views once these inputs exist. Measure AS updates,
lighting/denoising and upscaling separately, then the complete presented frame.
A 60 FPS acceptance result requires sustained frames within 16.67 ms in a
specified world, plus visual checks of foliage, glass, water, disocclusion,
camera cuts, HUD sharpness and resizing. These remain outstanding.

## Primary references

- Apple's bundled GPTK 4 `Read Me.rtf`, “Prepare your environment” and
  “Environment Variables”: exact aliases, `D3DM_ENABLE_METALFX`,
  `D3DM_SUPPORT_DXR` and `D3DM_MTL4` instructions.
- [MetalFX](https://developer.apple.com/documentation/metalfx): inputs and device checks.
- [Boost performance with MetalFX Upscaling](https://developer.apple.com/videos/play/wwdc2022/10103/): lifecycle, motion, jitter and placement.
- [Maximize your Metal ray tracing performance](https://developer.apple.com/videos/play/wwdc2022/10105/): build/refit and traversal optimization.
- [Your guide to Metal ray tracing](https://developer.apple.com/videos/play/wwdc2023/10128/): primitive/instance acceleration structures.
- Installed macOS SDK `MetalFX.framework/Headers` and `Metal.framework/Headers`:
  compiled Objective-C signatures and availability annotations.

## GPU-bound measurement and exhausted resolution levers — October 20

Four Metal System Trace captures of `rtx liminal space` on the complete GPTK 3
stack, attached to the live `MinecraftGameHost` process with
`xcrun xctrace record --template "Metal System Trace" --attach <pid>`. The
installed app is ad-hoc signed with no hardened runtime, so profiler attach
needs no entitlement change and no capture hook in the helper.

The game is GPU-bound, not CPU- or translation-bound. Non-overlapping union of
GPU intervals in the baseline capture:

| Channel | Busy | Share of wall |
| --- | --- | --- |
| Compute | 21.11 s | 99.7% |
| Vertex | 20.98 s | 99.1% |
| Fragment | 20.99 s | 99.1% |
| Any | 21.11 s | 99.7% |

Total CPU encoding time across all 10,255 encoders was 593 ms of 21,000 ms,
under 3%. Frame pacing, vsync, drawable waits, autorelease scoping and memory
bounding therefore cannot improve this frame rate. The earlier hypothesis that
submission gaps or full Retina dispatch caused the slowness is not supported.

Per frame the game submits a fixed 15.2 render, 9.9 compute and 5.0 blit
encoders. D3DMetal sets no debug labels, and `gpu-shader-profiler-interval` is
empty unless shader profiling is enabled, so these captures cannot attribute
cost to an individual shader.

Measured results, 20 s captures unless noted:

| Run | Drawable | Frames | FPS |
| --- | --- | --- | --- |
| Baseline | 1800x1024 | 341 / 21.0 s | 16.2 |
| `upscaling_percentage:50` | 1800x1024 | 330 | 16.5 |
| `target_resolution:0` | 1800x1024 | 330 | 16.5 |
| Manually resized window | 1209x796 | 564 | 28.2 |

**Both in-game resolution options are inert.** `upscaling_percentage` and
`target_resolution` changed neither frame rate nor the per-frame encoder census,
and Minecraft rewrote `upscaling_percentage` back to `0` on exit, so it parses
the value and normalises it away. They are gated behind the same unavailable NGX
feature as the greyed-out Upscaling control. Do not retry them as a fix. The
player's `options.txt` was restored byte-for-byte afterwards
(sha256 `66577fa31bd8f93483a4ffbca46b492aaa56a3aea3a0d2d7a4e009a1002a4348`).

**Shrinking the window does work, and scales nearly linearly with pixels.** At
52% of the baseline pixel count the frame rate rose 1.74x against a 1.92x
theoretical ceiling, about 91% of perfect scaling, so cost is dominated by
per-pixel ray and fragment work. Per-frame encoder counts were unchanged.

**Scaling `CAMetalLayer.drawableSize` does not reproduce that gain.** An
experimental `BOM_METAL_RENDER_SCALE` in `native/metal_frame_pacing.m` set the
drawable to half size from inside the existing `nextDrawable` hook. The HUD
confirmed `900x512`, but the result was 17.45 FPS at 58.21 ms GPU, no better
than baseline. The drawable is only the presentation surface; Minecraft still
renders its own targets, ray queries and acceleration structures at the window
size and blits down at the end, so only the final blit got cheaper while the
image got softer. The change was reverted and is not in the tree. A real
reduction requires the game itself to choose a smaller render resolution, which
today means a smaller window or a lower display resolution.

GPTK 3.0's HUD reports ray-tracing counters that GPTK 4 does not: with
`Draw 393` and `Dispatch 77` it showed `Ray Query 12`, `Acceleration Encoders 4`
and **`Build BVH 2` per frame**. This is the first direct evidence for the
per-frame acceleration-structure rebuilds previously listed as unknown, and it
is a cost resolution cannot reduce. Confirming whether those rebuilds are
avoidable is the next useful measurement; it needs a labelled frame capture or
shader profiling, neither of which these timing traces provide.

The washed surfaces and ghosting remain unexplained. These captures measure
cost, not correctness, and say nothing about either.
