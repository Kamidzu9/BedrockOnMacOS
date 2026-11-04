# Experimental VKD3D ray tracing

Choose the MetalSharp FEX runtime and VKD3D-Proton renderer, then enable
**RTX ray tracing · Experimental** under Advanced compatibility. Restart the
game and enable ray tracing in Minecraft with a compatible resource pack.

For this renderer, the profile toggle sets
`MVK_CONFIG_ENABLE_EXPERIMENTAL_RAY_TRACING=1` in the game process. Turning it
off sets the value to `0`. The bundled MoltenVK recognizes the spelling with
`CONFIG`; `MVK_ENABLE_EXPERIMENTAL_RAY_TRACING` is not its configuration key.
The launcher clears inherited values before applying the profile preference.

Both `VK_DRIVER_FILES` and the older `VK_ICD_FILENAMES` point at
`share/vulkan/icd.d/MoltenVK_icd.json` inside the selected bundled FEX runtime.
The manifest uses a relative path to that runtime's `lib/libMoltenVK.dylib`.
This follows the app when moved and does not depend on a separate
`~/.metalsharp` installation. Launch diagnostics record these paths and the
experimental ray tracing setting.

The matched VKD3D and MoltenVK payloads remain pinned in `sources.lock.json`.
Upstream raw packages and installation instructions are available from
[VKD3D-Proton-MacOS](https://github.com/metalsharp/VKD3D-Proton-MacOS).
Its [capability documentation](https://github.com/metalsharp/VKD3D-Proton-MacOS/blob/main/docs/features.md)
describes the experimental flag needed to expose DXR and feature level 12_2.

This enables user testing; it does not establish that Minecraft ray-traced
worlds render correctly. Tests and live game validation were skipped for this
change at the user's request.
