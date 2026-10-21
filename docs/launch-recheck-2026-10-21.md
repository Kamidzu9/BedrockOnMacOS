# October 21 launch recheck

Checkout: `b1f8434` plus the local runtime repin recorded in this change.
Candidate: `artifacts/Blockintosh-Launch-Check.app` (0.6.5 beta, build 46).

## Rebuilt dependencies

The fs4 runtime archive was absent and its release URL returned HTTP 404.
Rebuilt the macOS driver and completed the Wine build from mcSoda recipe
`2e65fdd4d801f6df18b96966db5cd93d4f6782b7`, Wine base
`7fc704ef49c50e9702c9983a5250d5738697bb04`. All twelve upstream patches
remain in the recorded source tree. The fresh driver targets macOS 15.4;
packaging lowered zero deployment declarations. The installed driver passes
the regression check for the fullscreen/menu-bar selectors and host-icon key.

The archive is `artifacts/current-mcsoda-build/mcsoda-2e65fdd4d801.tar.xz`;
SHA-256 `430b6d183a8953b2f33ea7bc2f7634bf04c9c2d697ba7bb63d99c273c995f7d4`.
The adjacent `.runtime.json` records component, complete-tree and source hashes.
The previous local engine is retained as
`artifacts/runtime/engines/mcsoda-2e65fdd4d801.before-20261021`.

Prepared the pinned Python 3.13.16 interpreter and authentication dependencies.
Reconstructed the existing Xodus patch stack in scratch storage and confirmed
it matched the local source byte-for-byte before recovering its missing local
patch records. Applied the new extraction/integrity patches and rebuilt Xodus.

## Checks

- The 382-test Python suite passes with one skipped runtime test before the
  runtime installation. All six runtime tests then pass against the rebuilt
  installed engine, including that previously skipped binary marker check.
- All eight Xodus CLI tests pass.
- Offline verification of both the development and launcher-selected Release
  installs checks 12,177 files each, with no incomplete files.
- The self-contained native app builds and signs successfully, including its
  Python dependencies and both Wine-matched game hosts.
- The complete relocated-app verifier passes: signatures, payload hashes,
  internal links, Python/TLS imports, offline install acceptance/rejection,
  fresh/repeated setup, Windows profile/temp paths, D3D11/D3D12 feature levels,
  both hosts' GDK ABI, repair and fixture-world preservation/backup, both
  registry views, D3DMetal resizing, and HiDPI off/on/off display dimensions.

## Real game launch

The native launcher's normal Play flow launched licensed Release 1.26.5203.0
with the saved account and Default profile. Its diagnostic event identifies
the candidate's bundled `MinecraftGameHost.app` and Wine engine, GPTK 3.0
(`d3dmetal-gptk3`), and server synchronization (`WINEMSYNC=0`). Xbox credential
preparation and GDK initialization completed. The game window rendered the
Minecraft loading screens through D3D12/GPTK 3, including readable text.
The user-selected imported world then reached a rendered first-person scene
with the crosshair and inventory hotbar visible. The game was left running.

Session log: `~/Library/Application Support/BedrockOnMacOS/logs/launches/launch-20261021T120742.244649Z-539fdf5c.log`,
with its matching `.events.jsonl`. This launch is separate from the verifier's
disposable-prefix tests. Sustained performance and multiplayer were not tested.

Logs and reports are under `artifacts/current-*`, including
`current-native-app-build.log`, `current-native-verification.log`,
`current-launch-tests-pinned-python.log`, `current-mcsoda-runtime-tests.log`,
`current-xodus-tests.log` and `current-user-install-verification.json`.
