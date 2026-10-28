# Rosetta and experimental FEX

| Selection | CPU translation | Graphics |
| --- | --- | --- |
| Default | mcSoda / Rosetta | D3DMetal (GPTK 4 or GPTK 3), D3D11/12 |
| Optional fallback | mcSoda / Rosetta | DXMT, D3D11; D3D12 and AMD AGS disabled |
| Experimental | MetalSharp Wine 3.0 / FEX | Bundled VKD3D-Proton + MoltenVK, D3D12 |

In Settings → Runtime, enable **Use FEX (Experimental)** to try FEX/VKD3D.
Turn it off for mcSoda/Rosetta. The separate **Use DXMT fallback (Rosetta only)**
option is available with Rosetta selected. Trying FEX preserves the profile's
Rosetta renderer selection. Each runtime retains its own prefix; worlds are not
copied automatically.

Install the optional MetalSharp runtime using the launcher button, or offline:

```sh
python3 scripts/install-metalsharp.py --archive /path/to/MetalSharp-Wine-3.0-arm64.zip
```

The installer verifies the pinned release ZIP checksum and signatures, preserving
the original app bundle. Development installs use
`artifacts/runtime/engines/metalsharp-3.0`; packaged installs use the app's data
folder under `runtimes/metalsharp-3.0`.

FEX selects the bundled VKD3D, Vulkan loader and MoltenVK ICD. It checks both
VKD3D/DXVK payloads to avoid the loader falling back to Mullion, and disables
D3D11. `WINEDEBUG=-all` follows the release's VKD3D device-creation guidance.
Game Mode, GPTK/MetalFX and the x64 frame-pacing helper are unavailable on this
experimental path. Configure VSync/frame caps in-game.

## Successful run — October 28, 2026

The user reported successful gameplay using MetalSharp Wine 3.0 (Wine 11.20),
FEX and VKD3D/MoltenVK on an Apple M4 with macOS 27.2 and Minecraft 1.26.5203.0.
Local launch records confirm the FEX/VKD3D selection and clean Wine/Xodus exits:

| Launch log | Time (America/Chicago) | Wine / Xodus exit |
| --- | --- | --- |
| `launch-20261028T072131.244321Z-e3853edd.log` | 02:21–02:23 AM | 0 / 0 |
| `launch-20261028T073000.023589Z-85306c76.log` | 02:30–02:38 AM | 0 / 0 |

Prefix setup, WinRT lifecycle and D3D12 feature-level 12_1 device probes also
pass. Rosetta/DXMT creates a D3D11 device at feature level 11_1. Extended stability
and FEX Game Mode remain unverified. The earlier Mullion high-memory/rendering
failure is not fixed by these results; this integration selects VKD3D instead.
