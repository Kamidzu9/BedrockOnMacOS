# Runtime selection

Settings → Runtime offers Rosetta (mcSoda) and FEX (MetalSharp Wine 5.0 / Wine
11.20). Each profile retains separate Rosetta and FEX renderer preferences and
prefixes. FEX defaults to VKD3D-Proton 5.0; Mullion is the experimental alternative.
Switching runtimes does not copy worlds between prefixes.

Build 68 uses the official MetalSharp Wine 5.0 relocatable release, which pins
Mullion `fd11e7fe4a4ed8e0aaf5c8b4f1e61a5379068521`, VKD3D-Proton-MacOS
`54537b668dad054b0bcebe7525435c84a205f014` (5.0), Wine
`fd0fa901a625d87dc4eff65a481045eb6666190e`, and FEX
`6f23d9e8e2b24a967f27234e6d5efa83e3e9566e`. All graphics libraries, FEX and
licenses come from that matched release. Its VKD3D/NGX DLLs are Wine builtin
stamped and selected through its loader's renderer routing, with explicit
builtin overrides. The older standalone VKD3D package required native-only
overrides; those are unsuitable for this archive. `force_raw_va_cbv` remains
enabled for Bedrock's indirect root-CBV draws. FEX keeps `WINEDEBUG=-all` as
required by upstream's Vulkan device-creation guidance.

Both runtimes launch through native Minecraft app hosts with separate Release
and Preview identities, game category metadata and Game Mode opt-in. The FEX
host loads the pinned ARM64 Wine core. macOS controls Game Mode activation;
bundle metadata does not prove it activated.

The shared launch path still handles licensing, GDK/threading, WinRT/pickers,
GameInput, controllers, user paths, display preferences, content migration,
treatment-cache policy, frame pacing, logging and the licensed Xodus RAM stage.
Rosetta offers GPTK 4, optional GPTK 3 and experimental D3D11 DXMT. Its graphics
and MetalFX diagnostic paths are unchanged.

## FEX advanced graphics

- **RTX ray tracing (experimental):** exposes Mullion's DXR tier 1.1 and a
  consistent NVIDIA adapter identity. Enable ray tracing in Minecraft with a
  compatible world/resource pack. This is capability exposure, not a guarantee
  that every RTX world renders correctly. Off by default. VKD3D 5.0 lists
  `DispatchRays` among its gaps, so its RTX control is unavailable.
- **DLSS via MetalFX (experimental):** stages the selected lane's signed NGX
  core and matched NVAPI, supplies an NVIDIA identity through both DXGI and
  Wine's device list, and enables the vendor extension. The game must ship and
  call DLSS. Super Resolution uses MetalFX temporal scaling; Ray Reconstruction
  needs macOS 26, and Frame Generation needs macOS 27 and the game's own support
  libraries. The launcher does not download NVIDIA game DLLs or enable features
  absent from the game. Off by default.
- **Spatial MetalFX:** Off (default), 1.5× Quality, 1.75× Balanced or 2×
  Performance on either FEX renderer. Wine automatically presents the display
  divided by the factor, and MetalFX restores native output. No Minecraft
  resolution setting is edited. Aspect-preserving rounding follows upstream.
  The driver selects the display's actual native backing scale while active,
  retaining the profile's saved HiDPI choice for Off. DLSS and spatial scaling disable each
  other when selected to avoid double upscaling.

Preferences persist per profile and apply on the next launch. Renderer, runtime
generation, scale and RTX/DLSS changes restart only the selected prefix before
launch. Config files and bridge links are created in the launch's private RAM
stage; installed game assets and immutable renderer libraries are preserved.
Disabling DLSS explicitly blocks NGX/NVAPI loading, including inherited settings.

`patches/metalsharp5/` rebases the existing native host/window/input behavior
and child-process host routing. The core also recognizes verified Blockintosh
host launches for upstream's MetalFX/display/GPU setup without writing
`.metalsharp/launch.env` into the game. Upstream now implements automatic scaling
in ntdll/win32u; the old custom display scaling patches are not layered on it.
The driver port also corrects native backing-size selection on 1× external
screens and prevents GDI from multiplying the already virtualized size again, including
HiDPI rendering when MetalFX is Off.

## Rebuilding

Fetch the `source/wine` commit pinned above into a separate checkout, apply the
two `patches/metalsharp5/*.patch` files, and download the archive in
`metalsharp5_update` from `sources.lock.json`. Then:

```sh
python3 scripts/build-metalsharp5-runtime.py --write-lock
python3 scripts/build-game-host.py --engine-root artifacts/runtime/engines/metalsharp-wine-5.0-arm64-blockintosh9 --architecture arm64
```

The recipe verifies the release archive checksum, source commit, exact patched
files and deployment configuration. It rebuilds and signs only the native Wine
core/driver, retains Apple's converter signature and every bundled license,
records hashes of the paired graphics/FEX libraries, and creates a separate
`blockintosh9` runtime. Optional `--wine-tools` reuses compatible Wine 11.20
native tools for these targets. The app bundles this runtime and matching hosts;
it rejects a stale or changed runtime.

Earlier integration evidence: [FEX host parity](fex-host-parity.md),
[graphics update](metalsharp-graphics-update.md), and [GPTK 3 RTX](gptk3-raytracing.md).

FEX hosted launches run `start.exe /exec` in the SDK-12 native Wine loader, preserving the Metal helper injection. The loader routes only the staged game executable (`BOM_GAME_HOST_TARGET`) into the verified native host; prefix helpers retain the ordinary Wine loader. The bootstrap waits for Minecraft and propagates its status before Xodus releases the RAM disk. Empty first-launch options files are left for Minecraft to initialize; native frame pacing still applies.
