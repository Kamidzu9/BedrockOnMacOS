# Native Minecraft Dock icon — build 44

The Bedrock and Preview hosts already include Icon Composer assets with macOS
rounded corners and appearance variants. Wine's foreground/menu setup replaced
that icon with the game's unmasked Windows HICON, producing the square grass
block seen in the owner's Dock screenshot.

Both game-host Info.plists now opt in with `BlockintoshPreserveApplicationIcon`.
Runtime patch `0011-winemac-preserve-native-game-host-icon.patch` skips the
Windows application-icon override only when that opt-in is true. Other Wine
applications keep their existing icon behavior. Artwork is unchanged; the native
bundle remains the source of the game's Dock icon. The host bundle version is
incremented to 3. This applies to Release and Preview.

Build 44 uses derived engine `mcsoda-v0.1.2-blockintosh-fs3`, retaining all earlier
fullscreen and memory changes. Its archive, driver, full runtime tree and three
patches are pinned in `sources.lock.json`; the derived release URL is not yet
published. The local ZIP already contains the runtime.

Replace the previous app and relaunch Minecraft. A game process already running
with the old runtime retains its old Dock icon until exit. No Dock settings,
player saves or installed apps were changed by preparing this candidate.
