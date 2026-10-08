# Graphics startup investigation — 2026-10-06

2026-10-07 follow-up: [MetalSharp experiment](metalsharp-bedrock-investigation.md)
confirms 12_1 device creation, repairs a legacy graphics descriptor ABI defect,
and isolates failing root-CBV ExecuteIndirect with GPU pixel readback. The
corrected game attempt reaches graphics pipelines but loses its Metal device.
The diagnostic attachment bridge passes ARM64/Rosetta GPU tests; presentation
logging confirms frames before device loss. [KosmicKrisp source builds](kosmickrisp-bedrock-investigation.md)
now work for both architectures, and the current KosmicKrisp driver passes real
root-CBV ExecuteIndirect pixel readback through Wine/vkd3d at diagnostic feature
level 11_1. D3D12 12_1 remains blocked by tiled resources, rasterizer-ordered
views and conservative rasterization.

Release 1.26.5203.0 was tested on Apple M1 with GameHub x64 Wine 11.
The reported symptom is a white window immediately before Mojang, then exit.
DXVK/DX12 has **not** launched successfully. DXMT reached real game frame
submission after an optional helper was disabled; menu/world rendering and
sustained performance remain unverified. Preview was not tested here.

Following the owner's decision, DXVK is disabled in the Settings card and
normal service/experimental-launcher launches, including shortcuts. DXMT remains
enabled. Previously saved DXVK preferences are retained for archives/status,
but launch requests are refused with instructions to select DXMT or D3DMetal.

## Changes to the launcher

- Stage native DXGI, D3D12 and D3D12Core DLLs alongside the licensed executable
  on its temporary RAM disk. `WINEDLLPATH` alone does not load these native
  components in an existing Wine prefix. Previously a DXVK selection could
  silently use the engine's Wine graphics DLLs. Refuse collisions with game DLLs;
  never replace a player's system32 graphics DLLs.
- Disable `amd_ags_x64` for DXMT. The corrected startup trace identifies the
  access violation in AGS at RVA `0x1b50`, following DXMT adapter enumeration.
  The previous tracer misidentified this as D3D12 because Wine reused the
  unloaded DLL's address. Unload events now invalidate that attribution.
- Add `--require-d3d12` to the experimental launcher. It disables D3D11 and
  D3D10Core so a DX12 result cannot be a successful DX11 fallback. The inverse
  diagnostic is `--disable-d3d12`; these options are mutually exclusive.
- Add graphics factory/device call tracing, caller RVAs, return HRESULTs and
  `--trace-timeout` for bounded real-game diagnostics.

## Evidence

Logs are local artifacts under `artifacts/graphics-investigation`.
Device probes use newly created diagnostic prefixes with no player/account data.
Real-game tests use an isolated prefix and the existing licensed Release assets;
they do not select, change or stop a player's profile.

| Experiment | Result |
| --- | --- |
| Original DXMT real-game trace | Bedrock requests D3D12 feature level `0xc100` (12_1) twice; both return `E_NOINTERFACE`. Optional AGS then crashes before D3D11 fallback. |
| DXMT with AGS disabled | `D3D11CreateDevice` and `D3D11CreateDeviceAndSwapChain` return success at feature level 11_1. DXMT logs 2,217 submitted frames, followed by process exit 0. This is not an FPS measurement or a world-play validation. |
| Correctly staged installed DXVK/VKD3D, real game, DX11 disabled | DXVK DXGI rejects M1 because `geometryShader` is missing. `CreateDXGIFactory1` returns `E_FAIL`; process later crashes in DXGI. D3D12 device creation is not reached. |
| Engine DXGI + installed native VKD3D | Gets past adapter enumeration; instance creation fails on missing `vkGetPhysicalDeviceCooperativeMatrixPropertiesKHR` in GameHub's Wine Vulkan loader. |
| Official VKD3D-Proton 3.0.1 + GameHub Wine | Same missing entry point; verifies this is not only the installed bundle. |
| Native VKD3D + independently installed Wine 11.18 | Instance creation gets farther; device creation rejects missing transform-feedback queries. |
| Source build with optional-procedure correction | Removes the unconditional loader requirement. With the explicitly enabled no-transform-feedback diagnostic, next failure is single-texel alignment. Confirmed with GameHub and Wine 11.18. |
| Installed CrossOver MoltenVK with modern DXVK DXGI | Stock library fails DXVK's Vulkan 1.3 requirement; patched library still fails geometry support. |
| Older CrossOver Wine VKD3D builtins + engine DXGI | Creates a D3D12 API device at feature level 11_0 only. Real game still rejects its requested 12_1 twice and exits with DX11 disabled. |
| Installed macOS DXVK D3D11 without native VKD3D | Rejects requested feature levels because geometry shaders are unavailable; not a solution for DX12. |

Primary traces: `release-dxmt-crash-confirm.log`,
`release-dxmt-no-ags-startup.log`, `release-dxvk-dx12-only-startup.log`,
and `release-vkd3d-dx12-only-startup.log`.
Probe matrices and Wine logs live in `native-staging`, `vkd3d-wine-dxgi`,
`official-vkd3d-gamehub`, `vkd3d-newer-wine`, `patched-vkd3d-gamehub`,
`patched-vkd3d-newer-wine`, `crossover-vkd3d-gamehub` and `final-dx12-matrix`.

## Repeatable device probes

Requires the installed GameHub runtime/components and MinGW x64 C compiler.
The harness creates a new prefix, records DLL paths and HRESULTs, and stops only
that prefix's Wine server. A zero probe exit means **some** requested level
worked; `BEDROCK_D3D12_12_1` separately reports the game's required DX12 level.
Device creation alone does not prove swapchain, shaders, rendering or gameplay.

```sh
python3 scripts/probe-graphics.py --api d3d12 --output artifacts/graphics-investigation/dx12-repeat
python3 scripts/probe-graphics.py --backend dxvk --api d3d12 --wine-dxgi --output artifacts/graphics-investigation/vkd3d-repeat
```

Use `--wine`, `--vulkan-library`, `--vkd3d-dir` or `--builtin-dllpath` to
compare explicit external components. New reports record their paths and hashes.
The installed `vkd3d-proton-3.0.1` folder actually identifies its core as a 3.1
development build; installed folder names are not reliable provenance.

## Preserved source experiment

Official [VKD3D-Proton v3.0.1](https://github.com/HansKristian-Work/vkd3d-proton/releases/tag/v3.0.1)
source commit: `3b10bd7a7ec6a7347e616cf8bea59333afec2255`, with recursive submodules.
Official release archive SHA256:
`3cf2315522af5e43605ef6d3c41dad91387040bf97199934f3f7ab76caaa2f0c`.
The source and compiled experiment are in ignored artifacts, not shipped runtimes.

Apply `patches/vkd3d/0001-optional-cooperative-matrix-proc.patch` to treat the
extension procedure as optional. It does not provide the missing Vulkan feature.
`0002-diagnostic-without-transform-feedback.patch` requires the explicit
`BOM_VKD3D_ALLOW_NO_TRANSFORM_FEEDBACK=1` opt-in; it skips one rejection to expose
the next blocker and **does not implement stream output**. Production graphics
configuration clears this opt-in. No feature-level spoofing or relaxed-capability
runtime has been enabled for player launches.

Build from a separate checkout with MinGW, Meson, Ninja, glslang and WIDL:

```sh
meson setup build --cross-file build-win64.txt --buildtype release -Denable_tests=false -Denable_extras=false
ninja -C build
```

Pass the built `libs/d3d12/d3d12.dll` and `libs/d3d12core/d3d12core.dll` through
one `--vkd3d-dir` directory; use `--wine-dxgi --allow-no-transform-feedback`
only for the preserved diagnostic experiment.

Further DX12 work needs actual translation support for the rejected capabilities
and a compatible DXGI path. MoltenVK computes texel alignment from Metal's format
requirements; [its source](https://github.com/KhronosGroup/MoltenVK/blob/main/MoltenVK/MoltenVK/GPUObjects/MVKDevice.mm)
does not justify simply reporting single-texel support as true. Recheck the exact
12_1 device level, then test a DX12 swapchain and rendered frames before claiming
Bedrock support or benchmarking. D3DMetal remains the verified baseline.

## DXMT with a separate D3D12 component

DXMT's [upstream implementation](https://github.com/3Shain/dxmt) targets
Direct3D 10/11. A DX12 attempt therefore needs a separate D3D12 component.
The default enabled DXMT configuration remains unchanged by these diagnostics.

- **D3DMetal D3D12 + DXMT DXGI:** an isolated overlay contains only the paired
  `d3d12.dll` and `d3d12.so`, plus the explicit `libd3dshared` path. DXGI still
  identifies as DXMT. D3D12 loads, then the feature-level 12_1 creation call
  raises an access violation at address zero inside the D3DMetal path.
  Log: `dxmt-d3dmetal12-paired/dxmt-d3d12-wine.log`. An earlier incomplete
  overlay without the Unix companion failed DLL initialization; the paired test
  is the relevant result.
- **Native VKD3D 3.0.1 + DXMT DXGI:** use the source-built loader correction
  without the capability-relaxation opt-in. Native D3D12/Core load successfully,
  but device creation rejects missing transform-feedback support at every
  requested level, including 12_1. Log: `dxmt-vkd3d12/dxmt-d3d12-wine.log`.
- **Wine D3D12 + DXMT DXGI:** already tested; device creation returns
  `E_NOINTERFACE` at every level, including 12_1.

Neither hybrid reached a device, so no real-game hybrid launch or performance
claim was made. The DXMT card accurately says DirectX 11. Reproduce the paired
Metal diagnostic with:

```sh
python3 scripts/probe-graphics.py --backend dxmt --dxmt-d3d12-metal --api d3d12 --output artifacts/graphics-investigation/dxmt-d3d12-repeat
```

The native alternative uses `--backend dxmt --vkd3d-dir PATH --api d3d12`;
this explicitly overrides the normal builtin D3D12 preference only inside its
new diagnostic prefix. The probe's DXVK option remains available for isolated
diagnostics; it cannot enable DXVK for player launches.

## KosmicKrisp experiment — 2026-10-06

Tested the official Vulkan SDK **1.4.363.0** on Apple M1, macOS **26.5.2**.
The SDK was installed in copy-only mode inside
`artifacts/graphics-investigation/kosmickrisp/sdk`, without installing system
graphics components. Downloaded SDK archive SHA256:
`163431e0203c8215286a17cf393643ce6b951f77d1b4f74ab30821a1f0beb09b`.
The driver's reported build is `vulkan-sdk-1.4.363 (git-269a955c89)`.
The Vulkan loader is universal, but the bundled KosmicKrisp dylib is ARM64-only.

Native ARM64 `vulkaninfo` successfully enumerates Apple M1 with KosmicKrisp and
Vulkan 1.4.363. Its actual capability report shows:

- `geometryShader = false` and `fillModeNonSolid = false`.
- `tessellationShader = true`; this does not establish geometry-shader support.
- No `VK_EXT_transform_feedback` in the device extension list.
- Storage and uniform texel-buffer offset alignment are both 16 bytes;
  both single-texel-alignment properties are false.

| Isolated device test | Result |
| --- | --- |
| GameHub x64 Wine + bundled DXVK DXGI + KosmicKrisp loader/ICD | Driver load fails: dylib has ARM64, process needs x86_64. Factory returns `E_FAIL`. |
| GameHub ARM64EC/FEX Wine + bundled DXVK DXGI + KosmicKrisp | DXVK identifies `Apple M1 (KosmicKrisp 26.2.99)`, then skips it because `fillModeNonSolid` is missing. Factory returns `E_FAIL`. |
| GameHub ARM64EC/FEX Wine + Wine DXGI + source-built VKD3D 3.0.1 + KosmicKrisp | Factory and adapter enumeration succeed. Native D3D12 loads, but device creation rejects missing transform feedback. Every tested feature level, including 12_1, returns `E_INVALIDARG`. |

The third test uses the preserved source build with its optional-procedure
correction. The no-transform-feedback diagnostic opt-in was **not** enabled;
no capability checks were bypassed. Wine DXGI reports its fallback NVIDIA adapter
name, so that name is not evidence of the physical GPU. The forced driver
manifest and native capability report identify the KosmicKrisp path.

Each Wine test created a new diagnostic prefix without player data and stopped
only that prefix's server. No DX12 device was created, so the experiment did not
proceed to a real-game launch, rendered-frame test, or benchmark. D3DMetal remains
the baseline, and DXVK remains disabled for player launches.

Full native capability reports, Wine logs, component hashes and device summaries
are in `artifacts/graphics-investigation/kosmickrisp`. The probe now supports
`--vulkan-icd` to force and record a driver through an external loader, and
`--fex` to initialize the installed ARM64EC/FEX runtime in a new prefix.
Reproduce the FEX/DXVK test from the repository root:

```sh
KOSMIC_SDK="$PWD/artifacts/graphics-investigation/kosmickrisp/sdk/macOS"
python3 scripts/probe-graphics.py --backend dxvk --api d3d12 --fex \
  --vulkan-library "$KOSMIC_SDK/lib/libvulkan.1.4.363.dylib" \
  --vulkan-icd "$KOSMIC_SDK/share/vulkan/icd.d/libkosmickrisp_icd.json" \
  --output artifacts/graphics-investigation/kosmickrisp/fex-repeat
```

For the VKD3D comparison, add `--wine-dxgi --vkd3d-dir
artifacts/graphics-investigation/patched-vkd3d-dlls` and use a separate output
directory. Omit `--fex` to reproduce the x64 architecture rejection.


## KosmicKrisp source implementation — 2026-10-07

The current private universal driver adds real single-texel view addressing and
experimental GPU-generated root-CBV draw/indexed-draw/dispatch execution.
All 1,286 native GPU readbacks and two shader-rejection checks pass Metal and Khronos validation on ARM64/x64,
including GPU-generated vertex/index bindings, sequence indices and state snapshots.
Generated index bindings use GPU shader fetch with Vulkan 8/16/32-bit and DXGI
16/32-bit formats, verified bounds/base-vertex handling and cache isolation.
Pipeline execution sets now verify GPU pipeline selection, host updates, draw
order and shader restoration. Generated tessellation draws verify root CBVs in
control/evaluation shaders, with bound indices and generated vertex buffers.
Primitive restart for generated index bindings and generated index tokens with
tessellation/geometry remain unsupported. Geometry emulation now handles
static/dynamic output, empty output, invocations, points/lines, array layers and
tessellation input. Storage-memory side effects are explicitly rejected; transform
feedback and native Metal ICB execution remain unimplemented. ALL_GRAPHICS DGC
layouts work with narrower actual graphics pipelines.
The old texel-alignment and DGC graphics-stage Wine rejections are gone;
vkd3d now enables EXT DGC. Direct and root-CBV ExecuteIndirect red/green GPU
readback pass at explicitly requested diagnostic feature level 11_1. Both
11_1/11_0 device creation succeeds, while Bedrock's required 12_1 remains
unavailable. Sparse resources and conservative rasterization are still
missing; this diagnostic retains the explicit no-transform-feedback experiment.
See [implementation and remaining gates](kosmickrisp-bedrock-investigation.md)
for the saved patch, reproduction commands, validation evidence and limits.
The private fragment-interlock integration now also passes pixel/sample Vulkan
readbacks and single/four-sample D3D12 ROV shader execution. vkd3d reports ROV
support when `bedrock_interlock` is enabled. Typed MSL descriptor aliases preserve
image ordering through pipeline caches and generated execution sets. Pixel and
sample probes cover 163,840 memory comparisons across ARM64/x64; D3D12 checks
2,560 float values from vkd3d's unchanged ROV DXBC shaders. The feature remains
experimental and off by default. See the implementation document for the final
checksum-linked reports. The older SDK/architecture findings above describe the
pre-patch baseline.
