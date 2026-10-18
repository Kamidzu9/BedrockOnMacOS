# Game Mode host startup failures

For Build 35 and later, reproduce the failure and use **Activity → Open launch
logs** to collect the newest `.log` and matching `.events.jsonl`. See
[beta launch diagnostics](launch-diagnostics.md) for the final child graphics
environment and separate Wine/Xodus exit codes.

The 0.6.4 message “The Minecraft Game Mode host is missing or does not match
this runtime” combines several failures: unreadable/missing host files, invalid
app metadata, Wine path mismatches, a changed ntdll SHA-256, and a failed
`codesign --verify --strict` check. It occurs before Minecraft starts.

The AppTranslocation path in a report establishes that macOS relocated the app;
it does not identify which validation failed. Packaged hosts use relative paths.
The local 0.6.4 build 32 ZIP contains both hosts, and both pass Python launch
validation after extraction on macOS 27.0.1. This does not reproduce an
affected user's environment or establish that their installed copy is intact.

## Collect evidence from the affected Mac

Set `APP` to the location of the exact app the tester opens, including its
actual filename. `/Applications/Blockintosh-Beta.app` below is an example,
not a discovered location. These commands only read files. For
Preview, replace `MinecraftGameHost.app` with `MinecraftPreviewGameHost.app`.
Send the complete output, the downloaded archive's version/build, and any
commands used to make the downloaded app open.

```sh
(
APP="/Applications/Blockintosh-Beta.app"
BACKEND="$APP/Contents/Resources/backend"
/usr/bin/sw_vers
if [ ! -d "$APP" ]; then
    echo "App not found at: $APP — set APP to the actual app location."
    exit 1
fi
if [ ! -d "$BACKEND" ]; then
    echo "No bundled backend at: $BACKEND — confirm this is the app that failed."
    exit 1
fi
/bin/ls -ld "$BACKEND/artifacts/MinecraftGameHost.app" "$BACKEND/runtime/wine/lib/wine/x86_64-unix/ntdll.so"
/usr/bin/codesign --verify --strict --verbose=4 "$BACKEND/artifacts/MinecraftGameHost.app"
if [ -f "$BACKEND/artifacts/MinecraftGameHost.app/Contents/Resources/WineRuntime.plist" ]; then
    /usr/libexec/PlistBuddy -c 'Print :sha256' "$BACKEND/artifacts/MinecraftGameHost.app/Contents/Resources/WineRuntime.plist"
fi
/usr/bin/shasum -a 256 "$BACKEND/runtime/wine/lib/wine/x86_64-unix/ntdll.so"
)
```

“No such file or directory” for both host and Wine does not by itself establish
missing packaged files. First confirm the app and backend exist at the selected
path. The tester's initial follow-up had both paths missing under Applications,
while the original launch command used App Translocation; that follow-up did
not locate the copy that failed. The developer's comparison on the same macOS
27.0.1/build 26A434 passed signature verification and had matching runtime hashes.

The last two commands should report identical SHA-256 values. A difference
means the Wine library's bytes no longer match the host's packaged pin.
If signature verification fails, retain its exact output; the old launcher
discards that diagnostic. Apple documents signature investigation in
[TN2206](https://developer.apple.com/library/archive/technotes/tn2206/).
If both checks pass, collect the host's `WineRuntime.plist` and `Info.plist`
and the full launch command to investigate path/metadata checks.

Try a fresh extraction of the release archive and place the app in Applications.
Keep the failing copy until its diagnostics are collected. Replacing the app
does not require deleting profiles, saves or Application Support data.
Rebuilding the host is developer guidance; the distributed app does not ship
the build script. Re-signing Wine may change bytes covered by the pinned hash,
so it cannot be assumed to repair this error.

## Source changes after the report

The validator now reports its failing stage and underlying error, including
expected/actual runtime hashes and `codesign` stderr. Packaged failures give
reinstallation/reporting guidance. Verification of a relocated candidate now
calls the same Python validator as Play for both editions, alongside the native
host probes. These changes improve diagnosis; they do not establish or repair
the cause on the affected Macs. Rebuild the app to ship them.

## Follow-up: Store license response cannot be decoded

A later report passed the host check, prepared cached Xbox credentials,
validated GameInput and reached Xodus, then failed with:

```text
request error: error decoding response body for url (https://licensing.mp.microsoft.com/v7.0/licenses/content)
```

This is a separate failure before game startup. In the pinned Xodus source,
`crates/xodus/src/licensing/content.rs` calls
`response.json::<LicenseContentResponse>()` without first reporting the HTTP
status. A response outside its expected license/entitlement-failure schema
produces this error. The log does not establish whether Store authentication,
an entitlement response, a network intermediary or the service caused it.
The successful cached Xbox token check does not validate the separate Store
license request. Rebuilding the Game Mode host does not address this stage.

First retry **Accounts → Microsoft Store sign-in** for the selected account,
using the account that owns Minecraft for Windows, then press Play again.
Keep the full Activity log if it repeats. Do not delete profiles, saves or
Application Support data as a licensing-recovery step. A reproducible failure
needs HTTP status and safe response-shape diagnostics from Xodus; raw service
bodies and authentication tokens must not be collected in public logs.

The follow-up runtime path still contained `AppTranslocation` after the tester
reported moving the app to `~/Applications`. That confirms this particular run
was still translocated; it does not establish why macOS selected that copy or
prove translocation caused the licensing response failure. Quit existing
launcher instances and open the exact copied app directly in Finder before
collecting another log.
