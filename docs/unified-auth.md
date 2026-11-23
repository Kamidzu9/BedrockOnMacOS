# Unified Microsoft sign-in experiment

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
