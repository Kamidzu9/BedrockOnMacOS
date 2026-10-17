# Launcher onboarding

First-run setup reuses the launcher's backdrop, mint buttons, black inset cards,
typography and entrance/transition animations. It respects Reduce Motion and
scrolls when help or error messages need more room. The three steps are Microsoft
Store sign-in through Xodus, a Rosetta execution check, and a completion screen.

The Microsoft window must finish every prompt. Xodus can exit successfully after
an incomplete login, so its exit status alone never unlocks Continue: setup also
checks saved Store credential metadata for the profile's effective Store scope.
This does not establish license ownership or a Store/Xbox identity match;
downloads and launches still perform licensing. Xbox online sign-in remains
available separately in Accounts. Authentication output is suppressed rather
than copied into the launcher log.

Rosetta is checked without installing anything. Installation requires the user's
license checkbox and Install Rosetta button, invokes Apple's softwareupdate
through a macOS administrator prompt, then repeats the execution check. Intel
Macs and already translated processes pass the existing runtime check. Both
mutations use the backend operation lock and refuse to run during Minecraft.
Apple documents Rosetta installation at https://support.apple.com/en-us/102527.

Completion persists as `onboardingCompleted.v1` only when both checks pass.
Set up later dismisses setup for this launch and leaves it incomplete. Reopen it
from Settings → Set up sign-in & Rosetta or Minecraft → Set Up Blockintosh.
Direct-launch shortcuts retain their existing startup flow. Completing setup
opens Builds when no game is installed, otherwise Play.

Validation: release Swift build; backend onboarding, requirements, service,
accounts and packaging tests; `tests/onboarding_lifecycle_probe.swift` compiled
with launcher sources except the app entry point. The probe uses a temporary
fixture backend and isolated preferences to exercise retries, consent, readiness
and persistence, then captures each screen at 1280×760 and 960×660. For asset
rendering, run the probe in an app bundle containing the launcher Resources.
Previews are written to `artifacts/onboarding-preview`.

Real Microsoft authentication and Rosetta installation on a clean Mac require
interactive validation. Fixture tests never sign in or install system software.
