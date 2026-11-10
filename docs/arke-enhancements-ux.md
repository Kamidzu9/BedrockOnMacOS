# Arke setup and Enhancements UX — build 79.5

The candidate includes the previous shutdown cleanup, the bundled
blockintosh-wine renderers, and the normal GPTK DXR policy. No renderer files
are changed. The native launcher has been recompiled for the new interface.

## Automatic requirements

Arke is detected in the selected runtime/profile/build's managed client-mod
overlay, or in a manual installation's `mods/arke/arke.dll`. Before Play or
Editor starts, Blockintosh applies these requirements to the current profile:

| Renderer | Required launch settings |
| --- | --- |
| VKD3D or Mullion | RTX on; DLSS via MetalFX on; separate spatial scaling off |
| GPTK 4 | Metal 3 fallback on |

Other profiles and renderers are unaffected. Existing correct settings are
kept. Requirements are enforced again at launch if changed manually. CLI and
shortcut launches use the same backend policy.

## First-time explanation

If settings changed, the native launcher pauses before starting Minecraft
and shows a themed sheet listing only the changes and why Arke needs them.
The profile and active renderer are identified. Continue acknowledges the
explanation and resumes the pending launch; Back acknowledges it and returns
to the launcher. Settings are already saved when the explanation appears.

The notice remains pending across launcher restarts until acknowledged.
VKD3D and Mullion share one acknowledgment because they use the same profile
settings. GPTK has its own explanation if its fallback needs to change.
Already-correct profiles receive no new notice. Switching profiles or builds
cannot resume an older pending launch.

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
already-correct settings, profile isolation, both renderer families, pending
notices, acknowledgment, reapplying requirements, and the running-game gate.
The native source compiles against the installed macOS 26.5 SDK. Popup
previews are rendered from the actual SwiftUI sheet and shared launcher
styles, without changing real profile settings.

Live game launches remain unverified in the sandbox. Test the new build by
opening Enhancements, then launching Arke with one required setting off.
Check the sheet's changed-settings list, use Back, then Play again to confirm
the explanation is not repeated. Shader/game compatibility remains subject
to the selected renderer's existing limitations.
