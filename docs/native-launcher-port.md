# BedrockOnLinux → native macOS launcher

The SwiftUI front end replaces Qt while retaining licensed Xodus acquisition
and the working macOS Wine/RAM-disk backend. The reference is the pinned
BedrockOnLinux commit in sources.lock.json, especially bol/gui.py,
bol/games.py, bol/xodus.py, bol/profiles.py and bol/content.py.

The owner confirmed the initial native launcher starts Minecraft, reports
its options work, and verified VSync-off with a 124.62 FPS HUD screenshot.
Version 0.2 adds managed profiles, world/content tools and direct-launch apps.
Version 0.3.1 adds profile-scoped native Xbox sign-in and online token preparation;
the owner confirms the gamertag, stable menu and successful server join
with the pinned native threading delegate.
Version 0.4.0 adds shared saved accounts, profile bindings, and the Xodus Store
status bridge. That increment passed 54 Python regression checks and three
Rust checks for profile Keychain service naming.
A fresh scratch profile installed native GameInput and reused setup on a
second pass. A real-world backup → scratch import → export round-trip matched
all 10 archive entries byte-for-byte. A real shortcut app was created/signed.

Version 0.5.0 adds data-only profile archives/restoration, reversible local
removal/recovery and runtime repair with a mandatory verified data backup.
The native release build and ad-hoc signature verification pass; 72 Python
regression checks pass using artifacts/launcher-python/bin/python3.
An isolated real-Wine check exercised archive/restore, restored-profile setup,
GameInput reinstall and runtime repair, then removal/recovery. Repair restored
deliberately damaged GDK/GameInput DLLs to original hashes and corrected a
changed OEM registration. Fixture world files matched byte-for-byte throughout. This verifies backend lifecycle flows,
not new in-game play or native button/dialog interaction.

Native UI inspection showed the new Profiles/Worlds navigation. The computer-use
pipe closed on the first page click, so detailed 0.2 GUI interaction, Finder
file-open handling, new-profile sign-in/play, and actual shortcut launch still
need owner validation. The scratch profile lives in ignored artifacts, outside
the managed user profile list. Default was not replaced or migrated.

| Upstream capability | macOS status |
| --- | --- |
| Installed build selection and Play | Owner-confirmed native launcher starts the real game |
| Microsoft Store sign-in | Native Xodus login, preserving Default credentials; separate Keychain services for new managed profiles |
| Release/Preview acquisition | Licensed streaming and completion checks wired; actual Release catalogue verified |
| Historical version picker | Ported official-CDN URL filtering and catalogue lookup |
| Runtime/HUD/video settings | Owner-tested VSync override; lower/higher limiter values still need recorded tests |
| Profiles | Create/select/rename; independent per-engine prefixes; global saved accounts and profile bindings; downloads shared; fresh runtime/GameInput setup verified |
| World backup/export | Timestamped .mcworld backups and exports, no overwrite; real save round-trip verified |
| Content import | Account-aware world/template storage, shared packs, nested addons, bounded validated archive extraction, staged commit/rollback |
| File associations | Alternate Open With handler for Minecraft world/pack/addon/template/skin archives; no forced default-handler changes |
| Direct launch/Steam shortcuts | Signed .app with selected profile/build/runtime/HUD configuration; actual auto-launch still to test |
| Online Xbox sign-in | Native sign-in, Keychain, host tokens and verified threading delegate; owner confirms in-game account and server join; Friends lists and in-game joining confirmed in Release/Preview; Realms remains untested |
| Profile archive/restore | Data-only .bomprofile archives, new Offline restoration, recoverable managed-profile removal; Default protected |
| Controller navigation | Still to port; native keyboard navigation uses standard controls |
| Prefix repair/data relocation | Verified data backup before in-place DLL/registration/GameInput repair; full rebuild and relocation remain to port |
| Engine acquisition/updates | External local GameHub Wine/GPTK required; portable runtime discovery/distribution remains work |
| Self-update/changelog/rich presence | Still to port after packaging and identity are settled |
| Linux Wayland/X11/UMU/ntsync | Platform-specific replacements needed; not included |
| OptiScaler/RTX/driver options | Not established on this macOS renderer |

## Profiles and sign-in

Default keeps the existing prefix for each engine and the original
`Xodus Service` Keychain entries. New profiles are UUID-identified folders
under ~/Library/Application Support/BedrockOnMacOS/profiles. Each engine
gets an independent prefix, so switching engines also changes game storage.
The local GPL Xodus patch uses `BOM_XODUS_PROFILE` to select a UUID-scoped
Keychain service. Missing scope uses the original service; invalid scope is
rejected rather than falling back to Default. HOME is preserved. The environment variable keeps its historical name; in 0.4.0 it receives
the effective saved account’s Store scope for login/download/run.

Create a profile, select it, and prepare its runtime. Accounts are saved globally
and selected in the sidebar. Profiles inherit the selection, pin an account, or
choose Offline. Xbox handoff and Xodus licensing use the effective account's
credential references; game data remains profile-specific. Legacy account
entries and namespaces are retained in place. The Accounts page shows Xbox
identity and a metadata-only Xodus Store credential status. See
[credential lifecycle](xbox-auth.md).

## Worlds and content

The most recently written options.txt identifies the active account folder,
as in upstream. Account worlds/templates and shared packs go to their proper
com.mojang locations. Import/export/backup operations require Minecraft to be
closed and use the same operation lock as launch/setup/sign-in.

Backups live in ~/Library/Application Support/BedrockOnMacOS/backups/<profile>.
Importing a backup creates a new save rather than replacing an existing one.
Exports refuse existing filenames and symlink-containing worlds. Imports
reject traversals, absolute/Windows-drive paths, symlinks, case-colliding ZIP
entries and excessive expansion, then stage before publishing. A malformed
addon is rejected before any valid portion is installed.

## Development and shortcut behavior

Open native/BedrockOnMacOS/Package.swift in Xcode. Build with
`python3 scripts/build-native-app.py`; output is artifacts/BedrockOnMacOS.app.
The selected Xcode SDK is resolved explicitly. Native macOS 26 glass controls
have standard-control fallbacks on macOS 14/15. The voxel hero is original
vector drawing; game screenshots are evidence, not launcher artwork.

The app invokes scripts/launcher_service.py using argument arrays and JSON
status/catalogue responses, keeps bounded logs in memory, and retains its
operation until the game ends. Quit is blocked while its operation is active
so cleanup can finish. Managed metadata and backups use Application Support;
licensed game/source/runtime payloads still live in the development checkout.

A direct-launch .app copies the native executable and uses structured plists
for workspace/profile/build/runtime/HUD settings. It checks that the exact
profile and build exist before automatically invoking Play; it does not
silently substitute another build. Add it to Steam as a non-Steam app if
wanted. It still needs the checkout and external runtime, and there is no
standalone installer yet. Finder content file handling targets the currently
selected profile and refuses imports during a game or other operation.

## Next work

1. Validate the new native profile/content/shortcut flows with owner sign-in.
2. Extend Friends testing, test Realms and repeat graceful online shutdown; lists and in-game joining in Release/Preview are owner-confirmed.
3. Finish reversible relocation and full prefix rebuild/recovery; package
   the backend/runtime with source/license notices.
4. Add controller navigation, direct-launch lifecycle polish and release
   checks before distributing a standalone signed/notarized launcher.

## Profile lifecycle and UI overhaul

The Profiles page exposes archive, restore, repair and reversible removal;
removed profiles can be recovered in place. Archives include each runtime's
com.mojang data for Shared and numbered Minecraft account folders, preserving
empty directories. Wine prefix junctions remain local, and registries, Xbox
caches and Keychain entries are not exported. Import validates archive scope,
expansion bounds, case/Unicode path aliases and file/directory conflicts before
publishing a new UUID profile. Restored archives explicitly start Offline with
a fresh Store scope; users choose an account afterward.

Local removal moves the managed directory into removed-profiles without
following its Wine junctions. Legacy account references are adopted before
removal, and account bindings remain in the local registry for recovery.
Prefix-scoped stop/wait and refresh-token cleanup precede archive/removal;
Default is protected. All operations use the service's exclusive operation
lock and running-game gate. These operations preserve shared accounts and
separate backups. A recovery destination is never replaced.

Repair uses current setup verification to restore missing/changed DLLs and
registrations, and forces the bundled GameInput MSI reinstall. Its data archive
must succeed first. It does not recreate arbitrary corrupted prefix state.
`--prefix` on Default archive/repair applies to that explicit experiment prefix;
managed profiles continue to use only their own prefixes.

See [UI overhaul readiness](ui-overhaul-readiness.md) for the service contract,
checks and remaining port/release work. Design changes can use these operations
without moving credentials into the front end.
