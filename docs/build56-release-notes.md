# Blockintosh 0.6.5 Beta · Build 56

Build 56 fixes a bundled Wine crash that prevented Minecraft runtime preparation
on Macs whose hostname resolves successfully without a canonical name. Wine now
keeps its hostname fallback rather than comparing a null name with `localhost`.

The affected failure occurred during `wineboot -u`, with exception `0xc0000417`
followed by `could not load kernel32.dll` and exit status 53. Other failures with
the same final status can have different causes.

The exact numeric-hostname crash was reproduced locally, the patched runtime
passed that regression and normal initialization, and the affected user
confirmed the test app fixed their installation. Existing profiles, worlds,
accounts, graphics options, and the build 55 features are retained.

Download **Blockintosh-0.6.5-build56.zip**, extract **Blockintosh.app**, and move it
to Applications. Existing update-enabled copies can use **Check for Updates**.
After updating, retry **Prepare runtime** in Settings if installation previously
failed, then launch Minecraft. A launcher reset is not required.

Version remains 0.6.5-beta; the build number is 56. Apple Silicon and Rosetta are
required. The launcher requires macOS 15.0+, GPTK 4 gameplay requires 26.4+,
and optional GPTK 3 gameplay requires 15.4+. A Minecraft for Windows license is
required; Minecraft is not included. This beta is ad-hoc signed and not notarized.
