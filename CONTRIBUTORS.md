# Contributors

Blockintosh is built by its contributors. Each person keeps the copyright in
the code they wrote and licenses it to everyone under the terms in
[LICENSING.md](LICENSING.md). The Git history is the full record of who
changed what.

## Project contributors

- Mason
- Avery Felts
- koels
- riadkabashi (DLSS performance tuning for Mullion, VKD3D-Proton and FEX; the
  website's video hero and community forum)

To add yourself, include your name in this list in your pull request. Listing
is optional. Your commits credit you either way.

## Upstream projects

Blockintosh would not exist without these projects. Their licenses and the
exact code we use are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

- [BedrockOnLinux](https://github.com/Wyze3306/BedrockOnLinux) by the
  BedrockOnLinux contributors, for the Linux launcher this port started from,
  including the Xbox sign-in chain, registry writer, content handling and the
  Xodus and WineGDK fixes.
- [Xodus](https://github.com/xodus-gaming/xodus), for Microsoft Store sign-in,
  licensing, package download and decryption.
- [WineGDK](https://github.com/Weather-OS/WineGDK) and
  [GDK-Proton](https://github.com/Weather-OS/GDK-Proton) by Weather-OS, for the
  GDK, WinRT, GameInput and threading support.
- [Blockintosh Wine](https://github.com/aaf2tbz/blockintosh-wine) and
  [Mullion](https://github.com/aaf2tbz/mullion) by aaf2tbz, and the
  [MetalSharp](https://github.com/metalsharp) projects they build on, for the
  current FEX and Rosetta runtimes and Direct3D on Metal.
- [mcSoda](https://github.com/koels-net/mcsoda), for the earlier community
  Rosetta runtime recipe.
- [Wine](https://www.winehq.org), [FEX](https://github.com/FEX-Emu/FEX),
  [VKD3D-Proton](https://github.com/HansKristian-Work/vkd3d-proton),
  [DXVK](https://github.com/doitsujin/dxvk),
  [MoltenVK](https://github.com/KhronosGroup/MoltenVK) and
  [DXMT](https://github.com/3Shain/dxmt).
- Apple's Game Porting Toolkit, for D3DMetal.
- [Sparkle](https://sparkle-project.org), for app updates.
- [LeviLamina](https://github.com/LiteLDev/LeviLamina) and the LiteLDev tools,
  for the optional client mod loader, and [LeviMC](https://levimc.org) for the
  mod catalogue the LeviLamina mod library installs from, the way lip does.
- [wine-uwp](https://github.com/geoffwoollams/wine-uwp) by geoffwoollams, for
  the Wine patches behind Windows 10 Edition, with WinHTTP and
  `IXMLHTTPRequest2` fixes adapted from BedrockNative's WineGDK.

## Ideas and references

These projects inspired features but contributed no code.

- [Injectosh](https://github.com/NaySurGithub/Injectosh) by NaySurGithub, for
  the idea behind DLL injection in Add-ons → Enhancements.
- [Vanilla RTX App](https://github.com/Vanilla-RTX/Vanilla-RTX-App), the
  reference for the native Vanilla RTX tuner.
- [BetterRTX](https://bedrock.graphics/), whose presets the launcher can
  install.
- The Sense Client Figma canvas, used as a visual reference for the launcher
  redesign. No Sense Client branding or assets are used.
- The Minecraft Launcher, whose layout the 0.7.0 launcher look follows. Its
  artwork, logo and type are not used.
- [Dungeons2_linux_fix](https://github.com/multision/Dungeons2_linux_fix) and
  [mcd2-crossover](https://github.com/Wanzho/mcd2-crossover) by Wanzho, which
  documented what Minecraft Dungeons II needs from the Gaming Runtime.
- CodeWeavers' CrossOver, whose Keychain fix for Minecraft Dungeons' Microsoft
  sign-in Blockintosh applies the same way, in memory.
- [mc-w10-version-launcher](https://github.com/MCMrARM/mc-w10-version-launcher)
  by MCMrARM, for the Windows Update request format Windows 10 Edition
  downloads use.
- [CurseForge](https://www.curseforge.com) and
  [Nexus Mods](https://www.nexusmods.com), where the Dungeons and Dungeons II
  mod libraries find mods. Mods are downloaded by the player and never
  bundled.

## Testers

Thanks to everyone in the [Blockintosh Discord](https://discord.gg/GhkEQ6zz9R)
who tested beta builds and sent feedback.
