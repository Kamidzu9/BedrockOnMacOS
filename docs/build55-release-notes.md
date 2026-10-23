# Blockintosh 0.6.5 Beta · Build 55

Update Minecraft within an existing profile, with a desktop wallpaper background
and a stable application filename.

## What’s new

- **Profiles → Minecraft version → Update or change version** installs the latest
  Store build or switches to an installed/catalogued version while keeping the
  profile’s worlds, settings, skins, packs, and account. Each profile remembers
  its selected build. New downloads are verified and prepared alongside existing
  shared builds; a failed installation keeps the previous selection.
- The launcher background mirrors the wallpaper on the window’s display,
  including the light or dark HEIC image selected by system appearance. The
  launcher follows system appearance with light cards, pale rails and dark text
  in light mode, or the existing dark cards and mint controls in dark mode.
  Wallpaper contrast adapts in both appearances to keep content readable.
- Activity’s world-loading test controls appear only when **Advanced Freeze
  Diagnostics** is enabled.
- The archive contains **Blockintosh.app**. Updated applications with an older
  Blockintosh versioned filename rename themselves on the first updated launch
  and relaunch from the new location. A pre-existing Blockintosh.app is never
  replaced. Pinned Dock entries for that exact app path receive the new URL and
  a fresh bookmark. Custom filenames, diagnostic apps, and direct shortcuts are kept.

The version remains **0.6.5-beta**; only the build number changes from 54 to 55.
The bundled mcSoda runtime and Microsoft licensing fixes from build 54 remain.

Back up important worlds before switching Minecraft versions. Worlds opened in
a newer version may not work in older versions. Release and Preview keep separate
game data. Existing direct-launch shortcuts keep their configured Minecraft
build; recreate them after changing that choice.

## Installation

Download **Blockintosh-0.6.5-build55.zip**, extract **Blockintosh.app**, and move it
to Applications. Update-enabled installations can use **Check for Updates** once
build 55 is published to the Sparkle feed. Update checks remain manual.

Apple Silicon and Rosetta are required. The launcher requires macOS 15.0+.
Minecraft requires macOS 26.4+ with bundled GPTK 4 or macOS 15.4+ with optional
GPTK 3, and your own Minecraft for Windows license. Minecraft is not included.

This is still a beta, ad-hoc signed rather than Developer ID signed or notarized.
Realms, Marketplace, sustained performance, and wider Mac compatibility remain
under testing.

Website and docs: https://blockintosh.multision.dev/

Not an official Minecraft product. Not associated with Mojang, Microsoft, or Apple.
