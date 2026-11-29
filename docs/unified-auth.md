# Unified Microsoft sign-in

**Ships in 0.7.0 (build 84) for everyone.** One Microsoft sign-in per account
covers Store licensing and Xbox play, with passkeys (phone QR/Bluetooth or USB
security key). The old Xodus Store sign-in and Xbox device-code flow are gone
from production builds; `build-beta-app.py` refuses to package without the
unified binaries, and `verify-native-beta.py` fails if `xodus-cli` is still
bundled.

- **Data stays put.** Production uses the normal `~/Library/Application
  Support/BedrockOnMacOS` folder. Only the isolated test app (`unifiedAuthTest`
  in its `bundle.json`) and source runs with `BOM_UNIFIED_AUTH=1` use
  `Blockintosh-UnifiedAuth-Test`.
- **Existing accounts sign in once more.** Accounts saved before 0.7.0 keep
  their gamertag, profiles and worlds, but show **SIGN IN AGAIN FOR 0.7.0**:
  the new vault (`dev.blockintosh.accounts.v1`) deliberately never reads the
  old Xodus or `BedrockOnMacOS Xbox` Keychain items. Signing in replaces the
  entry and moves its profile bindings to the new one. Old Keychain items are
  left in place, not deleted.
- **Xbox title.** The game's Xbox tokens are minted for Minecraft for Windows (MSA app
  `0000000040159362`, title 896928775), the title it actually is, from the same Store sign-in
  via the Live token broker, so no extra browser step. The Android-client Xbox refresh token
  from the shared session is still kept for the Microsoft account itself. See
  `docs/achievements.md`.
- **One Store device per Mac.** Microsoft limits how many devices can use an account's Store
  games ("Device group is full"). Every sign-in used to register a new device. Now a re-sign-in
  keeps the account's device, and otherwise every account uses this Mac's device, kept in its
  own Keychain item (`dev.blockintosh.store-device.v1`, `device@<data-root hash>`, this Mac only)
  that survives account removal; it is saved after each sign-in and successful Store operation.
  A new device is still registered on the first 0.7.0 sign-in (the old Xodus device isn't read),
  for a different data folder, or after the Keychain item is gone. Xodus's device registration
  has no name field, so the device's name on Microsoft's page can't be chosen.
- **macOS floor.** The vault and engine are built for `release.json`'s
  `minimumMacOS` (15.0), not 15.4 as in the experiment.
- **Build order.** `build-unified-auth.py --stage-only` (once per overlay
  change), then `--build-staged --ad-hoc` (or `--identity`), then
  `build-beta-app.py`. The build writes `artifacts/unified-auth/unified-auth-build.json`;
  production packaging checks it against the binaries and the staged source.

Still open before calling it proven: a licensed download, server join,
long-session renewal and account switching on a production build. Release
builds are ad hoc signed, so the Keychain may still ask again after an update
until the vault is signed with a stable Developer ID.

## Test app (historical)

The test app is `artifacts/Blockintosh Unified Auth.app`. Open it and complete
Microsoft sign-in during setup, or choose **Accounts → Add Account**.

The intended result is one Microsoft browser session for both Store licensing
and Xbox play. Microsoft may show an additional consent/verification page.
The experiment does not fall back to a device code or the old Xodus executable.
If it cannot verify both identities, it reports failure and does not save a
combined account.

This app has a separate identity, disabled app updates and a separate default
data folder: `~/Library/Application Support/Blockintosh-UnifiedAuth-Test`.
Your normal installation's accounts, profiles and worlds are not imported.
The test app will therefore initially have no accounts or downloaded games.

**Passkeys.** Choosing *Face, fingerprint, PIN or security key* opens a
Blockintosh panel with a QR code. Scan it with the phone that holds the
passkey (Bluetooth on for both devices; macOS asks once for Bluetooth access),
or insert a USB security key and touch it. A passkey that exists only on this
Mac cannot be used here; one synced to your iPhone can.

After signing in, confirm the account is ready and that Store sign-in is
saved. Then test a licensed download, game sign-in, online play and renewal
through a longer session. Use **Refresh Microsoft sign-in** to reauthorize
an account; **Remove Microsoft account** removes its combined vault entry.

The current candidate is ad hoc signed for local testing. It can request
Keychain approval. Release signing and a changed-build update must still be
tested before claiming the repeated update prompts are solved. A live sign-in
(2026-11-19) signed in both Store and Xbox from one Microsoft sign-in; the
remaining live checks above are still open.

See `docs/unified-auth-handoff.md` for the implementation, reproducible build
commands, tests and remaining work.
