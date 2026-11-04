# VKD3D RTX and DLSS release policy

Public 0.6.6 beta build 72 forcibly disables RTX and DLSS on VKD3D-Proton.
The owner confirmed that RTX triggers Bedrock world-loading freezes. This
supersedes the earlier guard-removal experiment; general upstream DXR feature
exposure does not establish Bedrock compatibility.

Both controls display Off, remain disabled, and include visible explanations
and hover tooltips. Spatial MetalFX remains available. Mullion retains its
experimental RTX and DLSS controls.

The service reports both features as off on VKD3D and rejects enable requests.
At the final Wine handoff, VKD3D sets `BOM_FEX_RTX=0`, `BOM_FEX_DLSS=0` and
`MVK_CONFIG_ENABLE_EXPERIMENTAL_RAY_TRACING=0`, disables NGX/NVAPI DLL loading,
and skips NVIDIA identity spoofing and NGX staging. Old saved preferences and
inherited feature variables cannot enable this path. Mullion preferences are
preserved for switching back.

Both `VK_DRIVER_FILES` and `VK_ICD_FILENAMES` point to the selected bundled
runtime's `share/vulkan/icd.d/MoltenVK_icd.json`. No separate `~/.metalsharp`
installation is required. The matched binaries remain pinned in
`sources.lock.json`.

The [world-loading investigation](vkd3d-world-loading.md) records the earlier
all-features-off report and upstream compilation-deadlock workaround, which
remains applied. Tests were skipped for the final restriction change at the
owner's request.
