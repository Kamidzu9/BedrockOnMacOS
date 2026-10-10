# macOS runtime candidates — checked 2026-10-05

| Runtime | Platform / reproducibility | Actual test here |
| --- | --- | --- |
| GameHub 10000073, Wine 11 x64 | Installed native macOS x64 engine, Rosetta; installed GPTK D3DMetal | Singleplayer world, working inputs and Vibrant Visuals confirmed by owner after WinRT fixes and native Microsoft GameInput selection. FPS unmeasured. |
| [(Not)Proton 1.1.4 / CrossOver 26.3](notproton-bedrock-investigation.md), checked 2026-10-10 | Official runner patches in an isolated copy of the licensed local CrossOver installation; Rosetta, paired D3DMetal 3.0 and a second isolated 4.0b2 comparison | D3D11/D3D12 12_1 and direct/indirect GPU pixel readback pass on both renderers; gameplay/input owner-confirmed on both. About 49–50 FPS (VV Performance), versus reported baseline 60–80, but VSync on and no Game Mode patches prevent a fair performance conclusion. GameInput service hits `NtQueryWnfStateData` stub but input works. Steam integration not tested. |
| GameHub 10000074, Wine 11 ARM64EC/FEX | Installed macOS ARM64 Wine plus matching Mach-O FEX UnixLib | GDK and WinRT probes pass. Real game with new DLLs enters native syscall fault loop; stopped and RAM disk detached. Software-breakpoint run separately timed out. |
| [Gcenx Wine 11.18](https://github.com/Gcenx/macOS_Wine_builds/releases/tag/11.18) | Independent macOS x64 binary; separate workspace installation and prefix | WinRT probes pass; real game gets to graphics initialization, reports unsupported D3D feature levels using builtins, aborts with exit 3. |
| [gzimbric/wine-arm64-macos](https://github.com/gzimbric/wine-arm64-macos) | Experimental ARM64 Wine source. [Build notes](https://github.com/gzimbric/wine-arm64-macos/blob/macos-arm64/docs/macos-arm64/BUILD.md) require entitled provisioning and external FEX/DXMT integration patches that are not published. | Source reviewed; not built or game-tested. Not a portable alternative binary yet. |
| [Hangover](https://github.com/AndreRH/hangover) | ARM64 Linux and Termux releases; FEX/ARM64EC integration. Linux Unix libraries cannot serve macOS Wine. | Reviewed; not installed. |
| [tompollok/FEX](https://github.com/tompollok/FEX) | [Author report](https://github.com/FEX-Emu/FEX/issues/5817) describes macOS Wine/FEX experiments. No complete portable macOS runtime recipe established in this investigation. | Candidate only; not built or tested. |
| [Ferrum](https://github.com/PyroSoftPro/Ferrum/releases) | No release assets on the inspected releases page. | No runnable artifact tested. |

The independent Wine comparison is a Rosetta test, not a second FEX backend.
We did not substitute Android/Linux PE and Unix components into a macOS engine.
[DXMT](https://github.com/3Shain/dxmt) targets D3D10/11; it does not establish
D3D12 support for this game.

Gcenx asset: `wine-devel-11.18-osx64.tar.xz`, 190974384 bytes.
SHA256 verified against GitHub's asset digest:
`aa0ea4c82e636ae7bca2076387cb0a5affa26509ad13f119ecd0d62bd7ba6f82`.
Local executable: `artifacts/runtimes/gcenx-11.18/Wine Devel.app/Contents/Resources/wine/bin/wine`.
GStreamer.framework is already installed on this Mac.
