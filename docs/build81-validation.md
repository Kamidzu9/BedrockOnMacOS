# Build 81 release checks

Checked on November 13, 2026. Version 0.6.7 beta, build 81.

- Fresh optimized Swift build with the installed macOS 26.5 SDK. The Arke
  customization warning uses the launcher’s own sheet, buttons and colors.
- Installed LeviLamina card checked in a native preview at normal and compact
  widths. Buttons fill the padded row equally, keep complete labels, and stack
  when there is insufficient room. Preview fixtures are outside the release.
- 609 Python checks: 608 passed, one obsolete mcSoda-runtime check skipped.
  Arke defaults, acknowledgment, preserved custom settings, shared content,
  add-on handling and delta signature checks are included.
- Relocated package passed strict signatures, payload inventory, internal links,
  native dependency/OS audits, Python/TLS, graphics loader, game-host and saved
  frame-pacing bootstrap checks.
- Both pinned Wine 3.0 archives were downloaded through authenticated access and
  matched the source lock. Signed runtime bundles and matching hosts are retained.
- Packaged Rosetta/GPTK gameplay was confirmed by the owner, who ended further
  gameplay testing. Wine and Xodus exited successfully and the RAM disk unmounted.
  No additional FEX or Arke gameplay compatibility claim is made by these checks.
- Full ZIP passed CRC, structure and sensitive-file checks. Its release key is
  unchanged; the signature verifies against published build 80. Signing used the
  existing protected backup because the named Keychain entry was unavailable.
- Deltas were created from checksum-verified published builds 80 and 79.5.
  Each was applied to a copy and reproduced the new app exactly, passed strict
  signing checks, and verified against its source app’s public key.
- The owner’s edited Markdown notes and matching in-app JSON are retained in
  the ZIP. Public notes are generated from that same text, with old feed history
  and deltas preserved.

ZIP SHA-256: `03cc35fbc7e6aaf62c994d194be0388a627e1b57e6c2251e2b82d9d93d536dd5`.
Delta sizes: 3,696,518 bytes from build 80; 3,805,214 bytes from build 79.5.

Publication is separate from these checks. Release metadata and upload records
are retained locally under `artifacts/release-0681`.
