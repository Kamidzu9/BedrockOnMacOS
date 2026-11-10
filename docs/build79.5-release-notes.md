# Blockintosh 0.6.7 Beta · Build 79.5

0.6.7-beta build 79.5: shared worlds across runtimes, Blockintosh Wine 2.0, client mods and shader tools, automatic Arke setup, and clearer launch progress.

## What's new since build 73?

- Blockintosh Wine 2.0 is now bundled for both Rosetta and FEX, with matching game hosts and graphics files. GPTK 3 is included alongside GPTK 4, so you dont need a separate download to try it.

- Fixed Rosetta launches picking the wrong graphics folder. Play now uses the GPTK files bundled with the selected runtime.

## your worlds should stay with you

- Switching between FEX and Rosetta now uses the same worlds and add-ons for that launcher profile. Older runtime folders get brought together before you play, including saves left behind when switching to Blockintosh Wine. Separate profiles, accounts, Release and Preview still keep their own data.

- If two copies of a world are different, we keep both as separate saves. Original folders get backed up before anything moves. If two versions of an add-on conflict, the active one stays in place and the other stays in the backup. Your launch log shows where to find it.

## client mods & shaders

- Theres a new Enhancements page for the optional LeviLamina client loader, BetterRTX presets and RTX resource-pack tuning. Client mods and shader overlays stay with the selected profile, runtime and Minecraft build.

- The client loader supports Minecraft 1.26.60 Release. Other Minecraft versions need a matching loader; the launcher explains when the selected build isnt supported.

- Added experimental FEX support for Arke 0.1.0. If youre using Arke with VKD3D or Mullion, the launcher turns on RTX and DLSS via MetalFX and turns off separate spatial upscaling. With GPTK 4, it enables Metal 3 fallback instead.

- If Arke needs those settings changed, youll get a clear explanation before the game starts. The launcher remembers that youve seen it, and keeps the changes with that profile.

- RTX pack tuning keeps the original files so you can restore them. Removing a client enhancement keeps your worlds and resource packs.

## a few things that should feel better

- Play and Enhancements now show a progress ring and the current preparation step while theyre working. Checking an installation no longer briefly makes it look like nothing is installed. Animations also respect Reduce Motion.

- Closing an Arke session now stops that profiles leftover Wine helpers before cleaning up the launch. A few recognized Arke shutdown errors are kept in the logs without making a normal quit look like a failed launch. Startup and gameplay crashes still show up as errors.

## requirements & beta notes

Apple silicon and macOS 15+ are required for the launcher and FEX. Bundled GPTK 4 requires macOS 27+, GPTK 3 needs macOS 15.4+, and DXMT supports macOS 15+. Rosetta gameplay needs Rosetta installed. You need your own Minecraft for Windows license; Minecraft isnt included.

Still a beta, still not notarized. Mods, Arke and RTX presets depend on your Minecraft version and renderer. Back up important worlds before changing builds, runtimes or client mods.
