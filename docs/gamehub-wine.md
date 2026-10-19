# GameHub Wine 11 in 0.6.4

Historical notes for 0.6.4. Version 0.6.5 replaces this runtime with
[community mcSoda](mcsoda.md).

Both launchers use GameHub's Wine 11 x64 installation `10000073`
(`wine-11.0-g72ab2268eb34-dirty`). Development reads
`artifacts/runtime/containers/wine_installations/10000073`; packaging copies
that engine to `backend/runtime/wine`. The prefix storage ID `gamehub-x64`
is unchanged. A complete engine tree digest and key component hashes are pinned in
`sources.lock.json`.

The former runner and its driver build script/patches have been retired.
GameHub's own Mac driver registers D3DMetal client surfaces with Wine's normal
surface lifecycle, so its resize integration is used directly. No driver from
another Wine ABI is substituted.

The 0.6.3 HiDPI work remains: the per-profile setting, HKCU Mac Driver
`RetinaMode`, a restart of only the selected prefix when it changes, Retina
capability on app/game hosts, profile archives, Editor and shortcut propagation.
A disposable GameHub prefix reported **1440×900 → 2880×1800 → 1440×900** through
an off/on/off toggle on October 17, 2026. This verifies the transferred display
initialization independently of Minecraft.

GPTK 4 beta 3 remains the default complete graphics pair. Settings exposes
“Use Metal 3 fallback” for the purple/transparent UI seen with Metal 4 on
Golden Gate. It defaults on for macOS 27+, can be changed per profile, and
uses the same complete GPTK 4 installation. The separate GPTK 3 controls
have been removed from Settings. GameHub loads the Unix bridge
through `WINE_GPTK_LIBD3DSHARED_PATH`. The Windows D3D modules continue to use the
selected pair, without copying them permanently into a player's prefix.

## Player directories

GameHub still reports `steamuser` as the Windows login name. The launcher binds
both Explorer Shell Folders and User Shell Folders `AppData` / `Local AppData`
to the profile's existing data user before Minecraft or recovery starts:

- Follow the latest valid recovery marker when present.
- Otherwise retain `crossover` if it exists, or an existing `steamuser` folder.
- Fresh profiles use `crossover`, matching 0.6.3.

The Windows `APPDATA` environment and `SHGetFolderPath(CSIDL_APPDATA)` were both
verified to return `C:\users\crossover\AppData\Roaming` under GameHub, despite
its login name and USERPROFILE still reporting steamuser. Minecraft reads this
retained AppData location. A runner-change marker ensures wineboot completes
and the old server flushes before these user paths and HiDPI are restored. Existing trees are not renamed or linked. The earlier
non-destructive recovery still preserves legacy worlds, account boundaries,
Release/Preview separation, conflicting world versions and backups.

## Frame pacing and validation

`native/metal_frame_pacing.m` carries the native VSync/FPS logic in a separate
launcher-owned helper, using public CAMetalLayer/Objective-C methods on
WineMetalLayer only. Build with `python3 scripts/build-metal-frame-pacing.py`;
the app builder does this automatically. Explicit saved preferences inject it
for Play, Editor, shortcuts and Game Mode. See [frame pacing](frame-pacing.md).

Disposable GameHub D3D11 presentation probes measured 29.991 FPS with a 30 FPS
ceiling and 119.358 FPS with a 120 FPS ceiling, VSync off. Gameplay and input
still require a human retest of the new complete combination.

`scripts/verify-native-beta.py` verifies the relocated app, HiDPI off/on/off,
GameInput/GDK repair and D3DMetal resize diagnostics. With
`BOM_METAL_GEOMETRY_TRACE=1`, the native helper logs the actual Metal layer view
size in pixels; the resize check compares it with each Windows backbuffer size.
It does not depend on debug strings from the retired driver.

The D3DMetal native views also matched all four timed backbuffer sizes
(712×386, 1092×666, 532×316, 892×566), with HiDPI both off and on.
