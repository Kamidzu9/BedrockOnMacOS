# MetalSharp Wine 4.0 comparison — 2026-10-28

This is a local runtime experiment. The installed Koel MetalSharp 3.0 import,
player profiles, release metadata and published packages are unchanged.

## Inputs

Upstream release: <https://github.com/metalsharp/MetalSharp-Wine/releases/tag/v4.0>

- `MetalSharp-Wine-4.0-arm64.zip`, 1,343,096,320 bytes, SHA-256
  `11ea37168b5d3b8e9c564e92243474a50656380f0d70538c477ed3ddb4c7facf`.
  The archive matches GitHub's digest, but its extracted main app and inner
  Wine loader fail `codesign --verify --strict` with an invalid arm64 signature.
  This bundle was preserved without re-signing or execution.
- `metalsharp-wine-4.0-arm64.tar.xz`, 954,950,572 bytes, SHA-256
  `88ab68b5062ccf45e6aecbeca9bc4c95809c5e39c8df392c660d7ae026786f65`.
  This official relocatable build is the fallback for the x64 game comparison.

Use the complete 4.0 runtime and its own graphics modules. No standalone
VKD3D-Proton 3.0 DLLs are staged into these sessions. 4.0 bundles the upstream
VKD3D-Proton macOS 4.5 changes and Metal Shader Converter; its internal VERSION
file identifies VKD3D-Proton `v3.0.1-485-g9dc54f2e` and DXVK
`v2.7.1-1-g8a82645`. Mullion's VERSION is `8018c44`.

## Comparison method

The runner `artifacts/metalsharp4-comparison/run.py` accepts `vkd3d` or `mullion`.
Each test receives a separate copy of the original disposable 3.0 test prefix,
including its world and saved graphics settings. Both run the installed Minecraft
release `1.26.6005.0`, normal WinRT shims, native GameInput, FEX TSO and msync.
The Metal HUD is enabled. D3D11 is disabled to require the D3D12 path.

VKD3D uses `GRAPHICS_BACKEND=vkd3d`; Mullion uses `GRAPHICS_BACKEND=dxmt`.
Inherited graphics overrides and feature forcing are cleared. Shader Converter
uses upstream defaults. No heavy trace logging is enabled during comparison.
Tests run one at a time, through the licensed Xodus RAM-disk handoff.

Prior 3.0 observations: the user confirmed menu/world rendering and movement
under VKD3D, but reported poor performance without a numerical FPS baseline.
Mullion 3.0 refused the M1 with an M3-or-later requirement. A 4.0 improvement
requires evidence from the new game sessions; release notes alone are insufficient.

## Results

The relocatable 4.0 runner and native loader/core pass executable signature
verification and report `wine-11.20-87-g6824dba8ccc (MetalSharp Wine 4.0)`.

VKD3D's actual Minecraft session logs build `9dc54f2ea21292f+` and confirms
“Metal Shader Converter bridge enabled for compute and graphics pipelines.”
Numerous game shaders fall back to SPIR-V under the runtime's shader-quirk
rules. The root-descriptor indirect-command warnings seen in 3.0 remain.
The user reports stable 60 FPS in Simple and Fancy, and 45–52 FPS in Vibrant
Visuals, about the same as 3.0 on VKD3D. No Vibrant Visuals performance
improvement was observed in this comparison. The user saved and closed the
session before the Mullion test. Game Mode was not tested.
Mullion's 4.0 session loaded
`lib/mullion/aarch64-unix/winemetal.so` and its matched Windows module, as
verified from the running game process's mapped files. The M3-only rejection
from 3.0 did not occur on this M1. The user confirmed world rendering: Simple and Fancy hold stable 60 FPS.
Vibrant Visuals drops frames; no numerical VV FPS range was supplied. The user
described performance as possibly somewhat better than 3.0, which remains an
unquantified impression. Memory remains high: the user reports Metal at
8–10 GB and the app at 10–12 GB. These are reported counters with unverified
accounting definitions and must not be summed as independent allocations. These are sequential sessions; the user saved and closed
VKD3D before Mullion started.

Reports, logs and test prefixes are under `artifacts/metalsharp4-comparison/`.

### User-observed gameplay comparison

| 4.0 renderer | Simple | Fancy | Vibrant Visuals | Memory observation |
| --- | --- | --- | --- | --- |
| VKD3D-Proton | Stable 60 FPS | Stable 60 FPS | 45–52 FPS; about the same as 3.0 | Not measured |
| Mullion | Stable 60 FPS | Stable 60 FPS | Frame drops; FPS range not supplied | Metal 8–10 GB; app 10–12 GB, as reported by user |

Mullion's M3-only startup rejection from the earlier 3.0 test is absent in this
4.0 M1 test. The user also reports high memory usage similar to their 3.0
experience. No firm claim of better VV performance or lower memory usage is
supported by these observations. No FPS ceiling above 60, extended stability,
or Game Mode benefit has been established.
