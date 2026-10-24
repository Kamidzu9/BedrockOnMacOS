# Diagnosing Wine setup crashes

Send `tools/Blockintosh-Runtime-Diagnostics.command` to the affected user.
This uses the Python and Wine from their installed app, so it requires neither
Xcode nor a separate debug runtime. Quit Blockintosh before running it.

In Terminal, type `bash ` (including the space), drag the downloaded `.command`
file into the window, and press Return. The default app is
`/Applications/Blockintosh.app`. A different app path can be passed as the first
argument. Send back the `Blockintosh-runtime-report-*.zip` created on the Desktop.
Review the files before sharing: they include paths, locale, chip, app metadata,
runtime hashes, hostname, resolved addresses, and Wine traces. They do not collect account files or game data.

The helper runs `wineboot -u` in two disposable prefixes: inherited locale and
en-US. It enables exception, module, DLL loading, process, and CRT diagnostics.
Each initialization has a 90-second deadline. It stops only the Wine servers
for those disposable prefixes, then removes the prefixes. Existing player
prefixes are not repaired, reset, or launched. Each server cleanup has a
15-second deadline. The helper also records whether a simple x86_64 executable
can run, without installing Rosetta or interpreting its absence from a Wine log.

These are isolated baseline probes without the launcher's graphics DLL search
paths. Both failing suggests a core runtime/environment problem; both succeeding
means the launcher setup environment or existing prefix needs a separate probe.
Only the inherited case failing makes locale a useful lead, not a proven fix.
The report does not guarantee a root cause or contain native debug symbols.

Version 2 also captures native hostname resolution with `AI_CANONNAME` and
enables Wine's `winsock` and `wineboot` channels. The affected build's return
address `wineboot.exe + 0x8758` follows `_stricmp(result->ai_canonname,
"localhost")`, after a successful `getaddrinfo` call. A null canonical name is
a candidate explanation for the CRT invalid-parameter exception, pending
Wine resolver evidence. Native Python resolver results alone do not prove what
Wine returned. No system hostname, DNS settings, or hosts files are changed.

For local testing, `BOM_DIAGNOSTIC_OUTPUT_DIR=/private/tmp` redirects reports.

## Build 55.4 hostname fix test

The second affected-user report confirmed `gethostname` returned a numeric
address and Wine's successful `getaddrinfo` result had `name (null)` immediately
before the CRT invalid-parameter exception. Patch
`patches/mcsoda/0014-wineboot-null-canonical-hostname.patch` checks the result,
canonical-name pointer, and empty string before comparing with `localhost`.
It retains Wine's existing gethostname fallback when no canonical name exists.

To rebuild only the affected component using the configured pinned recipe:

```sh
git -C /private/tmp/blockintosh-mcsoda-2e65fdd4/work/wine apply "$PWD/patches/mcsoda/0014-wineboot-null-canonical-hostname.patch"
make -C /private/tmp/blockintosh-mcsoda-2e65fdd4/work/build -j4 programs/wineboot/x86_64-windows/wineboot.exe
python3 scripts/build-hostname-test-app.py --wineboot /private/tmp/blockintosh-mcsoda-2e65fdd4/work/build/programs/wineboot/x86_64-windows/wineboot.exe
python3 scripts/probe-hostname-fix.py
```

The candidate is `artifacts/Blockintosh Hostname Test.app`, build 55.4. All
other executable components are copied from installed build 55. Its separate
bundle identifier and removed updater configuration keep it distinct from the
release app. It uses the normal backend player data so the affected user can
retry Prepare runtime without downloading Minecraft again. Quit the normal app
before opening this candidate. The candidate includes patch/binary provenance
in `Contents/Resources/backend/hostname-fix-test.json`, refreshed backend payload
checksums, and a verified ad-hoc app signature. It is a local test candidate;
the production runtime lock and release metadata remain at build 55.

Local validation on 2026-10-23 used a test-only x86_64 interposer to return the
same numeric hostname without modifying system settings. Fresh prefixes:

| Runtime | Hostname | wineboot result |
| --- | --- | --- |
| Original build 55 | Numeric override | Exit 53, c0000417 at wineboot + 0x8758 |
| Patched build 55.4 | Numeric override | Exit 0, no invalid-parameter error |
| Patched build 55.4 | Normal hostname | Exit 0 |

Evidence: `artifacts/hostname-fix-probe/summary.json` and adjacent Wine logs.
Both candidate signing verification and the exact crash regression passed.
Affected-user runtime setup and game launch still require testing on their Mac.
