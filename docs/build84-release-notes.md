# Blockintosh 0.7.0 Beta · Build 84

0.7.0-beta build 84: Minecraft Dungeons, Dungeons II and Legends join Bedrock, a new launcher look, Windows 10 Edition, one Microsoft sign-in for the Store and Xbox, Blockintosh Wine 6.0, and Blockintosh is now signed and notarized by Apple.

## What's new since build 83?

- Minecraft Dungeons, Minecraft Dungeons II and Minecraft Legends now live in the sidebar beside Bedrock, each with its own page, art and Game Mode host (with the overlay and Cmd+Opt+Q). Download them from the Microsoft Store or with Xbox Game Pass using your own account, or LOCATE a copy you already have, including Steam's. They run on the same Blockintosh Wine runtimes and renderers as Bedrock, on FEX and Rosetta. Blockintosh never changes your game folder: each launch runs from a linked copy of it.

- Steam copies of Dungeons, Dungeons II and Legends run with your own Steam client. Blockintosh finds it by going up from the game's folder (so CrossOver and other Wine bottles work without another Steam install), and asks for your Steam folder once if it can't. Steam closes when the game does.

- Minecraft Dungeons signs in to Microsoft. The endless Microsoft sign-in loop is fixed the way CrossOver fixes it, but in memory and inside the game only, so the runtime stays exactly as Apple notarized it.

- Minecraft Dungeons II launches, signs in to Xbox and plays, online included. The Gaming Runtime gained what the game needs: error reporting, game saves, persistent storage, add-on licences, and Xbox sign-in events. These changes only switch on for Dungeons games, so Bedrock runs exactly as before.

- A Mods tab for Dungeons and Dungeons II. Browse and install Dungeons mods from CurseForge, and Dungeons II mods from Nexus Mods (with your own Nexus API key, kept in Keychain; Premium downloads directly, otherwise use the website's Mod Manager Download button). Mods install into Blockintosh's data folder and are linked in at launch. Only pak mods are installed.

- Achievements and playtime for Dungeons, Dungeons II and Legends on their pages, read from your Xbox record (and Steam's playtime for Steam copies).

- A new launcher look, laid out like the Minecraft Launcher: the account and games in the sidebar, the edition's tabs across the top, and a full-width hero with the Play bar beneath. Pick a theme colour (Green, Blue, Red, Purple or Orange) or turn on Liquid Glass from the theme menu. Prefer the old look? Turn on "Classic launcher" in Settings → App & Storage; it can switch games from its rail too.

- Windows 10 Edition, as an experiment. Turn it on in Settings → Advanced compatibility to install and play the old Windows 10 Edition builds, 0.x versions included, with your own Store licence. It signs in to Xbox and runs in its own Game Mode host, with MetalFX upscaling. Most builds run on both Rosetta and FEX; some only start on Rosetta with GPTK. Each build shows its own changelog.

- LeviLamina, version by version. Choose which LeviLamina release to install, or upgrade and downgrade the one you have, and Blockintosh recommends the one that fits your Minecraft build. Your mods, config and on/off settings are kept. LeviLamina's page also has a LeviMC mod library: install client mods with the mods they depend on, each download checked before anything is written.

- Blockintosh is now signed with a Developer ID and notarized by Apple. macOS opens it like any other downloaded app: no "unidentified developer" warning and no trip to Privacy & Security to allow it. Every release is now built, signed and published automatically from the public source.

- Blockintosh Wine 6.0 for both FEX and Rosetta, now on Wine 11.22. Starting the game no longer freezes for a moment while Wine starts its programs, FEX gets fixes for rare crashes and hangs, and DLSS on FEX's VKD3D renderer is built into the runtime. The runtime and game hosts are notarized by Apple too.

- One Microsoft sign-in now covers both the Microsoft Store (your Minecraft license and downloads) and Xbox (online play, friends, Realms). No more separate Store and Xbox sign-ins or device codes.

- You need to sign in once more after updating. Your accounts show "Sign in again" in Accounts; your profiles, worlds and settings stay exactly where they are. Blockintosh doesn't read or delete your old saved sign-ins.

- Passkeys work for Microsoft sign-in. Pick "Face, fingerprint, PIN or security key" and scan the QR code with the phone that has your passkey (Bluetooth on for both; macOS asks once for Bluetooth access), or plug in a USB security key. A passkey that only lives on this Mac can't be used yet, but the same passkey synced to your iPhone can.

- Xbox sign-in now identifies the game as Minecraft for Windows, which is what Blockintosh actually runs. Before, it signed in as the Android version. Sign-in, friends, servers and Realms work the same. If Microsoft won't hand out the Windows sign-in for your account, that launch just uses the old one and the launch log says so.

- Xbox achievements, a work in progress and off by default. Turn on "Xbox achievements (experimental)" in Accounts and Blockintosh sends the game's own Xbox Live events for your account, the way Minecraft for Windows does, and Xbox grants the achievements from them. Blockintosh never makes up or changes events, so the game's own rules for cheats and add-ons still apply. When Xbox grants one, an "Achievement unlocked" card pops up over the game with a chime. Minecraft hands its events over in batches, often when you quit, so the card can show up a bit after you did the thing. Running a third-party launcher is still a gray area under Xbox's terms, so it's your call.

- Fixed the launcher wallpaper going missing after an app update. macOS can keep an old Screen Recording permission tied to the previous build; Blockintosh now spots that, clears its old entry and walks you through allowing it again.

## smaller updates

- Fanless MacBook Airs on FEX use 1.5x MetalFX upscaling, and DLSS via MetalFX runs at Performance with ray tracing, to keep them cooler.

- Dungeons games scale a fullscreen resolution to your display instead of changing its mode, so a second monitor no longer goes black. Their Settings show only MetalFX upscaling, its sharpening and the Metal HUD.

- Tabs and dropdowns now respond anywhere on them, not just on their text or arrow.

- Windows 10 Edition builds are listed once in the installation picker.

- Long sessions keep their Minecraft for Windows sign-in: Blockintosh renews it in the background while you play.

- Reset launcher now signs you out completely: it removes every saved Microsoft account, including sign-ins saved before 0.7.0, and clears the cookies of Blockintosh's own Microsoft sign-in window. Your web browsers aren't touched, and your worlds, add-ons and backups are kept.

- macOS stops asking for Keychain access after each update: Blockintosh's sign-in helpers are signed with a stable identity.

## requirements

Requirements haven't changed. Apple silicon and macOS 15+ are required for the launcher and FEX. GPTK 4 needs macOS 27+, GPTK 3 needs macOS 15.4+, and Mullion supports macOS 15+. Rosetta gameplay needs Rosetta installed. You need your own Minecraft for Windows license; Minecraft isn't included. Dungeons, Dungeons II and Legends need your own copy too, from the Microsoft Store, Xbox Game Pass or Steam.

## how it plays

Minecraft Bedrock plays stably across supported Macs on both Rosetta and FEX: singleplayer, Vibrant Visuals, Xbox sign-in, servers, Realms and joining friends all work.

## known issues

- Marketplace only lets you get free content. Purchases aren't available.

- Xbox achievements are still a work in progress.

- Some Windows 10 Edition builds only start on Rosetta with GPTK. If one won't launch on FEX or Mullion, switch the profile's runtime.

- Windows 10 Edition 0.16 through 1.0.0.16 have no mouse support. That's in the game itself, and there's no fix yet; use a controller or the keyboard.

## beta notes

Still a beta. Dungeons, Dungeons II, Legends and Windows 10 Edition are new here, so expect rough edges and send us your launch log in Discord. macOS may ask for Keychain access once after this update; signed updates after it shouldn't ask again. Back up important worlds before changing builds, runtimes or client mods.
