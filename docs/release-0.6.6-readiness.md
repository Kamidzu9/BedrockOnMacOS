# 0.6.6 release preparation

Source changes prepared November 3, 2026 (America/New_York). Release metadata
remains 0.6.6 beta build 70. No release ZIP, installed-app replacement, commit
or publication was made during this work.

## Changes

- Game-window Command-C/X/V/A/Z/Y translate to Control editing shortcuts in the
  universal native helper, for both x86_64 Wine and ARM64 Wine/FEX. Shift is
  retained; Command-Q/W/M/F/Tab and Option combinations keep their original
  behavior. The game window alone is targeted. Key-up, early Command release,
  missing AppKit key-up, and focus changes are handled. Clipboard data uses
  Wine's existing native pasteboard bridge; this change does not poll or log
  clipboard contents, request Accessibility access, or implement WinRT
  DataPackage/Clipboard APIs.
- Permanent deletion is the primary managed-profile removal action. It stops
  the profile's Wine prefixes, deletes the profile directory and its local
  backup directory, and clears account-selection and native build references.
  Shared accounts, shared downloaded builds and archives outside those folders
  are preserved. Default remains protected. All deletion roots are checked for
  symbolic links and managed-directory boundaries before any deletion.
- **Archive on this Mac** retains the existing recoverable move, with Recover
  and permanent Delete actions. Portable `.bomprofile` export remains available.
- Xodus already streams/decrypts files concurrently. The launcher now chooses
  1–16 concurrent transfers, defaults to 8, and offers 1/4/8/16 in both download
  views. This is file concurrency, not segmented connections for a single file.
  It does not establish a measured speedup. An aria2 integration would require
  a separate encrypted-container download/extraction path and additional disk
  space; it is not included.
- Latest acquisition accepts a validated 12-character Store product ID.
  Java & Bedrock for PC (`9NXP44L49SHJ`) resolves directly to Minecraft for
  Windows (`9NBLGGH2JHXJ`), including with the existing Xodus binary. Other
  bundle IDs use the new Xodus patch to select the requested Minecraft child
  only when listed in bundle entitlements, or fail without an interactive
  terminal prompt. Alternate IDs use staging and cannot overwrite an existing
  build before edition/integrity checks. Numbered versions keep catalogue URLs.
  Microsoft still authorizes the selected account's content license.

The [official Xbox bundle listing](https://www.xbox.com/en-US/games/store/minecraft-java-bedrock-edition-for-pc/9NXP44L49SHJ)
lists Minecraft for Windows alongside Java and the launcher. Wine's
[native keyboard event implementation](https://github.com/wine-mirror/wine/blob/master/dlls/winemac.drv/cocoa_window.m)
derives modifier state from each event, which is why paired releases and
modifier restoration are necessary here.

## Validation

- Full Python suite uses the installed app's Python 3.13.16 and authentication
  dependencies. System Python 3.9 is too old for the existing suite. Set
  `TMPDIR=/private/tmp` to avoid the existing `/var` versus `/private/var`
  temporary-path mismatch in archive tests. One Discord socket test cannot
  bind its local socket inside the current sandbox; 484 of 485 tests pass.
- Native shortcut probe: 136 checks pass, including actual method replacement
  against a simulated Wine event boundary, missing key-up and modifier reset.
- Universal native helper compiles and signs for arm64 and x86_64.
- The launcher executable compiles and links against the installed macOS 26.5
  SDK, targeting macOS 15, using direct `swiftc`. Its preference probe also
  passes, including deletion of profile build references. The current 27.2 Command Line Tools SDK lacks its
  SwiftUIMacros plugin. A normal SwiftPM build also encounters stale build-cache
  paths from a previous checkout. No complete launcher app bundle was produced.
- Xodus patch 0014 is checksum-pinned and applies/reverses cleanly. Rust unit
  coverage is included in the patch, but this machine has no cargo/rustup;
  the new Xodus binary has not been compiled or tested. The existing binary
  supports the known Java & Bedrock mapping and transfer concurrency, but must
  be rebuilt for other bundle-child selection. Backend packaging rejects stale
  Xodus and native helper binaries that lack the new feature markers.

Logs and the native helper/probe are under `artifacts/release-066/` (ignored).

## Required before release

1. Build Xodus with `scripts/build-xodus.py` on the supported Rust toolchain;
   run its Rust unit tests and verify package-child selection against live
   Microsoft catalogue responses. This patch has not had live catalogue QA.
2. Build a complete launcher candidate with a complete Swift toolchain, and
   include the rebuilt universal helper and Xodus executable.
3. In Minecraft Release and Preview, test macOS → game and game → macOS text
   copy/paste, including Unicode and multiline text, with both Control and
   Command shortcuts. Cover both Wine runtimes, windowed/fullscreen, focus
   changes, held/repeated keys and Command release before letter release.
   Native probe success does not establish actual Minecraft clipboard support.
4. Download with a bundle-owning account, a directly owning account and an
   unentitled account. Confirm licensing errors remain explicit; the source
   mapping alone does not prove bundle licensing is fixed.
5. Test fresh/retried downloads at 1/4/8/16 connections, cancellation, network
   loss and insufficient space; compare actual throughput before claiming a
   speed improvement.
6. Test Delete, Keep archive instead, Recover and archive Delete through the
   native UI with disposable profiles. Confirm other profiles/accounts/builds
   survive and running Minecraft prevents deletion.
