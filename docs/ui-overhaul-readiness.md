# UI overhaul readiness

The launcher 0.5.0 backend now covers the core profile lifecycle needed by a
redesigned launcher. The port remains a development preview: online service
coverage, account switching in-game, runtime acquisition and standalone
packaging are still incomplete. Those limits should remain visible in the
new UI until validation and implementation close them.

## Backend operations

Invoke `scripts/launcher_service.py` using argument arrays. Put `--profile ID`
and `--runtime ENGINE` before the subcommand. The Swift model supplies these
arguments, receives structured status, and retains operations until completion.
Mutations share one exclusive operation lock and refuse to run while Minecraft
is active. A busy state in the front end is helpful; backend enforcement is
required even if another window or a shortcut submits an operation.

| Operation | Result / behavior |
| --- | --- |
| `status` | JSON profiles, removedProfiles, worlds, accounts, effective identity, Store presence, graphics, installed builds and running status |
| `profile-create --name NAME` | JSON GameProfile with id, name, prefixes and managed |
| `profile-rename --name NAME` | JSON GameProfile; Default protected |
| `profile-archive --destination FILE.bomprofile` | Activity output; data for all engine/account folders; verified, private archive; no overwrite |
| `profile-restore --source FILE.bomprofile [--name NAME]` | JSON GameProfile; new UUID, Offline and fresh Store scope; prepare runtime afterward |
| `profile-remove` | JSON id/name; managed data retained under removed-profiles; select Default after success |
| `profile-recover --id ID` | JSON GameProfile; original UUID and local bindings; refuses existing destination |
| `setup --game-dir PATH [--engine ENGINE]` | Activity output; verify registrations and DLLs, install missing GameInput |
| `repair --game-dir PATH [--engine ENGINE]` | Activity output; mandatory data backup, registration/DLL verification and forced GameInput reinstall |

`removedProfiles` contains id/name records. Do not use their retained prefix
paths for play; recover first. The active profile controls worlds, runtime data
and profile account binding. The global selected account controls inherited
bindings. Xbox identity, Xodus Store credential presence and Store licensing
remain separate pieces of state. Store credential presence is not proof of an
identity match or a valid license; acquisition/launch enforce licensing.

Keep backend profile identifiers and account references stable across layout
changes. Do not infer a replacement profile/account when a direct shortcut's
configured identity is absent. Portable archive restoration intentionally does
not restore credentials or automatically select the global account.

## Verified in this increment

- 72 Python regression checks with the prepared authentication environment.
- Native Swift release compilation and ad-hoc signature verification.
- Real GameHub x64 Wine setup in isolated scratch storage.
- Data archive → fresh Offline profile → runtime setup → repair → local
  removal/recovery, preserving three fixture world files byte-for-byte.
- Repair restored deliberately damaged GDK/GameInput DLLs to original hashes
  and changed OEM registration to its expected value.
- Repair backup ZIP CRC verification and stopped scratch prefixes before cleanup.
- Regression coverage for archive scope, links, traversal, Unicode/case aliases,
  expansion bounds, empty directories, publication rollback, operation locks,
  Default protection, local account binding retention and Offline token cleanup.

No new game, license or online-service claim comes from fixture tests. The
native main window was observed, but its automation pipe closed on the Profiles
page click. Button/dialog interactions and Finder Open With still need
interactive checks.

## Remaining work

The README keeps the full port checklist. Before claiming feature parity or
shipping a standalone release, close these concrete gaps:

- Owner validation of second-account/global/pinned/Offline switching, Store/Xbox
  identity alignment, new-profile play, Preview/historical acquisition,
  Friends/Realms/invites/Marketplace and repeated shutdown/crash recovery.
- Recorded frame-limit/VSync measurements and sustained frame pacing.
- Interactive archive/restore/removal/recovery/repair, content round-trips,
  Finder file opening and actual direct/Steam shortcut launches.
- Reversible storage relocation and full corrupted-prefix rebuild/recovery;
  current repair restores the port's components in place.
- Runtime discovery/acquisition/updates, controller navigation, accessibility,
  release notes and app updates; assess rich presence on macOS.
- Backend/runtime packaging and redistribution terms, corresponding sources
  and license notices, signing/notarization, clean-Mac install/update/rollback.

The UI overhaul can proceed against the lifecycle contract above. It should
preserve the existing operation/credential boundaries and make the remaining
capability limits clear without implying completed validation.

## Native reference redesign

All seven pages now share the reference's hero spacing, title scale, icon rails,
blurred scene, black outer frames, nested cards and mint actions. Builds and
Worlds use artwork cards; Profiles and Accounts use player tiles; Settings
uses runtime and performance widgets; Activity pairs a console with session
widgets. Menus, fields and empty/sign-in states use the same design. Page content
enters in stages while the rails remain fixed, respecting Reduce Motion.

Data remains connected to installed builds, profiles, accounts, saved worlds
and live output. The dashboard graph counts each world's most recent save over
the past seven days; it is not playtime or a full save history. No sample social
sessions, server history or achievements are presented. Figma's export is
disabled, so the visual layout is reconstructed. Installed Minecraft artwork
and world thumbnails are read locally, with code-drawn artwork as a fallback.

Portraits no longer use generated skin faces. The backend resolves the exact
selected classic skin from readable local packs for the effective account.
Character Creator and encrypted Marketplace textures are not extracted. The
fallback is the Xbox account's real gamerpic, then a neutral initial. Gamertag
and image paths are the only picture data sent to Swift; Xbox bearer tokens
stay in the backend. Gamerpics are cached per account and bound to XUID, with
bounded image downloads and Microsoft image hosts. Status remains metadata-only
and does not read tokens, contact Xbox or prompt Keychain for pictures. Sign-in
can refresh the picture; the explicit picture command only uses cached tokens.

Validation: Swift release build, strict ad-hoc signature verification, all
launcher/account/picture backend tests, static renders of all seven pages at
1280×760 and 960×660, and populated/empty state review. Live navigation and
profile/graphics menus were checked without changing saved settings or launching
Minecraft. The signed-in account's gamerpic was retrieved successfully from
Xbox and observed in Accounts and the profile rail. Its selected Marketplace
skin ID exists locally, but its readable texture was unavailable, so the real
gamerpic is used.

## Runtime, menus, and panoramas — 2026-10-06

Supported launcher dispatch now accepts `gamehub-x64` only. FEX/Wine 10 prefix
storage and cleanup IDs remain for archive/recovery and retained saves. Settings
requires an explicit x64 selection if an older preference still names one of
those engines; it does not migrate data.

`graphics-backend --backend` saves a profile preference independently of
runtime prefixes and Minecraft VSync/FPS options. `status` exposes the selected
backend and installed availability. `play`, `setup`, `repair` and shortcuts use
this preference; archives retain it. D3DMetal remains the baseline. Installed
DXVK + VKD3D is disabled pending DX12 support. DXMT remains enabled for
experimental D3D11 testing, with its incompatible optional AMD AGS helper
disabled. Bedrock reached DXMT frame submission; gameplay and sustained
performance remain unverified. Its Wine D3D12 path rejects the DXMT adapter;
DXMT/D3DMetal and DXMT/VKD3D hybrid probes also failed. Each launch clears
inherited graphics paths. See [startup investigation](graphics-startup-investigation.md).

The Current Session panel now reads selected-account PeopleHub friends, with
Minecraft/Online tabs, a compact profile picker and own Xbox presence. Windows
Release/Preview and live iOS title IDs are verified; other platform IDs and a
launcher join bridge remain open. The owner confirms in-game lists and joining
in both editions. A real Preview heartbeat was accepted and read back Online, confirmed in-game
and from another device by the owner. Normal exit cleared presence and detached
the RAM disk.
The Accounts switch controls the next launch's presence; Offline emits nothing.

Play has a native Store sign-in popup and repeats its scope check in the service.
The popup/cancellation were tested with isolated native data. Preview services
7849 are accepted by the pinned runtime patch. Settings offers a bounded opt-in
retry of one exact newer services revision, never a newer GDK interface.

Menus now use the visible card label as the actual native menu control, with
explicit current-choice marks and a compact dashboard profile selector. Live
checks covered profile changes, the empty/populated activity states, FPS draft
selection, version keyboard selection, Escape dismissal, profile-account
choices and account/world actions. Original profile and saved frame pacing were
preserved. Recent Activity's empty state now gives a useful Play/Builds action.

The background uses the selected build's six vanilla panorama faces, assembled
off the UI thread into a full 2048×1024 spherical texture and cached by
build/source fingerprint. A SceneKit skybox camera makes a continuous 360° turn
over four minutes, capped at 30 FPS. HDR faces are tone-mapped before projection;
supported PNG faces are also handled. Scene changes crossfade. Reduce Motion
freezes the camera, and inactive/hidden/minimized windows pause rendering.
Missing, unsupported or corrupt
sources use the supplied default; prefix pack caches aren't assigned to builds
without reliable provenance. Library cards continue using their key art.

Validation: 87 Python checks; standalone Swift panorama checks for PNG/HDR,
fallbacks, cache reuse/invalidation/repair and the installed build; native
Release build, strict ad-hoc signature verification and `git diff --check`.
No new gameplay, online-service, sustained-performance or clean-Mac claim is
made by these checks.

## Supplied branding and panorama motion

The app packages all five supplied assets, retaining the SVG wordmark as vector
artwork. The green Apple mark is the rail logo and Finder/Dock app icon. Release
and Preview wordmarks are centered on Builds library cards and installed-build
tiles. Minecraft and Worlds use the supplied grass and blue/green blocks in
dashboard cards, build/status metrics, and fallback/empty states.

The first panorama implementation cached only a fixed camera view. It has been
replaced with a full spherical texture and ongoing GPU camera motion. Swift
source checks cover all six directions and the longitude seam; rendered-frame
checks cover continued movement, a seamless full turn, and Reduce Motion with
motion re-enable. Rendered views of the installed build confirm upright,
continuous scene geometry. See `tests/panorama_motion_probe.swift` for the
rendered-frame check, which requires macOS graphics access.

Validation for this follow-up: 88 Python tests pass, including shortcut artwork
and icon preservation; native Release build and strict signature verification
pass. Isolated Builds previews show both Release and Preview wordmarks centered;
dashboard and Worlds previews show the supplied block icons. All five bundled
source assets decode natively, with their original file contents preserved.
