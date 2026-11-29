# Minecraft Dungeons and Minecraft Dungeons II

Both games run from the player's own installation, chosen with **LOCATE** on the game's Play tab, on the same Blockintosh
Wine runtimes and renderers as Bedrock (`scripts/launcher_dungeons.py`). Blockintosh never changes that folder. Each
launch runs from a mirror of it in Blockintosh's data folder (`dungeons/mirror/<game>`), made of links to the game's
files. Only these are swapped in, beside the executable:

- WineGDK's `xgameruntime.dll`, for GDK builds. Windows' DLL search would otherwise load the copy in the game's folder first.
- VKD3D-Proton's `d3d12`, `d3d12core` and `dxgi` on FEX.

Unreal starts from `Dungeons.exe`, a small bootstrap. Blockintosh runs the game itself:
`Dungeons/Binaries/Win64/Dungeons-Win64-Shipping.exe`.

| | Minecraft Dungeons | Minecraft Dungeons II |
|---|---|---|
| Engine | Unreal Engine 4, D3D11 | Unreal Engine 5.6, D3D12 (Agility SDK) |
| Rosetta | GPTK 4, GPTK 3, Mullion | GPTK 4, GPTK 3, Mullion |
| FEX | Mullion (D3D11 left on) | VKD3D-Proton or Mullion |
| Steam build | Steamworks, packed executable (`.boot`), no GDK | GDK (`MicrosoftGame.config`, `Microsoft.MinecraftDungeons2`, title `6B9DE498`) plus Steamworks |

Prefixes live in `dungeons/prefixes/<lane>/<game>/<profile>`. Xbox sign-out scrubs them like the others.

## Status (0.7.0 b84, November 2026)

- **Dungeons II (Steam, GDK).** WineGDK lacked three runtime classes Unreal's GDK layer asks for at startup.
  `patches/gdk/0008` adds them:
  - XError `{8ca467f7}`, the one the game quit after;
  - XGameProtocol `{95fd18d2}`/`{026b010c}`;
  - XPersistentLocalStorage `{f4faf4d4}`/`{d29411df}`/`{41a4e10c}`, a real folder in the prefix.

  Their layouts follow Dungeons2_linux_fix (multision). With them, the game signs in with the profile's Xbox account
  (XUserAdd succeeds) and creates its window and renderer. `{0651aae2-4012-4077-bf84-8b9097090e2c}` is XGameInvite's
  class: the game asks for it after XGameRuntimeIsFeatureAvailable says invites are there, so `patches/gdk/0009`
  reports XGameInvite as unavailable, as Dungeons2_linux_fix does.

  **Launching.** Two runtime behaviours stopped it, fixed behind switches only the Dungeons II launch sets, so
  Minecraft's runtime behaves exactly as before:
  - `patches/gdk/0010` (`WINEGDK_TITLE_APARTMENT=keep`): WineGDK joined the calling thread (Unreal's main thread) to
    COM's multithreaded apartment. Unreal's text input (`CLSID_TF_InputProcessorProfiles`) then failed to marshal,
    and the game shut down. A runtime-owned thread now holds that apartment for the process instead.
  - `patches/gdk/0011` (`WINEGDK_QUEUE_EVENTS=1`):
    - the signed-in user is announced on the title's task queue after it registers for user changes;
    - the connectivity hint is delivered on that queue;
    - `XUserAddByIdWithUiAsync` returns the signed-in account when its Xbox ID matches the one the game's PlayFab link
      names, and refuses another (error 0020 while it was a stub).

  The game then requests Xbox tokens for its PlayFab title (`b980a380.minecraft.playfabapi.com`) and Xbox Live,
  signs in with the profile's account and reaches its menu (tested on Rosetta with GPTK 4, November 2026).
  mcd2-crossover (Wanzho, MIT) documents errors seen further on under CrossOver: PlayFab request bodies (0063/0064,
  fixed there in an `XCurl.dll` shim) and 0060.

  The launch folder leaves the game's own `xgameruntime.dll` out, so only the prefix's WineGDK copy loads. The Gaming
  Runtime library also loads it from system32 by full path, and a copy beside the game had made two runtimes. PlayFab
  signs in with the Steam session (Dungeons2_linux_fix notes it), so the Steam client runs for this edition. Steam
  connects in the prefix, but the game hasn't loaded its Steam API before it stops.
  WineGDK's XUser signs in with Minecraft for Windows' MSA client ID (`0000000048183522`); Dungeons II's own is
  `00000000497C1B94`.
- **Steam editions.** The launch runs the installation's own Steam client in the game's prefix first, waits for it to
  sign in, and gives the game its app ID (`SteamAppId`, as Steam and Proton set it). The game attaches to that client
  instead of relaunching through Steam, outside Blockintosh's runtime. Steam is found by going up from the game: its
  Steam library's folder, else the Steam in the Wine prefix (bottle) the library is in. If it isn't found, PLAY asks
  for the Steam folder (LOCATE STEAM). The app ID comes from the library's `appmanifest_*.acf`, else one of that Steam's
  libraries, else the game's own (Dungeons 1672970, Dungeons II 1912410). Steam keeps its sign-in in Blockintosh's
  prefix for the game; Blockintosh never handles it. Steam closes when the game does.
- **Dungeons 1 (Steam).** Not GDK. Its executable is protected and checks ownership through the Steam client, which
  the launch starts as above. Its Microsoft sign-in (XAL, in Unreal's CEF browser) returned to Microsoft's
  `oauth20_desktop.srf` page forever: `CredEnumerateW` adds what Wine's macOS Keychain credential listing returns to the
  registry-backed credentials, and the game then started over. CodeWeavers' CrossOver fix makes that listing return 0
  by patching `advapi32.dll` on disk. Blockintosh does the same in memory, in the game only: the launch folder's
  `version.dll` (`native/dungeons_compat`) forwards to Wine's, and when loaded into `Dungeons-Win64-Shipping.exe`
  finds that internal function by CrossOver's pattern (once in Blockintosh Wine 6.0's `advapi32`) and makes it
  return 0. The runtime stays as signed, and Steam and other programs are unaffected. A Microsoft Store or Xbox PC
  (GDK) installation would go through WineGDK like Dungeons II.
- **Game hosts.** `MinecraftDungeons{,2}{,FEX}GameHost.app` are built by `scripts/build-game-host.py --dungeons` once
  `dungeonscontainer.icon` and `dungeons2container.icon` are in `assets/compiled-icon-cache`. Compiling them needs
  `scripts/build-icon-cache.py --icon dungeonscontainer --icon dungeons2container` on a Mac with Xcode 27. Until then
  the build skips them and the games run under Blockintosh Wine directly, without Game Mode or Cmd+Opt+Q.
