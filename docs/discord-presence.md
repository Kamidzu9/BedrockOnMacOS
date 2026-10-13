# Discord Rich Presence

Blockintosh's native launcher owns Discord activity updates. A small bundled
Python worker connects to Discord desktop's local Unix socket using the
[Discord IPC protocol](https://discord.com/developers/docs/topics/rpc#rpc-over-ipc).
It requires no Discord token, browser login, extra Python packages or changes
to Minecraft/Wine. The fixed public Application ID is `1558843816000360539`;
previously saved custom IDs are ignored.

Settings → Discord Rich Presence applies immediately across all profiles:

- **Share activity on Discord** enables or clears all Blockintosh activity.
- **Show launcher activity** shows the current launcher page and installation
  state before and after play. Turn it off to share gameplay only.
- **Share detected game activity** includes verified Singleplayer/LAN labels
  or fresh Xbox game activity such as servers and Realms. Turn it off to show
  generic Minecraft activity with the game session timer instead.

Presence includes edition/version, elapsed time, artwork and a Get Blockintosh
button. Starting Minecraft and The Editor have their own activity labels.
When no world or remote activity can be verified, it shows Playing Minecraft;
an executable alone does not establish that the player is in menus or a world.
Offline profiles work too. Xbox presence remains a separate per-profile option.
No account names, credentials, local file paths, local world names/images,
fabricated party counts or join/spectate secrets are sent. Remote server names
advertised by the game can appear when detected activity sharing is enabled.
Joining remains available through Minecraft's own Friends tab.

The worker coalesces updates to one every 15 seconds, handles fragmented IPC
frames and Discord ping/pong, checks command acknowledgements, and reconnects
after Discord closes or restarts. Turning off sharing clears immediately.
Closing the launcher closes the input pipe, clears activity and exits the
worker. If launcher snapshots stop arriving for 30 seconds, activity is hidden
until updates resume. Discord failures never block gameplay or show game-error
alerts. Settings shows the current connection state.

## Application setup

In the [Discord Developer Portal](https://discord.com/developers/applications),
open application `1558843816000360539` and use **Blockintosh** as its name; Discord
controls the displayed application name. Upload these Rich Presence art assets:

| Asset key | Artwork | Use |
| --- | --- | --- |
| `blockintosh` | Blockintosh app icon | Large image in every activity |
| `minecraft` | Minecraft Release icon | Small image while playing Release |
| `minecraft_preview` | Minecraft Preview icon | Small image while playing Preview |

These assets must be uploaded by the application owner. The integration refers
to these keys; packaging the macOS app does not upload assets to Discord.
The client secret is never needed and must never be included in the launcher.

For a live check, run Discord desktop with activity sharing enabled, then open
Blockintosh. Settings should report Connected to Discord. Inspect your profile
from another account to verify the button and artwork. Launch Release/Preview,
enter and leave a local world, and confirm the label and timer transition.
Toggle each privacy control while playing, restart Discord, and finally quit
Blockintosh to confirm activity clears. Mock IPC coverage lives in
`tests/test_launcher_discord.py`; a live account check is still required for
Discord-side application/artwork configuration.
