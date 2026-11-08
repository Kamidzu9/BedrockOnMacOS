# Runtime selection

Current builds use **Blockintosh Wine 2.0 / MetalSharp Wine 6.0** for both
Rosetta (Wine 11.17) and FEX (Wine 11.20). Storage/CLI IDs stay `mcsoda-x64`
and `metalsharp-fex`, so existing profile prefixes and shortcuts retain their
identity. Wine prefix preparation detects the changed core and updates it
before restoring the profile’s paths and settings.

Install both signed release archives with:

```sh
python3 scripts/install-metalsharp.py
```

Automatic development downloads require the GitHub CLI and access to
https://github.com/aaf2tbz/blockintosh-wine/releases/tag/v2.0. Offline, use
`--archive Blockintosh-Wine-2.0-arm64.zip` and then
`--archive Blockintosh-Wine-2.0-x86_64.zip`. `--arch arm64` or `--arch x86_64`
selects a single lane. Each install checks its pinned archive SHA-256 and bundle
signatures, validates the sealed runtime record, and replaces the matching
runtime and hosts together, rolling back on failure.

Development locations are `artifacts/runtime/engines/blockintosh-wine-2.0-arm64`
and `-x86_64`. Packaged apps contain read-only, complete signed bundles, retain
FEX’s entitled hosts and provisioning profiles, and build Rosetta hosts against
the new x86_64 core. Update packaged runtimes by updating the complete launcher.

Rosetta uses the bundled GPTK 4 beta 3 on macOS 27+ and defaults to bundled GPTK 3
on earlier supported systems (macOS 15+). Explicit saved renderer choices remain
supported within their OS requirements. The Metal 3 fallback preference is kept.
The DirectX 11 compatibility lane uses the runtime’s matched Mullion libraries.
FEX defaults to VKD3D-Proton 5.3; Mullion remains an alternative. Each runtime
retains independent renderer preferences and prefixes; switching does not copy
worlds between them.

See [optional enhancements](optional-enhancements.md) for client mods and RTX
presets. The signed archives themselves and real-game compatibility must be
validated before distributing a release built from these changes.

## Earlier runtime investigation

The following notes describe the previous runtime snapshot.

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

- **RTX ray tracing (experimental, Mullion only):** exposes Mullion's DXR
  support and an NVIDIA adapter identity for compatible worlds/resource packs.
  VKD3D forcibly disables RTX because its unfinished Bedrock path can freeze
  world loading. The disabled control and tooltip explain this restriction.
- **DLSS via MetalFX (experimental, Mullion only):** stages Mullion's signed
  NGX core and NVAPI when the game supplies DLSS. Ray Reconstruction needs
  macOS 26; Frame Generation needs macOS 27 and game support. VKD3D forcibly
  disables DLSS while its Bedrock RTX/DLSS path remains unsupported. Saved
  Mullion preferences are retained but cannot enable either feature on VKD3D.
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

## Blockintosh Wine 1.0

The FEX runtime is now Blockintosh Wine, released on its own
([aaf2tbz/blockintosh-wine v1.0](https://github.com/aaf2tbz/blockintosh-wine/releases/tag/v1.0), private):
the signed `Blockintosh Wine.app` and the two arm64 FEX game hosts signed for it, pinned in
`sources.lock.json` (`blockintosh_wine_release`, with its SHA-256; `metalsharp_blockintosh` is its record).
Install it into a checkout with

```sh
python3 scripts/install-metalsharp.py                          # downloads it with gh
python3 scripts/install-metalsharp.py --archive <release zip>  # or a downloaded zip
```

(the launcher's Install button runs the same). It puts the runtime in
`artifacts/runtime/engines/blockintosh-wine-1.0-arm64`: the app, with `bin`, `lib`, `share`, `libexec` and
`.blockintosh-runtime.json` linked relative to it. The hosts go in `artifacts/`; they find the runtime by a relative
path and check its `ntdll.so`. A host must be signed like the runtime (Developer ID with the provisioning profile for
FEX's cross-architecture entitlement, `BOM_FEX_HOST_SIGN_IDENTITY`, `BOM_FEX_HOST_PROFILE`, `BOM_FEX_HOST_BUNDLE_ID`
in `scripts/build-game-host.py`), because the runtime's loader starts it with 4K pages; the release's hosts are.
Packaging (`build-native-app.py`, `package-native-backend.py`) copies the app in whole with relative links
(`build_runtime.stage_fex_runtime`) and leaves its signatures alone.

On VKD3D, the profile's RTX toggle turns on MoltenVK's ray tracing and DLSS renders at Performance scale
(`METALSHARP_DLSS_SCALE`, overridden by `BOM_FEX_DLSS_SCALE`). A new prefix needs no setup for DLSS: Wine's first boot
puts the signed NGX core in `system32`, and DXVK's DXGI registers it and trusts its certificate on the first launch
shown an NVIDIA GPU.

## Rebuilding (MetalSharp 5.0 integration, before Blockintosh Wine)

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
