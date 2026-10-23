# MetalFX through Wine on M1 — October 22, 2026

## Outcome

Actual NGX → MetalFX temporal upscaling works on this Apple M1 / macOS 27.0.1
with the installed complete GPTK 3.0 stack. It also works through Blockintosh's
signed `MinecraftGameHost.app`. GPTK 4 beta 3 passes on its Metal 3 backend with
the existing private-output adapter. Its Metal 4 backend timed out waiting for
the GPU; do not select that backend as a MetalFX fix on the strength of DLL
loading or successful NGX return codes.

**Minecraft's in-game Upscaling has not been unlocked.** These are synthetic
color/depth/motion submissions, not gameplay, motion quality or FPS tests.
The earlier M4 game-loader investigation remains relevant; see
[the previous audit](metal-rt-upscale-audit.md#publisher-tracing-and-real-ngx-submission-follow-up--october-20).
The M1 cannot provide acceptance for Minecraft's RT rendering path.

## Research before testing

The first sources reviewed were Apple's
[MetalFX documentation](https://developer.apple.com/documentation/metalfx),
[Game Porting Toolkit overview](https://developer.apple.com/games/game-porting-toolkit/),
and the installed Apple `artifacts/runtime/downloads/gptk-4.0-3/Read Me.rtf`.
The README explicitly documents the experimental DLSS bridge:

- Alias both `nvngx-on-metalfx.dll` and `nvngx-on-metalfx.so` as `nvngx`.
- Copy `nvngx.dll` and `nvapi64.dll` into the prefix's system32 directory.
- Enable `D3DM_ENABLE_METALFX=1` on macOS 26 or later.
- `D3DM_MTL4=0` selects GPTK 4's Metal 3 backend on macOS 27.
- DXR defaults off on M1/M2. Temporal upscaling can be tested without DXR.

This is a DLSS API translation path. It does not supply missing game motion
vectors, choose a lower internal resolution, or automatically upscale every
presented frame. The matched PE/Unix modules and framework must stay together.

NVIDIA's published [NGX API](https://github.com/NVIDIA/DLSS/blob/main/include/nvsdk_ngx.h)
also distinguishes SDK and driver-core ABIs. Our existing feature probe invokes
the driver core directly. It does **not** exercise Minecraft's embedded SDK
loader and publisher restrictions. The current
[header-only loader](https://github.com/NVIDIA/DLSS/blob/main/include/nvsdk_ngx_loader.h)
is not a replacement for that older embedded code.

[Voile's maintainers](https://github.com/Zagrios/Voile#using-a-development-build)
separately document an NGX discovery problem in their Wine integration. This
supports testing discovery independently, but does not establish that their
specific failure occurs in mcSoda. DLSSTweaks documents Minecraft compatibility,
but its [NGX hooks](https://github.com/emoose/DLSSTweaks/blob/master/src/module_hooks/nvngx.cpp)
operate on a loaded core; that is not evidence it fixes this game's prior
pre-load rejection. An attempt to link public NVIDIA SDK archives with the
local MinGW toolchain failed on MSVC runtime/linkage dependencies; no result
from that attempted SDK executable is claimed.

## Fresh measurements

Every row uses a new disposable prefix, the same source probe, synthetic
128×72 content and 256×144 output, Metal API validation, and the matched
renderer generation. Successful rows create and evaluate SuperSampling,
submit a command list, wait for a GPU fence and pass nine RGB readback points.
Zero motion and a constant input are intentional smoke-test inputs.

| Stack / entry point | Private-output adapter | Result |
| --- | --- | --- |
| GPTK 3 / Wine | enabled, not invoked | 9/9 pixels pass |
| GPTK 3 / game-host app | enabled, not invoked | 9/9 pixels pass |
| GPTK 3 / game-host app | disabled | 9/9 pixels pass |
| GPTK 4, Metal 3 / Wine | enabled, invoked | 9/9 pixels pass |
| GPTK 4, Metal 3 / game-host app | enabled, invoked | 9/9 pixels pass |
| GPTK 4, Metal 3 / game-host app + physical system32 copies | enabled, invoked | 9/9 pixels pass |
| GPTK 4, Metal 4 / game-host app | enabled | GPU fence timeout; fails |

All passing rows return NGX success (`1`) for creation/evaluation and report
center RGBA half-floats `33fd,3800,39ff,3c00`. RGB is checked within rounding
tolerance; alpha is reported, not asserted. The trace records an actual
`MTLFXTemporalScalerDescriptor` factory and scaler encode, not just DLL exports.
The native host's `BOM_GAME_HOST_STARTED` marker is present in wrapped runs.

GPTK 3 uses private output on this M1 without invoking the copy adapter. This
differs from the previous M4 measurements, which needed the adapter. Do not
apply that previous machine's storage-mode conclusion to every GPTK 3 device.
GPTK 4 Metal 3 uses shared output and invokes the existing private-output copy.
The Metal 4 timeout is a failure of this combined test, not proof of a
particular D3DMetal or adapter root cause.

GPTK 4's first and sequential repeat direct runs reported NVIDIA vendor `10de`, device `2684`; wrapped
runs reported AMD `1002`, device `66af`, including with physical system32
copies. Thus the wrapper does not prevent explicit feature submission, but
adapter discovery is a separate concern for games that gate DLSS on vendor ID.
The description remains `AMD Compatibility Mode` even in some NVIDIA-ID runs.
Do not infer a working in-game DLSS path from the vendor ID alone.

The licensed Minecraft startup test used its own new prefix and stopped after
the tracer's 60-second observation window. It created a D3D12 device, but no
NGX core verification or MetalFX factory/encode was observed. No RT world was
entered, no DXR capability was forced, and no claim about resolving the earlier
M4 publisher rejection follows. The decrypted main image existed only on
Xodus's RAM disk, which was unmounted after the run. Installed game files,
player profiles, renderer binaries and shipped app bundles were not replaced.

Raw logs and component/source hashes are under ignored
`artifacts/metalfx-20261022/`, with a `summary.json` for each GPU case. The large
Minecraft cryptography trace is diagnostic-only and is not needed to reproduce
the GPU tests.

## Reproduction

Build the existing helper:

```sh
xcrun clang++ -arch x86_64 -dynamiclib -fobjc-arc -std=c++17 \
  -Wall -Wextra -Werror -mmacosx-version-min=15.4 \
  -framework Foundation -framework Metal -framework MetalFX \
  native/metal_fx_trace.mm native/metal_fx_private_output.mm \
  -o artifacts/libNGXPrivateOutputProbe.dylib
```

Run the primary GPTK 3 control through the real game host, without the adapter:

```sh
MTL_DEBUG_LAYER=1 artifacts/launcher-python/bin/python3 scripts/probe-graphics.py \
  --backend d3dmetal-gptk3 --api d3d12 --metalfx --metalfx-feature \
  --metal-trace-library artifacts/libNGXPrivateOutputProbe.dylib \
  --game-host artifacts/MinecraftGameHost.app \
  --output artifacts/metalfx-gptk3-host
```

Omit `--game-host` for a direct Wine comparison. For GPTK 4, use
`--backend d3dmetal` and add `--metalfx-private-output`. The additional
`--metalfx-system32` option compares Apple's physical-DLL-copy instructions;
it writes only to the newly created diagnostic prefix. `--gptk4-metal4` is a
negative diagnostic on this machine, not a recommended configuration.

The host is validated against the selected Wine runtime, runtime hash, app
metadata and code signature before use. The report hashes the host as well
as the bridge components. A reused output directory removes the previous
probe report before launch so a failed child cannot reuse stale readback.

## Remaining acceptance

On an RT-capable Mac, select complete GPTK 3 and the existing opt-in game
`--metalfx` path with an isolated prefix. Capture NGX initialization, actual
scaler creation/encoding and input/output dimensions while enabling in-game
Upscaling in the same RT world. If the publisher rejection recurs, diagnose
that embedded loader before changing resolution options or adding copies.
Then test moving geometry, disocclusion, camera cuts, resizing and HUD quality,
and measure complete frames. Neither the private-output adapter nor physical
system32 copies constitute a demonstrated Minecraft loader fix.

## Follow-up: enforcing NVIDIA identity in the app host

`D3DM_VENDOR_ID=0x10de` is effective in both installed renderer generations.
It is an experimentally verified override, not one of the switches documented
in Apple's bundled README. The new explicit `--metalfx-nvidia` option also sets
`D3DM_DEVICE_ID=0x2684`, so the game receives a consistent vendor/device pair.
This is a compatibility identity, not a claim that the machine has NVIDIA
hardware. Capability queries and the actual graphics implementation remain
D3DMetal's.

Controls through the unmodified game-host app, with GPTK 4 / Metal 3:

| Override | DXGI vendor/device | Temporal GPU readback |
| --- | --- | --- |
| None | AMD `1002:66af` | 9/9 |
| Device only (`2684`) | AMD `1002:2684` | 9/9 |
| Vendor only (`10de`) | NVIDIA `10de:2684` | 9/9 |
| Both | NVIDIA `10de:2684` | 9/9 |

The finished `--metalfx-nvidia` option passes on **GPTK 3 and GPTK 4** through
`MinecraftGameHost.app`. `GetDesc`, `GetDesc1`, `GetDesc2` and `GetDesc3` all
report `10de:2684`. Both runs create a D3D12 feature-level 12_1 device and pass
the temporal MetalFX nine-point GPU readback. GPTK 3 passes without the output
adapter; GPTK 4 uses the existing output adapter. Evidence:
`artifacts/metalfx-20261022/gptk3-nvidia-option/` and
`artifacts/metalfx-20261022/gptk4-nvidia-option/`.

The human-readable description still says `AMD Compatibility Mode`. Our
standalone probe returns that description without loading Minecraft, so the
name originates below the game. In the current launcher source, the DXMT
compatibility switch selects a D3D11 renderer and disables D3D12 and the
optional AMD AGS helper. Those API/helper choices are separate from this
adapter-name string. The previous D3D11-only GPTK control also retained the
AMD description. Disabling AGS does not itself supply an NVIDIA adapter.

AMD's [FSR integration documentation](https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-temporal/)
requires renderer inputs and explicit dispatch. Reporting AMD does not enable
FSR or provide an AMD Windows driver-level scaler. A replacement upscaler would
still need an integration point into Minecraft's rendering. The existing NGX
path is the nearer target because its MetalFX submissions now pass with a
consistent NVIDIA identity.

Add `--metalfx-nvidia` to the preceding probe command. For an existing isolated
Minecraft test launch, add `--metalfx --metalfx-nvidia --game-mode` and select
`--graphics d3dmetal-gptk3`. The CLI requires `--metalfx` and the existing
explicit-prefix/complete-renderer checks. The launcher service forwards the
option through its normal sign-in and launch checks. A rebuilt native app
accepts `--metalfx-nvidia --metalfx-gptk3` as per-run arguments when pressing
Play; this also enables the existing MetalFX diagnostic mode and HUD.

Ordinary launches clear inherited vendor/device overrides, and launch logs
record both values. No saved backend preference is changed. **This resolves
the measured app-host vendor-ID problem; it does not demonstrate that
Minecraft's embedded NGX publisher restriction is fixed, or enable RT on M1.**
The next RT-capable game test should distinguish publisher rejection from
feature initialization and actual scaler encoding.

A dedicated local development app can be built at
`artifacts/Blockintosh-MetalFX-NVIDIA.app`. It uses this source workspace and
is not a portable release archive. Build and open it with:

```sh
artifacts/launcher-python/bin/python3 scripts/build-native-app.py \
  --development --metalfx-nvidia-test
open -n artifacts/Blockintosh-MetalFX-NVIDIA.app
```

This build records `BlockintoshMetalFXNvidiaTest=true` in its Info.plist and
uses a separate `dev.bedrockonmacos.launcher.metalfx-test` app identity. Every
Play action enables GPTK 3, MetalFX, NVIDIA identity and the HUD; no launch
arguments are needed. The launcher prints the selected experiment and source
workspace. A source folder chosen in Settings is preserved across relaunches,
including in the dedicated test build. The bundled build path is only a fallback
when no folder has been saved; an explicit `BOM_ROOT` override is still honored.
Before launch checks or game startup, the experiment queries the selected
backend’s `play --help` and verifies support for both experiment switches. An
older checkout produces an update/select-source message with its actual path.
This does not save a backend preference. Ordinary builds retain the existing behavior,
and explicit command-line test flags remain supported there.

Select an isolated test profile before pressing Play. The installed app was not replaced.
Native debug compilation, the candidate build, strict/deep code-signature
verification, and 69 targeted Python tests (MetalFX, graphics, game host,
launch diagnostics and launcher service) passed.

### Koels's M4 follow-up

The supplied successful in-game log reaches player spawn and exits with status
0. The reported hang was resolved after placing the development launcher in
its development folder. That report does not establish a graphics deadlock.
The same launch's child environment still has `D3DM_ENABLE_METALFX` and
`BOM_METALFX_TRACE` unset and lacks NGX overrides. It therefore does not
demonstrate a failed, enabled NVIDIA/MetalFX bridge run. The earlier test-app
filename alone did not activate the experiment; it still required launch
arguments. The dedicated build preset above removes that ambiguity.

Check the next run for the explicit MetalFX/NVIDIA configuration messages,
`D3DM_ENABLE_METALFX=1`, `D3DM_VENDOR_ID=0x10de`,
`D3DM_DEVICE_ID=0x2684`, and `nvngx,_nvngx,nvapi64=b`. Only then use NGX
loader/capability errors to diagnose the unavailable in-game Upscaling option.

The source-folder follow-up passed the native mode probe, all 23 launcher-service
tests, a release-mode development app rebuild, and strict/deep signature verification.
Koels must update his source checkout as well as the app; replacing the app alone
does not update `scripts/launcher_service.py` in his chosen source folder.

The native mode regression probe checks normal builds, explicit switches,
double-click test defaults, persisted source selection, backend switch support
and the built bundle:

```sh
xcrun swiftc -module-cache-path /private/tmp/blockintosh-metalfx-module-cache \
  native/BedrockOnMacOS/Sources/BedrockOnMacOS/LauncherMetalFX.swift \
  tests/launcher_metalfx_probe.swift -o artifacts/launcher_metalfx_probe
artifacts/launcher_metalfx_probe artifacts/Blockintosh-MetalFX-NVIDIA.app \
  artifacts/launcher-python/bin/python3
```
