# Arke setup and Enhancements UX

## One-time recommended settings

Arke is detected in the selected profile's managed client-mod overlay, or in a
manual installation's `mods/arke/arke.dll`. Before Play or Editor starts,
Blockintosh applies these defaults once per renderer family in the profile:

| Renderer | Recommended launch settings |
| --- | --- |
| VKD3D or Mullion (FEX or Rosetta) | RTX on; DLSS via MetalFX on; spatial scaling off |
| GPTK 3 | RTX on; DLSS via MetalFX on; spatial scaling off |
| GPTK 4 | RTX on; DLSS via MetalFX on; spatial scaling off; Metal 3 fallback on |

Other profiles are unaffected. Existing correct settings are kept. The setup
record prevents subsequent launches from overriding manual changes. CLI and
shortcut launches use the same backend policy. The previous automatic 1.75× spatial preset is corrected once to enable the real
DLSS toggle and disable spatial scaling. Explicit customizations and legacy
preferences that differ from that old preset are kept.

## First-time explanation

If settings changed, the native launcher pauses before starting Minecraft and
shows a themed sheet listing only the changes and why Arke needs them. The
profile and active renderer are identified. Continue acknowledges the explanation
and resumes the pending launch; Back acknowledges it and returns to the launcher.
Settings are already saved when the explanation appears; Back keeps them saved.

The notice remains pending across launcher restarts until acknowledged, without
reapplying defaults. FEX's VKD3D and Mullion share setup because they share profile
settings. Rosetta Mullion and each GPTK have their own setup records.
Already-correct profiles receive no notice. The sheet lists only actual changes,
including the real DLSS toggle being enabled and spatial scaling being turned
off. Existing DLSS quality and sharpening choices are kept. The list scrolls so the buttons
stay accessible. Switching profiles or builds cannot resume an older pending launch.

## Changing settings

Before the first graphics customization in a profile with Arke installed or a
previous Arke setup record, the launcher warns that changing ray tracing, DLSS,
spatial scaling, sharpening, or Metal 3 fallback can break shaders. Cancel leaves
the setting and acknowledgment untouched. Change Settings saves the warning
acknowledgment and applies the requested change. The acknowledgment is stored
per profile, so it survives restarts and is not repeated for later tweaks.

Explicit graphics settings commands, including CLI commands, opt the profile
out of further automatic defaults. This also preserves changes made before its
first Arke launch and shared GPTK settings when switching renderers. CLI commands
do not display a popup. Existing DLSS/spatial-scaling mutual exclusion still applies.

## Loading states

Enhancements uses the existing mint button style and the downloader's shared
progress ring for checking, installing, removing, and tuning. Initial status
is shown as Checking instead of incorrectly implying an optional installation
state. A small placeholder reserves the loading layout. Arke's graphics note
explains which settings apply at launch.

The Play control uses the same loading ring with the current preparation
stage beneath it. Animation respects Reduce Motion. The first-run sheet
supports keyboard Continue and Back and keeps acknowledgment errors visible.

## Validation

Backend tests cover missing Arke, manual/managed detection, partial setup,
already-correct settings, profile isolation, renderer families, stable pending
notices, acknowledgment, preserving manual changes, legacy notice migration,
customization before first launch, the one-time warning, and the running-game gate.

Live verification: launch a new Arke profile with one recommended setting off.
Check the actual changed-settings list, use Back, then Play again to confirm the
explanation is not repeated. Change a runtime setting, cancel the warning and
verify nothing changed; repeat and continue, then relaunch to confirm the choice
persists. Restart the launcher and verify later changes do not repeat the warning.
Shader/game compatibility remains subject to the selected renderer's limitations.
