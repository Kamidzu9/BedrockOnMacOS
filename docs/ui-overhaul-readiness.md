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
