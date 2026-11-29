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

- **Dungeons II (Steam, GDK).** It starts on both lanes, reads its identity, renders through D3DMetal and VKD3D-Proton,
  and calls XThreading, XGameRuntimeFeature, XSystem and XUser. It then asks for GDK API classes WineGDK doesn't
  implement and shuts down:
  - `{8ca467f7-22e8-4096-8456-bb8aa13f79d8}`, the one it stops after;
  - `{95fd18d2-74dd-4d7c-aa1b-0b51827665d6}`, interface `{026b010c-06c3-4cdd-bbcb-43f229db1cff}`;
  - `{0651aae2-4012-4077-bf84-8b9097090e2c}`.

  These need identifying (for example by tracing the static GDK library's callers in the executable) and implementing
  in WineGDK (`patches/gdk`). If one of them is the Store licence (XStore), it must answer with a real licence, as
  Windows 10 Edition does: Microsoft's licensing service issues it to the profile's account through Xodus. It is
  never assumed. WineGDK's XUser also signs in with Minecraft for Windows' MSA client ID (`0000000048183522`).
  Dungeons II has its own (`00000000497C1B94`).
- **Dungeons 1 (Steam).** Not GDK. Its executable is protected and checks ownership through the Steam client, which
  must be running in the same Wine prefix. Blockintosh doesn't provide or replace Steam. A Microsoft Store or Xbox PC
  (GDK) installation would go through WineGDK like Dungeons II.
- **Game hosts.** `MinecraftDungeons{,2}{,FEX}GameHost.app` are built by `scripts/build-game-host.py --dungeons` once
  `dungeonscontainer.icon` and `dungeons2container.icon` are in `assets/compiled-icon-cache`. Compiling them needs
  `scripts/build-icon-cache.py --icon dungeonscontainer --icon dungeons2container` on a Mac with Xcode 27. Until then
  the build skips them and the games run under Blockintosh Wine directly, without Game Mode or Cmd+Opt+Q.
