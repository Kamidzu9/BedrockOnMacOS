# External SSD investigation — 2026-10-30

Local changes only: no commit, push, release, or replacement of the installed
`/Applications/Blockintosh.app`. No upstream Xodus or Wine source was changed.

## Findings

The checkout and `artifacts/Blockintosh.app` are on the external APFS SANDISK
SSD, mounted with ownership disabled. The installed internal app is build 55;
the external artifact is build 61. Their Xodus executables have identical
SHA-256 hashes.

The reported historical error was “The download did not produce a complete
licensed game.” Its original cause has not been established: the old launcher
did not persist download output before runtime setup began.

Testing the external artifact through its UI reproduced an installation
failure in **Latest from Microsoft**, with HTTP 400 from
`user.auth.xboxlive.com/user/authenticate`. Dry-run package lookups using both
the internal and external copies produced the same authentication failure.
This does not establish a filesystem cause or prove that all Store
credentials are invalid.

Downloading indexed release **1.26.60.5** with the external artifact's Xodus
into a disposable directory on the external SSD succeeded. Its manifest
version is **1.26.6005.0**. Offline verification checked **12,898 files**, with
**zero incomplete files** and exit status 0. The first download probe timed
out after 150 seconds; its preserved partial files were reused to finish the
test. The completed fixture remains under
`artifacts/external-storage-investigation/indexed-download-resume`.

The external app also completed full GPTK/Wine/WinRT/GameInput runtime setup
against the existing licensed installation in a disposable internal prefix
in about 23 seconds. No Minecraft gameplay was performed. These checks cover
this APFS SSD, not every external filesystem or security-permission setting.

For the observed package-lookup failure, use **Builds → Load versions → choose
a numbered version → Install build**. This bypasses the failing live Xbox
package lookup while retaining the normal Microsoft license check.

## Local changes

- Start a private installation log before acquisition, retaining downloader
  output and exit status even when runtime setup never starts. Logs also
  record backend, runtime, game-library, and data directories.
- Check that the actual installation directory is writable before acquisition.
- Recognize reported authentication and insufficient-space failures, including
  older Xodus paths that print an error but return success. Offer the numbered
  version workaround for failed live package lookups.
- Name missing manifest, executable, or package-metadata files instead of
  guessing that sign-in or disk space is the cause.
- Honor an explicit `BOM_DATA_DIR` for development downloads and Default
  prefixes as well as managed profiles. Compiled runtime paths stay in the
  checkout. Without an override, existing development probe locations remain.
  This does not migrate files or change Xodus's Keychain credential storage.

Example for an external source checkout with internal test data:

```sh
BOM_DATA_DIR="$HOME/Library/Application Support/BlockintoshLocalTest" \
  python3 scripts/launcher_service.py profiles
```

`artifacts/Blockintosh-Storage-Local.app` is a separate ad-hoc-signed local
candidate made from the existing artifact, with the four changed Python
modules overlaid. Its native UI and runtime were not rebuilt. It has a
separate launcher preference domain and automatic updates disabled, and uses
the usual Application Support data unless explicitly overridden. Deep strict
signature verification passed. A real failed package lookup through its
bundled Python confirmed the recovery advice, a persistent install log, and
no created Wine prefix.

Evidence and regression output are local, ignored artifacts under
`artifacts/external-storage-investigation`. Raw logs have not been uploaded.
The empty UI test profile was removed recoverably; Default was restored.

Validation using the bundled Python 3.13: all 52 focused path, installation,
diagnostic, and service tests passed. The broader 87-test run passed 86 tests;
the remaining pre-existing packaging test expects the news summary to match
release 0.6.6, while checked-in news still describes 0.6.5 build 57. Release
and news metadata were left alone for the ongoing backend work. `git diff
--check` passed.
