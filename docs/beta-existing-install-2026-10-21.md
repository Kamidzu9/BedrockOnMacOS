# Existing-install beta compatibility — October 21, 2026

Reviewed commits `5f3c1c6` and `d3d444f`. They do not change profile storage or
credential namespaces. The first introduces a distinct Debug preference domain
without importing normal-launcher choices; this is corrected in build 47.2.

## Reproduced failure

The installed `/Applications/Blockintosh-Beta.app` (build 46) had backend scripts
matching the code before rename commit `2245cc1`. Its CLI accepts only
`gamehub-x64`, while the saved normal-launcher runtime preference was
`mcsoda-x64`. Its native launcher exits `refresh()` at the unsupported-runtime
guard before requesting status. The resulting home screen has no profiles,
builds, worlds or accounts; Activity is empty and says **Choose Bundled Wine in
Settings**. Direct invocation of that packaged backend with `mcsoda-x64` also
fails argument validation. Luki's screenshot is consistent with this state;
his exact running executable has not been inspected.

## Correction and evidence

- Full beta build 47 and Debug build 47.2 use matching current native/backend
  code. A normal launch selects the one supported bundled runtime despite stale
  saved choices. Invalid direct shortcuts and backend failures are logged.
- Debug imports missing profile/setup and launcher choices once. Existing Debug
  values, explicit reset and diagnostic opt-in are preserved. It does not copy
  credentials, player files or a saved development workspace.
- Build-input provenance now prevents metadata-only refreshes of outdated code
  or apps without provenance. A metadata refresh cannot repair an old executable.
- Isolated packaged checks pass for both runtime IDs, existing account/Store
  selection (synthetic credentials), installed builds and legacy prefix data.
  Profile/account JSON is unchanged. Preferences and build-provenance regressions
  pass. No full test suite or Minecraft launch was repeated.
- Before/after native UI checks on the actual local data: the empty build-46
  home screen became two profiles, two installed builds, five worlds and the
  saved Xbox account. No reset, sign-out or new sign-in was performed.
- Installed beta was replaced with verified build 47; the old app is retained
  at the path recorded in `artifacts/build47-local-install.json`. Reopening the
  installed copy retained the recovered UI. Debug 47.2 was separately reopened
  and verified with the same existing data.

Delivery checks and SHA-256 values are recorded in
`artifacts/build47-delivery-verification.json`. This compatibility fix does not
establish the cause of Minecraft's world-loading freeze.

## Separate missing-profile failure (build 48 / Debug 48.2)

Luki later supplied an explicit **The selected profile no longer exists** error
from a Freeze2 build. This is distinct from the old local runtime mismatch; the
local runtime repair did not establish Luki's root cause. `--profile` remains the
actual selected ID, but all commands previously validated it before discovery
or recovery. A stale/unreadable ID therefore locked the user out of the chooser,
creation, restore and recovery. Listing also migrated prefixes and swallowed a
migration failure, making an otherwise valid identity disappear.

Discovery now lists identities without migration or selected-profile validation,
reports missing/malformed metadata, and populates the native chooser. Creation,
restore and recovery do not require the old selection; play remains strict. The
user explicitly chooses an available identity; no profile/account is substituted.

46 targeted profile tests pass with canonical temporary paths. Both packaged
apps pass the existing-profile check including an unavailable selection. A
native fixture starting with an unavailable UUID showed the existing profile
and recovered normal status after explicit selection. Activity retained the
missing UUID and data-directory explanation. The reason Luki's own metadata is
not found still requires the resulting inventory/Activity evidence.
