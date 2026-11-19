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
