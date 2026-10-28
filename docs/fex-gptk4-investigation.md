# GPTK 4 with MetalSharp FEX — October 28, 2026

Tested the available GPTK 4 beta 3 payload against MetalSharp Wine 4.0/FEX in a
copy of the disposable comparison prefix. Player profiles, GPTK binaries and
installed runtimes were not modified. Minecraft was not launched because GPTK
loading was not established.

## Findings

- `file` identifies GPTK's `libd3dshared.dylib`, `D3DMetal.framework` executable
  and `wine/x86_64-unix/d3d12.so` as x86_64-only Mach-O libraries.
- The installed CrossOver 26.3 GPTK `libd3dshared.dylib` is also x86_64-only.
- Native ARM64 `dlopen` rejects the GPTK library with “incompatible architecture
  (have 'x86_64', need 'arm64e, arm64e.v1, arm64, arm64')”.
- Ordinary builtin loading does not select GPTK under this FEX runner: the probe
  sees Wine's NVIDIA GTX 470 identity and creates only an 11_0 device. Feature
  level 12_1 fails. A zero probe exit status is not GPTK success.
- Loading the explicit GPTK PE path with native overrides fails at DXGI with
  Windows error 126 / NTSTATUS `c0000135`.
- With builtin overrides, Wine reports the requested GPTK path but substitutes
  its own builtin modules: the reported image sizes differ from GPTK's PE
  `SizeOfImage` values. This also yields the same 11_0-only fallback, not GPTK.

FEX's Windows-code translation does not make x86_64 macOS Mach-O libraries
loadable into a native ARM64 Wine process. This installed stack needs a matching
ARM64/ARM64EC D3DMetal implementation or an additional native-library translation
and calling bridge. A backend switch, DLL path change or architecture-directory
rename is insufficient.

The user confirmed they do not have an ARM64 GPTK build. CodeWeavers' original
[ARM64 preview announcement](https://www.codeweavers.com/blog/mjohnson/2026/7/31/crossover-preview-the-right-to-bear-arm64-on-mac)
listed D3DMetal as unavailable in that preview; this does not establish the
capabilities of every later preview. A specific newer working build would need
to be examined before using CrossOver as evidence that this combination works.

## Evidence

`artifacts/fex-gptk4-test/` retains the ordinary probe, explicit native and
explicit builtin probe source/binaries, DLL-loading logs, device logs and
`report.json`. That report records architecture output, the direct native loader
error, expected GPTK image sizes and the observed fallback results. Test Wine
sessions were stopped using only this experiment's prefix.

## Mac Gaming Uncle source audit

Inspected `enginefuture/mac-gaming-uncle` at commit
`2cd8d61e65ccb04ffcec0f85d5156b1c5ddcab12` after the repository was proposed as
an ARM64 GPTK rebuild route.

- `scripts/build-indie-wine11.sh` builds CrossOver-derived Wine and dependencies
  with `arch -x86_64`, `-arch x86_64` and an `*-macos-x86_64.tar.xz` output.
- `Sources/IndieRuntime/AppleGPTKRuntime.swift` declares the GPTK host and
  supported architectures as `x86_64`.
- `Sources/IndieRuntime/GPTKImporter.swift` imports Apple's prebuilt framework
  and shared library; its required renderer files are under `x86_64-windows`
  and `x86_64-unix`. It verifies Apple's signature and copies those files.
- `patches/wine11/0001-allow-d3dmetal-build-without-vulkan.patch` only guards
  Wine's Vulkan initialization when `SONAME_LIBVULKAN` is absent. It does not
  rebuild or translate D3DMetal.

This repository supplies a native launcher and a rebuildable Wine integration,
not source for recompiling Apple's D3DMetal framework or `libd3dshared.dylib`.
Changing the Wine build target cannot manufacture ARM64 slices of those external
binaries. No build was started because the renderer source needed for that
proposed build is absent.
