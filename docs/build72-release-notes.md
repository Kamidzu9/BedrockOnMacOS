# Blockintosh 0.6.6 Beta · Build 72

- Mac Command editing shortcuts alongside Control and clipboard sync.
- Permanent managed-profile deletion, with Keep archive instead and recovery.
- Configurable concurrent downloads, default 8 with 1/4/8/16 choices.
- Standard, Java & Bedrock bundle, and custom Store product IDs for latest
  downloads; Minecraft child selection remains subject to Microsoft licensing.
- Matched MetalSharp 5.0 FEX runtime and native Minecraft host integration.
- RTX and DLSS forcibly disabled on VKD3D, with compatibility explanations and
  tooltips. Spatial MetalFX remains available. Mullion retains experimental
  RTX/DLSS features when supported by the game.
- Bundled Vulkan driver selection and upstream shader-compilation deadlock
  workaround. Fresh-profile options and duplicate FEX host startup fixes.

Requires Apple silicon and macOS 15+ for the launcher and FEX. Rosetta gameplay
requires macOS 26.4+ with GPTK 4, or macOS 15.4+ with optional GPTK 3.

Bundle-owned licensing requires community confirmation. Regression/gameplay
suites were skipped for the final build at the owner's request. Earlier
checks are documented in the readiness record; they do not cover every
supported Mac, edition, account or world. The app is ad-hoc signed, with an
Ed25519-signed Sparkle update archive; Developer ID notarization is not included.

The prepared ZIP contains Blockintosh.app and excludes Minecraft downloads,
worlds, profile data and credentials. Publication is a separate step.
