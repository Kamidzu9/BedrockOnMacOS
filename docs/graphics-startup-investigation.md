# Graphics startup investigation — 2026-10-06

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
