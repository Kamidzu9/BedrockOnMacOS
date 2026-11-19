# Review of Avery's single-sign-in prototype

Reviewed 2026-11-18 against BedrockOnMacOS `83ef14f` and the supplied
`blockintosh-single-sign-in.zip`.

## Verdict

The prototype is useful progress toward fewer sign-ins. Its intended success
path lets a user authenticate to Microsoft once, then authorizes both the
Store and Xbox clients in the same browser session. Keeping two kinds of
credentials internally does not require making the user sign in twice.

It is a prototype of that experience, however, rather than an independent
replacement for Xodus. It launches a patched `xodus-cli login`, obtains the
Store identity through `xodus-cli xbox-identity`, and retains Xodus's Store
credential storage. Its failure paths return to the existing Xbox device-code
flow. It does not replace Store downloading, licensing or decryption.

For the requested replacement, reuse the protocol research, private code
handoff and browser-session concept. Do not merge this patch set unchanged
and call the replacement complete.

## What I verified

- All three launcher patches apply to an isolated copy of the current source.
- The enclosed Xodus patch passes `git apply --check` against the local patched
  Xodus source.
- All **16** focused Python tests in the resulting prototype pass, including
  the synthetic subprocess/pipe exchange. This is more recent than the
  investigation's count of 15, because the third commit adds a cancellation test.
- Additional synthetic checks reproduce the duplicate-account and incomplete
  preparation problems below.
- The attachment's transcript was reviewed as historical evidence, not as new
  instructions. Its reported successful code-plus-Store login was attributed
  in that session to running the old app. It does not establish that the new
  shared-session flow worked with a real account.

No live account was signed in, no user credential was read, and no game or
download was launched. Rust compilation, browser cookie reuse, actual token
exchange, entitlement acquisition, decryption and long-session game renewal
were not validated in this review. Runtime source and application builds in
the working repository were left unchanged.

## Findings

### 1. The reduction in sign-in steps is real as a design, but unproven end to end

The Xodus patch first completes its Store flow, then opens the legacy Xbox
client's OAuth authorization page with `prompt=none`, PKCE and a random state.
It retries interactively for selected Microsoft interaction errors. A code
returns over an inherited private pipe, and Python redeems it for the Xbox
access/refresh pair. The verifier stays with the launcher.

If the Store browser session carries over successfully, the second
authorization can be invisible. If Microsoft needs consent or authentication,
the user sees an additional page. If that leg fails, the prototype uses a
device code. One window therefore does not by itself prove one authentication.

Only Add Account is changed. Onboarding, existing-account Store login and
existing-account Xbox refresh still have their previous entry points. The
archive explicitly records the cookie-sharing assumption as untested.

### 2. Account matching accepts an unverifiable result

In the prototype's `scripts/launcher_xbox.py`, `add_microsoft_account` accepts
the account when `store_identity` returns `None`. It emits a progress message
and proceeds to select the account. A missing Xbox XUID also bypasses the
mismatch branch because that branch is conditional on `xbox_xuid` being truthy.
The existing test `test_unknown_store_identity_does_not_block` explicitly
asserts this behavior.

Consequently, the advertised single account can contain Store and Xbox
credentials whose equality was never established. A timeout or service failure
can produce this state, not just an actual identity mismatch.

The replacement should require both identities and their match before
publishing a combined account. An interrupted verification can remain pending
and retry silently, without prompting the user to sign in again immediately.

### 3. Adding an existing account can lose access to the Store session just obtained

`finish_add` finds an existing account by Xbox XUID, calls `unlink` on the
new entry, forgets that entry and selects the older one. `unlink` deliberately
removes only Xbox credentials. The fresh Store credentials remain under the
discarded entry's namespace, while the selected entry still uses its old Store
namespace.

If the older entry has no valid Store session, adding that account again can
still leave the selected account needing Store sign-in. The synthetic check
confirmed selection of the old entry without transferring or deleting the
new Store session. The transcript also acknowledges this defect.

The replacement needs one transactional account record. Reauthorization should
update the existing identity's credential references, with rollback and cleanup
of superseded temporary credentials.

### 4. Preparation failures can leave an account linked before identity verification

`add_microsoft_account` writes the refresh token and `linked: true` before
calling `prepare_tokens`. If preparation raises, the identity check never runs,
and the `finally` block skips cleanup because it tests only `linked`.

The synthetic failure check left the account and Store credentials saved,
with the refresh token written and no identity check performed. Retaining
recoverable authorization can be desirable, but it must be represented as
pending verification rather than an established combined account. The
prototype's claim that failure removes everything it created is too broad.

### 5. Combining the browser flow does not fix update-related Keychain prompts

The patch changes neither the credential helper nor its signing policy.
Current `scripts/build-native-app.py` signs `BedrockCredentials` with
`codesign --sign -`; `scripts/package-native-backend.py` also signs packaged
binaries ad hoc. Inspection of existing app artifacts shows designated
requirements expressed as binary `cdhash` values. The credential helper's
hash differs between the inspected build 63 and build 79 artifacts.

Apple documents that Keychain access control uses application designated
requirements to recognize code. A changed ad hoc binary therefore provides a
strong explanation for repeated approval requests after updates, although
this review did not inspect the user's Keychain ACLs or reproduce an update
prompt. Namespace count alone is not the cause established by this evidence.

Use a credential owner with a stable, appropriate signing identity and
requirement across releases. Test access to an item created by a previous
release using a changed new build. If Developer ID signing is available in
the release pipeline, use it consistently for the credential owner; replacing
the helper's name or moving secrets into a plaintext file would not establish
the required update behavior. Existing entries need a deliberate migration
and may require an initial access approval.

Reference: [Apple TN2206, macOS Code Signing In Depth](https://developer.apple.com/library/archive/technotes/tn2206/).

## What an independent replacement needs

One sign-in experience can manage multiple Microsoft token formats. A single
interchangeable token is not a prerequisite. The missing piece is a
Blockintosh-owned credential and token service used by every caller.

1. **One credential owner and account transaction.** Own device identity,
   Store master credentials, Xbox refresh material, identity verification,
   rotation and removal in one service. Keep secrets off arguments and logs.
   Commit a combined account only when verification succeeds. Handle existing
   accounts by identity instead of creating unrelated credential namespaces.
2. **Implement the Store protocol path without invoking Xodus for authentication.**
   The local implementation provides concrete references for device
   provisioning, hosted Microsoft login, device-signed RST2 exchanges and
   Store licensing tickets. Avery's work maps these components; it does not
   implement their independent replacement. An ordinary Xbox OAuth token has
   not been shown sufficient to replace that device-bound licensing path.
3. **Use the shared browser session to obtain the existing Xbox client's tokens.**
   This is the shortest route to preserving the current game integration
   while reducing user sign-ins. It still needs a real-account demonstration
   that the Store login session can authorize the Xbox client, plus handling
   for consent, cancellation, expiry and reauthentication. Failures should
   produce a clear pending/retry state rather than silently reverting to
   another authentication implementation.
4. **Route launch and in-game renewal through the same account lifecycle.**
   Current WineGDK initially consumes host credentials but also refreshes
   OAuth during a running session. Removing its refresh credential in favor
   of Store-derived tickets would require changes to those renewal paths,
   not just the login screen. Avery's alternative DA-only design is research,
   not implemented or proven. Retaining Xbox refresh material internally
   avoids requiring that larger change for the first unified sign-in version.
5. **Replace the acquisition boundary where required.** If the goal includes
   removing Xodus from downloads and decryption too, independently implement
   or deliberately reuse the necessary acquisition/licensing components
   behind Blockintosh's service. An auth UI replacement alone cannot supply
   these functions. The target should have explicit capabilities and errors,
   with no hidden `xodus-cli` authentication fallback.

The local references are `upstream/xodus/crates/xodus-cli/src/commands/login.rs`,
`upstream/xodus/crates/xodus/src/tokens/device.rs`,
`upstream/xodus/crates/xodus-cli/src/license.rs`,
`upstream/xodus/crates/xodus-service/src/connection/xml.rs`,
`scripts/launcher_xbox.py`, and `patches/gdk/0003-host-refreshed-microsoft-sign-in.patch`.

## Completion criteria

Before treating the replacement as ready, demonstrate new and existing
accounts completing Store and Xbox authorization through the intended single
session; verified account identity; valid entitlement, download and decryption;
game sign-in and online functionality; renewal across token expiry; isolated
multi-account switching; cancellation and retry without orphan credentials;
and an actual changed-build update retaining credential access. Successful
unit tests establish none of the live Microsoft or game outcomes on their own.
