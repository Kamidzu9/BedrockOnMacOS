# Native Xbox sign-in

Version 0.4.0 adds global saved accounts on top of the pinned BedrockOnLinux device-code and signed Xbox chain
into the SwiftUI launcher. Store/Xodus login remains a separate account flow.
The owner previously completed Microsoft authorization and confirms the
Xbox gamertag appears. Non-secret status reports linked/prepared. Actual
Minecraft reaches a stable menu and appears signed in according to the owner.
After installing the pinned threading delegate, the owner confirms a server
join succeeds. Friends, Realms and broader server compatibility remain untested.

## Use

Build the isolated signing environment with
`python3 scripts/prepare-launcher-auth.py`, then build the native app with
`python3 scripts/build-native-app.py`. Prepare the pinned threading DLL with
`python3 scripts/prepare-threading.py --archive /path/to/GDK-Proton10-32.tar.gz`
before Xbox-linked Play. See README for its download location. Open Accounts,
choose Add Xbox account, and complete the code in Microsoft's browser page.
The sidebar selects the global account. Profiles inherit that selection, or
can pin a saved account or select Offline. The Play card shows the effective
profile account; a pinned profile can differ from the global sidebar selection.
The code expires and can be cancelled. A linked account can retry preparation
without a new browser flow. Play refreshes its credentials before launch.
Close Minecraft before changing accounts. Remove Xbox account deletes its
Xbox credentials and makes its pinned profiles offline; it preserves Store
credentials and worlds. Global Offline and profile Offline retain the last
applicable Store scope so licensing can still run without Xbox online sign-in.

The implementation retains WineGDK's pinned legacy live.com client/scope and
device grant rather than substituting Microsoft identity v2 endpoints.
Device-code polling observes authorization_pending, slow_down, expiry and
cancellation. Verification URLs are limited to HTTPS Microsoft hosts.
The general polling contract is documented by
[Microsoft](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code).

## Credential lifecycle

- A signed native BedrockCredentials helper uses Security.framework generic
  password items under the `BedrockOnMacOS Xbox` service. Account UUID plus a
  non-secret data-root hash scopes new entries. Existing Default/profile
  entries and cache paths are adopted without copying secrets or moving files.
  JSON inputs/results travel through private pipes, never command arguments.
  This follows Apple's [Keychain item API](https://developer.apple.com/documentation/security/ksecclassgenericpassword).
- Xbox status reads account.json metadata. Store status checks only the
  existence of Xodus user-DA/user-tokens Keychain attributes with interaction
  disabled; it never requests credential data or triggers an authorization UI.
  Saved Store credentials do not establish token freshness or license ownership. Device codes and reusable secrets stay out
  of Activity. Service errors retain sanitized categories/stages.
- The host signs Xbox device, user, XSTS/SISU requests with a stable P-256
  device identity. Complete audience-specific tokens are validated for expiry
  and account generation before publication. No service terms/offers are
  accepted automatically; required account setup is left to the browser.
- WineGDK needs a refresh token in HKLM\Software\Wine\WineGDK. Before a linked
  launch, the service stops and waits for the exact selected prefix, then
  atomically writes its private system.reg. It passes a protected pre-auth
  JSON file path through WINEGDK_PREAUTH_DEVICE. The canonical refresh token
  stays in Keychain; the Wine copy is plaintext while that session exists.
- Online caches/device key material are plaintext mode-0600 files inside
  mode-0700 account directories in Application Support. They are launcher
  runtime data, never tracked source or backups. They remain between launches
  for expiry-checked reuse. This port does not claim every credential exists
  only in Keychain or RAM.
- After a linked game exits, the service stops that prefix and removes its
  registry RefreshToken. Explicit sign-out clears token copies from every
  managed/default runtime prefix, invalidates/removes account
  caches, and deletes its Keychain entry. A process crash can leave a registry
  copy; sign-out or the next linked session cleans it. There is no global
  Wine kill. Cleanup failure reports failure instead of claiming sign-out.
- The same operation lock serializes account changes, launch and content
  changes. Generation checks reject stale cached account data. Cancellation
  stops pending authorization/preparation; an account already authorized is
  removed with Remove Xbox account.

## Keychain prompts after updates (2026-11-13)

Every update used to make macOS ask again for Keychain access to the Xodus
Store items. Both Keychain clients were ad-hoc signed (`xodus-cli` only had
its linker signature). An ad-hoc designated requirement is the build's
`cdhash`, so each rebuild looked like a new, untrusted app to the item ACLs.

`scripts/build_signing.py` now signs only the two Keychain clients with the
Developer ID Application identity (or `BOM_CODESIGN_IDENTITY`) and fixed
identifiers: `dev.bedrockonmacos.xodus` and `dev.bedrockonmacos.credentials`.
Their requirement becomes identifier + team `TQK8H7V7RP`, which stays the same
across builds. Two different `BedrockCredentials` builds that had different
`cdhash` requirements now produce identical requirements. Signing runs after
`relocate_libraries`, whose ad-hoc pass would otherwise overwrite it.
Production assembly (`build-beta-app.py`) refuses ad-hoc Keychain clients.
Development builds without an identity warn and continue. The launcher bundle
signature is unchanged, so Sparkle validation is unaffected.

Existing items still name the old ad-hoc hashes. The first update with this
signing prompts once more; after **Always Allow**, later updates are silent.
Changing either identifier or the team prompts again.

## Validation

The release build and strict app/helper signatures pass. Tests cover device
URL validation, polling/backoff, cancellation/expiry, account isolation,
secret redaction, signed request verification and audience contracts,
cache expiry/generation invalidation, and scoped offline registry cleanup.
The native helper passed a synthetic Keychain write/read/delete without
reading a user entry. A real Microsoft device challenge succeeded via both
host HTTPS and the selected x64 Wine's TLS-1.2 WinHTTP. The scratch prefix's
stop/seed/remove cycle passed with Default's registry hash unchanged.
Wine returns 1 from `wineserver -k` when already idle; a successful subsequent
`-w` confirms the prefix is stopped. The machine-id warning accompanied the
successful Wine HTTPS probe and is not an authentication failure.

The owner-confirmed gamertag and completed host token preparation establish
launcher authorization. They do not establish that Minecraft accepted the
credentials or that multiplayer/Realms works. The subsequent owner-confirmed
in-game identity and successful server join establish those specific outcomes;
Friends and Realms remain separate tests.

## Xbox-linked startup diagnosis

The first linked launches staged the licensed main image and then exited 5.
Focused gdkc/SEH tracing found an unhandled null call during XUserAdd: stock
windows.web returned E_NOTIMPL from IJsonValue::GetObject, and the original
ParseJsonObject cleanup released an uninitialized output. The local GDK patch
initializes/clears failure outputs and releases only returned objects.
The complete windows.web module is now built from the existing pinned tree,
registered/installed into experimental prefixes, and selected with a native
override. Installed GameHub engine files are untouched.

A synthetic JSON lifecycle probe reproduced the stock GetObject=0x80004001
and malformed-input acceptance. The replacement passes objects, named
strings/numbers, nested objects/arrays, wrong-type failure, malformed JSON
and release. The owner then reached the menu with the character gamertag,
but Sign in remained and the game crashed soon afterward.

The second crash was a null dereference in XTaskQueueDuplicateHandle
(xgameruntime RVA 0xBA83) called by the unimplemented Store license query.
Inspection exposed a build error: git apply from artifacts/gdk-build inherited
the parent Git repository and silently skipped the intended patch paths.
Both GDK and WinRT builders now isolate Git discovery, require applied-patch
output, reject skipped patches and reverse-check application. A nested-repo
regression verifies that only the copied source changes and reapplication fails.
The rebuilt GDK includes upstream patches 0003, 0006 and 0009 plus the local
JSON cleanup patch. Store queries now return E_GAMESTORE_NETWORK_ERROR without
changing caller-owned async blocks; result getters report failure and clear
the product handle. The exact Store probe passes. Marketplace remains
unsupported. Store/Xodus licensing and encrypted game acquisition are separate.

The owner confirms the rebuilt game stays open and appears signed in, but a
server join reports “Something went wrong, Please try again later.” The trace
shows foreign-queue fallback and invalid async completions. The macOS prefix
also lacked the native threading delegate which the pinned Linux launcher
packages from GDK-Proton release10-32.

Only that 4,581,752-byte Windows DLL was extracted from the checksum-pinned
archive. Linked launches verify/install it in their Wine prefix; GameHub engine
files are untouched. Its scratch probe confirms the wrapper and native
threading interface share a vtable, queue duplication survives closing the
original, manual work/completion callbacks run once, and result retrieval and
cleanup succeed. Native bootstrap returns 0x80040154 (class not registered),
yet these threading operations work; this is not a claim that Gaming Services
is fully implemented. Real-game tracing confirms the delegate loads and its
interface is returned. The owner retried the same server and reports
“Server joins.” This verifies a server join on Minecraft 1.26.5203.0 with
GameHub x64 Wine 11/Rosetta, the patched GDK/WinRT modules, native GameInput
and the pinned threading delegate. The server type/name was not recorded;
this does not establish Friends, Realms or Marketplace functionality.
The diagnostic session was kept open after the successful join; the latest
account status probe reports no Minecraft session currently running. Normal launcher Play keeps
debug logging disabled and enables the verified delegate for linked profiles.

Current validation: 72 Python checks pass, plus the Store failure-path, JSON
and WinRT lifecycle probes and native threading queue/async probe. Earlier
three Rust profile-namespace tests remain passing; their code did not change.
Diagnostic service launches restrict channels to credential-free gdkc/SEH
choices; the default remains -all.

## Global account registry and Xodus bridge (0.4.0)

Application Support/account-selection.json stores account IDs, global selection,
profile bindings, and Store namespace references. It contains no reusable token.
Legacy Default retains Xodus Service; legacy managed accounts retain their UUID
service. New saved accounts use an account UUID with the existing Xodus namespace
patch. All login/download/run commands resolve the profile's effective account
under the operation lock and pass its Store namespace to Xodus. HOME is unchanged.

The Store and Xbox clients use different credential formats. They share a saved
account's namespace reference, not an interchangeable token. Use the same Microsoft
account when completing Store sign-in. The current bridge verifies saved credential
presence; it does not yet prove the Store identity matches the Xbox identity.

Selection survives restart. Removing an account never silently selects another
account for its pinned profiles. Duplicate Xbox XUIDs select the existing saved
entry. Cancelled authorization preserves the previous global selection. Malformed
registry state fails closed rather than erasing saved account references.

54 Python regression tests and the release Swift build pass. A metadata-only check
on this Mac confirms the existing gamertag, global Default selection, and saved
Xodus Store credentials. Multi-account switching in Minecraft and new account
Store sign-in still need owner testing; the earlier server join was validated
before this account architecture increment.

## Offline crash recovery (0.5.0)

Offline launch removes the inherited preauth environment and stops/waits for
the selected prefix before deleting any stale Wine registry RefreshToken.
A stop failure aborts launch. This covers a previous online session whose host
process was interrupted before its finally block could clean up; it does not
read or delete Keychain/Store credentials or user worlds. Synthetic regression
checks cover stale-token removal and stop failure. Repeated real-game forced
quit and graceful online shutdown still need owner validation.

Data-only .bomprofile exports omit registry hives and account-token caches.
Restoration uses a fresh profile ID with Offline and its own Store scope;
imported files cannot silently bind a local saved account. Recoverable local
profile removal retains local account references while stopping prefixes and
scrubbing registry refresh tokens before moving the directory.


## Friends and own presence — 2026-10-06

`launcher_service.py friends` reads the selected account's unexpired Xbox cache,
then PeopleHub contract 5 social/decoration and own-presence contract 3. Only
bounded, sanitized metadata enters Swift. Online/Away friends with verified
Bedrock title IDs sort first; cloaked/offline entries are excluded. Windows
Release/Preview and a live owner-tested iOS ID are covered. Other platform IDs
need evidence. Presence alone does not prove a joinable world: join through
Minecraft's Friends tab, validated by the owner in both Release and Preview.

Wine gameplay was leaving the owner Offline. `launcher_presence.py` ports the
pinned MIT BedrockOnLinux heartbeat: POST state active using the selected
account's existing XSTS token, whose title claim determines Minecraft; no title
or session is fabricated. Start follows licensed staging; heartbeat every 240
seconds with bounded retry and a final inactive POST on exit. Errors never gate
gameplay. Offline selection emits nothing. Accounts exposes a per-profile
“Show me online while playing” switch saved for the next launch and retained
through profile archives. Tokens never appear in Activity or Swift data.

A real Preview session accepted the heartbeat, own presence returned Online,
and the owner confirmed Online in-game and on an external device. Normal exit
accepted inactive, detached the RAM disk and cleared the Wine registry refresh
token. Xbox then reported Away as its transitional state; clearing a title
need not make an account immediately Offline, especially with other devices.

## Account notification inbox — 2026-10-09

The dashboard friends panel is titled **Friends**. The account avatar opens a
themed inbox and uses a mint unread count instead of an activity dot. The inbox
retains up to 100 notifications per workspace and Xbox account, with explicit
mark-read, mark-all-read and dismiss actions. Expired invites don't count toward
the badge; duplicate events and dismissed invite replays are suppressed.

`launcher_service.py social-watch --account <id> --edition release|preview`
runs independently of launcher operations. It uses the selected account's
unexpired cached credentials, Xbox RTA V2, the social relationship subscription,
and the title-scoped notification subscription/endpoint registration described
in Microsoft's [XSAPI source](https://github.com/microsoft/xbox-live-api).
The worker stops on cancellation, account changes or parent exit, reconnects
with backoff, and deletes its notification endpoint on disconnect. Credentials,
invite handles and connection strings stay in Python; only normalized metadata
enters Swift. Registration requests use the cached device's P-256 proof key.

Live verification accepted both RTA subscriptions and confirmed the social feed
connection. `IncomingFriendRequestCountChanged` events update a single pending
request notification; zero clears it. Relationship changes refresh the friends
list without being presented as new requests or acceptances. This is a live
feed, not a historical inbox: existing requests and invites from before the
connection may not be replayed. Review/accept requests in the Xbox app.

Invite normalization supports both MPSD and MPA payloads and rejects expired
invites or another recipient. Online research identified a title identity
mismatch: the pinned OAuth client authenticates as Minecraft Android, while the
original notification registration requested Windows Minecraft. Using Android
title `1739947436` for both the RTA resource and endpoint registration resolved
the HTTP 400 / `errorCode: 5` rejection with the same cached credentials. The
corrected worker reached `connected`, and endpoint deletion succeeded on stop.
The normalizer accepts known release Bedrock title IDs for cross-platform MPSD
invites and checks the release SCID when supplied. Preview keeps the social
feed and reports that game invite notifications currently support release only;
the release transport cannot establish Preview delivery. Receiving an actual
invite remains unverified. See [invite research](xbox-invites.md) for evidence,
sources, the missing acceptance bridge and the end-to-end validation plan.

Direct launcher joining remains unavailable: WineGDK's `XGameInvite` and
`XGameProtocol` service gateways in `XServiceBroker.c` return `E_NOINTERFACE`.
[Xbox's invite flow](https://learn.microsoft.com/en-us/gaming/gdk/docs/services/multiplayer/invites/how-to/live-invites-receive)
requires delivering an accepted invite/activity URI to Minecraft. Presence alone
cannot establish access to a public or invited session. Continue joining from
Minecraft's Friends tab until that runtime delivery path is implemented.

Validation: native release build and live empty-inbox UI inspection; notification
tests cover both invite formats, recipient/title/expiry checks, deduplication
identities, redaction, request counts, partial subscription failures, endpoint
cleanup and signed-request integrity.

## Mixed-version Xbox services initialization — 2026-10-08

The account appeared saved in the launcher while Minecraft 1.26.5203.0 showed
Sign In. The live Activity log confirmed fresh host credentials, followed by
repeated `BOM_RUNTIME_VERSION_MISMATCH gdk=10006 services=4429`. The game's title
bootstrap uses 10002/4084, but its bundled Xbox services client initializes in
mode 3 with 10006/4429. The earlier successful online trace shows that same
client requesting the existing threading, user and networking COM interfaces.
The strict interface ceiling introduced by local GDK patch 0002 rejected it.

Local patch 0004 admits only that exact Xbox services tuple and mode; unknown
interface revisions and higher Gaming Services requirements remain rejected.
The Wine load probe checks the accepted tuple, rejects neighboring revisions
and wrong modes, and queries the three required COM interfaces. Credential-free
`bomruntime` diagnostics now record host OAuth loading and XUserAddResult's
HRESULT and whether a user was returned.

The corrected live launch initialized the Xbox services component successfully
and returned `BOM_XBOX_SIGN_IN_RESULT hr=0x00000000 user_present=1`. The owner
confirmed that the main menu no longer shows Sign In and the account is signed
in. Server joins, Realms and Marketplace were not exercised in this check.
