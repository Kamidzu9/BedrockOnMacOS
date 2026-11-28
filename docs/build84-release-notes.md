# Blockintosh 0.7.0 Beta · Build 84

DRAFT, not published. Edit freely before shipping; `news/launcher.json` carries the same text.

0.7.0-beta build 84: one Microsoft sign-in for the Store and Xbox, passkey sign-in, experimental Xbox achievements, and a wallpaper permission fix after updates.

## What's new since build 83?

- One Microsoft sign-in now covers both the Microsoft Store (your Minecraft license and downloads) and Xbox (online play, friends, Realms). No more separate Store and Xbox sign-ins or device codes.

- You need to sign in once more after updating. Your accounts show "Sign in again" in Accounts; your profiles, worlds and settings stay exactly where they are. Blockintosh doesn't read or delete your old saved sign-ins.

- Passkeys work for Microsoft sign-in. Pick "Face, fingerprint, PIN or security key" and scan the QR code with the phone that has your passkey (Bluetooth on for both; macOS asks once for Bluetooth access), or plug in a USB security key. A passkey that only lives on this Mac can't be used yet, but the same passkey synced to your iPhone can.

- Xbox sign-in now identifies the game as Minecraft for Windows, which is what Blockintosh actually runs. Before, it signed in as the Android version. Sign-in, friends, servers and Realms work the same. If Microsoft won't hand out the Windows sign-in for your account, that launch just uses the old one and the launch log says so.

- Xbox achievements, experimental and off by default. Turn on "Xbox achievements (experimental)" in Accounts and Blockintosh sends the game's own Xbox Live events for your account, the way Minecraft for Windows does, and Xbox grants the achievements from them. Blockintosh never makes up or changes events, so the game's own rules for cheats and add-ons still apply. When Xbox grants one, an "Achievement unlocked" card pops up over the game with a chime. Minecraft hands its events over in batches, often when you quit, so the card can show up a bit after you did the thing. Running a third-party launcher is still a gray area under Xbox's terms, so it's your call.

- Fixed the launcher wallpaper going missing after an app update. macOS can keep an old Screen Recording permission tied to the previous build; Blockintosh now spots that, clears its old entry and walks you through allowing it again.

## smaller updates

- Long sessions keep their Minecraft for Windows sign-in: Blockintosh renews it in the background while you play.

## requirements & beta notes

Requirements haven't changed. Apple silicon and macOS 15+ are required for the launcher and FEX. GPTK 4 needs macOS 27+, GPTK 3 needs macOS 15.4+, and Mullion supports macOS 15+. Rosetta gameplay needs Rosetta installed. You need your own Minecraft for Windows license; Minecraft isn't included.

Still a beta, still not notarized. macOS may ask for Keychain access again after this update. If sign-in gives you trouble, let us know in Discord with your launch log. Back up important worlds before changing builds, runtimes or client mods.
