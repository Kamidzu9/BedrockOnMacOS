# Blockintosh 0.6.5 Beta · Build 54

A Microsoft licensing compatibility fix, with the native launcher and bundled mcSoda runtime.

## Whats new

- Fixed licensing requests failing when Microsoft issues the newer sign-in ticket format. This could previously appear as an error decoding the licensing response.
- Licensing service refusals now report the HTTP status and service error instead of a generic decoding failure.
- Includes build 53’s DualShock 4 and DualSense controller support and the same bundled mcSoda runtime.

## Whats in here

- Worlds, profiles, add-ons, Release and Preview builds, and Xbox sign-in in one native macOS launcher.
- The backend and mcSoda runtime are bundled. Minecraft still comes from your own Microsoft account and license.
- Sparkle remains configured for signed updates. Update checks are manual for now.

## Before you jump in

- Apple Silicon Mac and Rosetta.
- Launcher: macOS 15.0+.
- Gameplay: macOS 26.4+ with bundled GPTK 4, or macOS 15.4+ with the optional GPTK 3 setup.
- Your own Minecraft for Windows license. Minecraft is not included.

Download `Blockintosh-0.6.5-build54.zip`, extract the app, and move it to Applications. Update-enabled builds 52 and 53 can also use Check for Updates in the launcher.

This is still a beta. Back up important worlds. Realms, Marketplace, sustained performance, and wider Mac compatibility are still being tested. This build is ad-hoc signed, not Developer ID signed or notarized; macOS may block installation.

## Downloads

- `Blockintosh-0.6.5-build54.zip`: the app.

Website and docs: https://blockintosh.multision.dev/

Not an official Minecraft product. Not associated with Mojang, Microsoft, or Apple.
