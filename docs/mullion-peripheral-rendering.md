# Mullion peripheral rendering corruption — investigation, 28 October 2026

Status: reproduced by the user; no verified renderer fix yet. This is separate
from the repeat-launch game-host fix in local Blockintosh 0.6.6 beta build 59.
This document is a local issue draft; no upstream report has been submitted.

## Observed behavior

Nearby block faces/textures stretch into long diagonal strips near the edge of
the image. The user's annotated screenshot shows it on the left of the title
screen panorama while the central UI remains recognizable. The user also
reports it in both Simple/Fancy and Vibrant Visuals modes. Those gameplay modes
were not independently captured in this investigation.

The screenshot establishes visible corruption; it does not establish whether
the fault is vertex positions, clipping, interpolation or texture sampling.
The game ships six-face `panoramahdr_*.hdr` assets and cubemap materials, so
title-screen corruption alone is not proof of broken world mesh vertices.

## Environment and evidence

- Apple M1, macOS 27.0 (from the Metal HUD).
- Licensed Minecraft Bedrock package 1.26.6005.0; title-screen version v26.60.
- MetalSharp Wine 4.0 ARM64 with its supplied FEX and Mullion binaries.
- Mullion HUD: D3D12 FL_12_2, `8018c44`. Pinned source inspected:
  `8018c44333e135ce1871b6b611a26e4c26b04524`, branch `metalsharp-2.1`.
- Local Blockintosh host integration 2 changes Wine's native loader/window
  driver; the official renderer and FEX binaries are retained.
- Disposable comparison prefix: `artifacts/fex-relaunch/prefix`.
- Annotated Metal 4 screenshot:
  `artifacts/mullion-peripheral-evidence/mullion-metal4-annotated.png`.
- Earlier repeat-launch screenshot with Game Mode On:
  `artifacts/mullion-peripheral-evidence/mullion-repeat-game-mode.png`.

## Comparisons

| Comparison | Result |
| --- | --- |
| Mullion, normal Metal 4 path | User screenshot shows diagonal stretching |
| Mullion, `MULLION_D3D12_METAL4=0` | User confirmed HUD Metal 3; distortion remains |
| FEX/VKD3D, same package and disposable prefix | User confirmed panorama looks clean |

The Metal 3 test used the packaged build 59 backend, the same game and prefix,
and the same normal presentation helper. It did not save a graphics preference.
Its actual rendering window retained the FEX Minecraft bundle identity, and
Wine and Xodus closed with status 0. The GPU trace contains no recorded GPU
fault, which does not rule out incorrect rendering.

Logs: `artifacts/mullion-peripheral-metal3-launch.log`,
`artifacts/mullion-peripheral-metal3/mullion.log`,
`artifacts/mullion-peripheral-vkd3d-control.log.gz` (compressed because VKD3D
repeated descriptor-heap warnings). After the user confirmed clean rendering,
the completed control was stopped with `wineserver -k` scoped to the disposable
prefix. Its exit status 1 reflects that controlled stop, not a spontaneous
crash; the Xodus RAM disk was ejected successfully.

## Next diagnostic boundary

The clean VKD3D comparison points toward Mullion's rendering path. It does not
identify the faulty draw or prove a particular shader/compiler defect. A further
investigation should retain Mullion's original shaders/pipeline trace and reduce
the affected draw to a small rendering test before changing shader translation.
A focused test must
fail with the supplied renderer and pass with any proposed patch; existing
swapchain and host probes do not exercise this defect.

Mullion's documented Metal 3 switch is a diagnostic comparison, not a working
fix here. D3D11-only options such as `d3d11.defuseFma` have not been applied to
this D3D12 case. No shader precision, clipping or cache setting has been changed
in the candidate to disguise the issue.

Upstream reference: [Mullion settings and issue reporting](https://github.com/dttdrv/mullion#settings).
Mullion is a separate project from DXMT; a Mullion report belongs with Mullion.
