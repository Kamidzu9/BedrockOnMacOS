# GPTK 3 compatibility renderer

GPTK 3 is available under **Settings → Runtime → Rosetta**, alongside GPTK 4 and DXMT.
Choose **Install & use GPTK 3**, read Apple's license in the launcher, and agree
to download and prepare it. Download progress stays in Settings and Activity.
No browser, external installer or manual file selection is required.

The installer downloads the `d3dmetal-3.0` archive from NorseGaud/siliconcellar-renderers over HTTPS,
checks its pinned size and SHA-256, and extracts only the complete Apple
D3DMetal framework, bridge library and matching 64-bit Direct3D modules and native bridge symlinks. It
does not install the mirror's Wine engine. The source URL, digest and notice
revision are recorded in `sources.lock.json`. Pinned Apple license,
acknowledgements and readme notices are retained beside the installed renderer.
The license is for non-commercial game development, testing and evaluation on
Apple-branded systems.

Preparation validates version 3.0, required files, internal links and the
actual native macOS requirements before publishing a staged installation.
A failed download or validation does not change the selected renderer.
An interrupted or incomplete installation can be retried inside the launcher;
a replaced incomplete directory is kept with a `.previous-…` name.

The renderer is shared under Application Support/BedrockOnMacOS/runtimes/gptk-3.0.
Selection remains per profile. Installing selects GPTK 3 only after success;
the renderer buttons switch that profile between GPTK 3, included GPTK 4 and DXMT.
Choices apply to Play, Editor, preparation and newly created shortcuts and
survive profile archives. Recreate older shortcuts to update their renderer
selection and backend. The selected prefix's Wine session restarts when its
renderer changes. Worlds, accounts and video settings stay in place.

The launcher requires macOS 15+. GPTK 3 gameplay requires **macOS 15.4+**:
its included shader compiler has that Mach-O minimum. GPTK 4 gameplay retains
its **macOS 26.4+** requirement. The launch checks use the selected renderer,
including direct shortcuts. These are component requirements; testing on an
actual macOS 15.4 system remains outstanding.

DXMT also uses a macOS 15.4 gameplay gate, matching the bundled Wine runner's
deployment target. Its `winemetal.so` declares 15.0, while `ntdll.so` declares
15.4. This is a component requirement, not a gameplay validation on 15.4.
DXMT uses DirectX 11 only, so Vibrant Visuals is unavailable. Upstream DXMT's
[system requirements](https://github.com/3Shain/dxmt/wiki/Device-System-Runtime-Specifications)
allow macOS 14, but Blockintosh's Swift launcher requires macOS 15 and its Wine
runner requires 15.4. Adding GPTK 2 alone would not enable macOS 14 support.

GPTK 3 layouts without `d3d12core.dll` use their direct D3D12 implementation;
Wine's unrelated core stays disabled. The GPTK 4 Metal 3 toggle is disabled
while GPTK 3 is selected and does not change the selected generation.
