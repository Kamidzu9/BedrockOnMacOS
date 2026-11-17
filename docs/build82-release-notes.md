# Blockintosh 0.6.7 Beta · Build 82 (draft)

0.6.7-beta build 82: a proper delete button for mc builds, native dll injection, and a heads-up on whats next for the runtime.

## What's new since build 81?

- You can finally delete minecraft builds right from the launcher. Before, the only way was revealing the build in finder and trashing it yourself. Now theres a trash button on every build card in Builds, right next to Reveal. It asks first, and tells you which profiles are using that build.

- Deleting a build only removes the game files. Your worlds, packs, enhancements, settings and sign-ins all stay put. Any profile that was using that build just picks another one, and you can reinstall the same version from Builds whenever.

- New: DLL Injection in Add-ons → Enhancements. It's separate from LeviLamina, so no loader and nothing gets patched. Add your .dll, hit play, and it gets loaded into minecraft once the game is running.

- You can flip injection on/off, turn individual dlls on or off, and pick how long to wait after the game starts (right away up to 60 seconds) for dlls that need the game fully loaded first. They load in the order listed.

- Dlls get copied into your profile for that build, so moving or deleting the original file wont break anything. Only 64-bit (x64) dlls work since minecraft is 64-bit. 32-bit and ARM dlls get turned down with the reason why.

- Activity shows whether each dll loaded or why it didnt. If a dll fails it never stops the game from launching.

## smaller updates

- Shoutout to Injectosh by NaySurGithub for the idea. Blockintosh does it natively now with its own built-in injector, so you dont need a separate app.

- Only add dlls you trust. A dll runs with full access to the game, and some servers dont allow client mods.

## coming up

- The keybind fix (every key showing up as 229 on Rosetta/x86_64) is merged into Blockintosh Wine. It ships with the next runtime, not this build.

- Blockintosh Wine 4.0 is being prepped on MetalSharp Wine 7.0, with the newer FEX and Mullion. Local builds are up and running, but it still needs signing before it can ship. This build stays on Blockintosh Wine 3.0.

- Looked into achievements. Wine doesnt send the in-game events xbox needs to unlock them, so thats on hold for now.

## requirements & beta notes

Requirements havent changed. Apple silicon and macOS 15+ are required for the launcher and FEX. GPTK 4 needs macOS 27+, GPTK 3 needs macOS 15.4+, and Mullion supports macOS 15+. Rosetta gameplay needs Rosetta installed. You need your own Minecraft for Windows license; Minecraft isnt included.

Still a beta, still not notarized. DLL injection has been tested against test programs on both FEX and Rosetta, but not with every mod out there, so results depend on the dll, your Minecraft version and your renderer. Back up important worlds before changing builds, runtimes or client mods.
