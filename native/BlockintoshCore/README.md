# Blockintosh Store engine

This is an internal GPL-3.0 fork built from the pinned Xodus source and the
repository's reviewed patches. It retains Xodus's device provisioning, RST2,
licensing, MSIXVC, decryption and game handoff implementation. It is not a new
implementation of those protocols, and upstream attribution must be retained.

The staging build adds Avery's shared-session OAuth code flow, then replaces
the CLI's direct Keychain initialization with `snapshot.rs`. Store credentials
enter and leave over inherited private pipes; the engine cannot fall back to
Xodus's Keychain services. The broker controls when a verified account is saved.

`scripts/build-unified-auth.py --stage-only` reproducibly creates the source
under `artifacts/unified-auth/source`. The source manifest identifies the input
tree and overlay hashes. Build with `--ad-hoc` for a local experiment or
`--identity '<Developer ID Application identity>'` for a consistently signed
credential owner. An ad hoc build does not solve update-related Keychain access.

`passkey.rs` and `passkey.js` add passkey sign-in to the hosted Microsoft
window. WKWebView refuses WebAuthn for domains the app does not own, so the
page script forwards `navigator.credentials.get` from the main frame at
`https://login.microsoft.com` to native code. That code checks the frame URL
WebKit reports, builds `clientDataJSON` for that origin, and uses a phone
(caBLE/hybrid QR code over Bluetooth) or a USB FIDO2 key. Passkeys kept only in
this Mac's iCloud Keychain are not reachable without Apple's browser
entitlement; the same passkey on a synced iPhone works through the QR code.
The overlay `Cargo.lock` pins the added crates.
