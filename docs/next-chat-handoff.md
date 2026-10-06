# Bedrock on macOS — next chat handoff

Updated 2026-10-06. Workspace: `/Users/multision/Desktop/GitHub Desktop/BedrockOnMacOS`.

## Latest implementation pass — 2026-10-06

- Settings now offers only GameHub x64 / Wine 11 / Rosetta, followed by a
  divider and separate D3DMetal, DXVK and DXMT graphics cards. D3DMetal is the
  supported baseline; DXVK/DXMT are disabled and explicitly unvalidated.
  Installed-package inspection found no D3D12 implementation in either
  alternative. No new game comparison or sustained performance test was run.
- Graphics selection lives in per-profile `launch-settings.json`, travels
  through launch arguments and direct-shortcut configuration, and survives
  profile archive/restore. Older archives default to D3DMetal.
- The launcher service rejects FEX/Wine 10 selection. Legacy prefix IDs remain
  in storage/archive/recovery and Xbox cleanup so existing saves and files are
  retained. A previously saved obsolete runtime requires explicit selection
  of GameHub x64 in Settings; no automatic prefix migration occurs.
- `LauncherMenu` now uses its visible label as the native menu control instead
  of a blank overlay. Profile, account, version and FPS choices mark their
  current selection; the dashboard profile selector is more compact.
- Recent Activity has the adventure empty state and a Play/View Builds action.
  Existing saved-world activity is preserved.
- `LauncherPanorama.swift` locates six faces in the selected build's vanilla
  resource pack, decodes PNG/Radiance HDR with ImageIO, tone-maps HDR, projects a
  1280×720 scene, and caches by build path/source size/modification time. It runs
  off the main thread, retries for newly available assets, crossfades scene
  changes, and honors Reduce Motion. Unsupported/missing assets use the supplied
  default. Arbitrary prefix resource-pack caches are deliberately excluded
  because their build provenance is unknown. Library key art is unchanged.
- Validation: 87 Python tests pass; native panorama fixture checks pass for
  PNG/HDR, missing/malformed/mismatched faces, cache reuse/invalidation/repair,
  plus the installed 1.26.5203.0 build. The generated panorama was inspected for
  tone mapping and face continuity. Native release build and strict ad-hoc
  signature verification pass.
- Live app checks: profile dropdown selection switched to the existing empty
  profile and back, verifying empty/populated activity; FPS selection updated
  its draft; the real Release catalogue populated and keyboard selection
  updated its version; Escape dismissed menus. Profile-account choices and
  Accounts/Worlds action menus opened with expected items. Original profile,
  download choice and saved frame pacing were retained. No new game launch,
  account-binding mutation, or world mutation was performed.

## Branding and continuous panorama follow-up — 2026-10-06

Comparison with commit `a33533a` found two missing requirements: the supplied
image replacements had not been packaged/wired in, and the panorama was a
single fixed camera view rather than Minecraft's continually rotating scene.
Both are now addressed in the working tree:

- All five supplied assets are stored in the app's source Resources folder and
  copied into the app bundle. `mcbemacos.png` supplies the rail mark and actual
  Finder/Dock icon. The original Minecraft SVG and Preview WebP are centered
  on Builds library cards and installed-build tiles, chosen by build edition.
- The supplied grass-block icon replaces the generic cube beside Minecraft,
  build status/metrics and empty-build states; the blue/green world block is
  used beside Worlds and in world fallback/empty states. Saved world thumbnails
  and library background artwork still come from real local data.
- The panorama cache now retains the full 2048×1024 spherical environment.
  A GPU-rendered skybox camera continually makes a slow 360° turn, while scene
  changes retain the existing crossfade. Rendering is capped at 30 FPS and
  pauses when the app is inactive, its window is hidden/minimized, or Reduce
  Motion is enabled. The supplied static background remains the fallback.
- Swift source/caching checks cover all six sphere directions and the wrap
  seam, along with the existing source and cache cases. Rendered-frame checks
  verify continued movement, a seamless full turn, and Reduce Motion stopping
  and re-enabling movement. The installed build's rendered views were reviewed.

Next substantial work remains the Xbox friends/session panel, graphics game
comparisons, and the play/release validation below.
The earlier instructions below are design context; the runtime/menu/activity/
panorama implementation items above are now implemented.

## Goal

Continue the launcher redesign across the whole app, using the Sense Client Figma canvas and its motion-design video as visual references. Keep the product Bedrock on macOS: retain real launcher data and actions, and do not copy Sense Client branding or sample social content. The current redesign has been applied across all seven native pages and their shared components; future work should preserve that cohesive visual language as functionality is added.

The Figma canvas and video were supplied in the prior chat. The user explicitly asked not to navigate away from the prepared Figma scene. The attached runtime screenshot is the visual reference for the next Settings change; it shows one selected runtime and two alternatives in stacked, rounded dark cards.

## Runtime and graphics direction from the user

- Remove **GameHub FEX** (Wine 11 ARM64EC/FEX) and **GameHub Wine 10** from the launcher’s selectable runtime choices. Keep **GameHub x64 — Wine 11 / Rosetta** as the runtime.
- In Settings, keep the GameHub x64 runtime card, then add a clear divider and a separate graphics-backend selector for **D3DMetal**, **DXVK**, and **DXMT**. Match the reference’s nested dark cards, mint selected state, clear labels, and concise status text.
- Test the graphics backends before deciding which choices are supported in the official build. D3DMetal is the current winner and the proven baseline; do not present DXVK or DXMT as validated until tested. Reflect the evidence in availability/status labels and choose the official default/support set from results.
- Keep runtime selection and graphics-backend selection as distinct concepts in the model and UI. The current `engine` setting drives runtime, prefix, and launch configuration; graphics currently covers VSync/FPS only. Carry the backend choice through launch configuration and profile persistence without silently changing a user’s runtime data.
- Remove obsolete FEX/Wine 10 selectable IDs from the launcher’s supported UI/service paths where appropriate. Do not remove user data or installed runtime files as a side effect; any prefix migration or cleanup needs its own explicit, recoverable behavior.

Relevant code: `native/BedrockOnMacOS/Sources/BedrockOnMacOS/LauncherPages.swift` (Settings runtime rows), `LauncherModel.swift` (engine persistence and launch args), `BedrockDashboard.swift` (runtime label), `scripts/launcher_profiles.py` (per-runtime prefix map), `scripts/launcher_xbox.py` (runtime IDs), and `scripts/launcher_service.py` (runtime dispatch and graphics settings). Experimental engine paths also exist in `scripts/launch-experiment.py` and diagnostic scripts; distinguish supported launcher behavior from retained research tooling.

## Window background and build panoramas

- The user supplied `https://i.redd.it/yryvxu5jjy9d1.png` as the default image under the app-wide blur. It has been downloaded to `native/BedrockOnMacOS/Sources/BedrockOnMacOS/Resources/launcher-default-background.png`, packaged by `scripts/build-native-app.py`, and wired as the current full-window default. The blur was eased slightly. Keep this image as the fallback when a build panorama cannot be extracted.
- Implemented: extract/remake the in-game panorama for the selected installed Minecraft build and use it as a continuously rotating app background instead of reusing the build’s hashed key art. Current key art lookup in `LauncherImages.gameArtworkPath` remains useful for the library cards.
- Implemented: crossfade between scenes when the selected build changes or a newly installed build’s panorama becomes available; the panorama also moves continuously while the build stays selected. Respect Reduce Motion and assemble assets off the UI thread.
- Installed data has six-face `textures/ui/panorama_0.png` … `panorama_5.png` assets in some resource-pack caches, and current build data also has `panoramahdr_*.hdr` assets. Investigate which source is stable and how to reconstruct/compose it into a suitable app image, and cache the result per build. Fall back to the downloaded default on missing or unsupported panorama data.

## Current state and preservation

- The native UI redesign spans Play, Builds, Worlds, Profiles, Accounts, Settings, and Activity, with shared styles, staged page entrance, artwork, and real local launcher data.
- Xbox gamerpic resolution replaced generated fake skin faces. A readable selected classic skin is used when available; otherwise the real Xbox gamerpic is the fallback. The current selected Marketplace skin texture was not readable locally.
- The 0.5.0 profile lifecycle includes archive/restore, recoverable profile removal, and backed-up in-place runtime repair. Xbox sign-in and one server join were confirmed; GameHub x64/Wine 11 with D3DMetal reached a singleplayer world with working input and Vibrant Visuals.
- Latest validation: 88 Python tests pass, including shortcut resource/icon preservation. Native Release build and strict ad-hoc signature verification pass. Full-sphere/cache and rendered-motion Swift checks pass. Isolated Release/Preview Builds, dashboard and Worlds layouts were reviewed; all five packaged assets render natively. No new gameplay or online-service claim comes from this pass.
- A local development preview is at `artifacts/BedrockOnMacOS.app`. It still depends on the checkout, prepared Python/backend modules, and installed GameHub Wine/GPTK runtime; it is not a standalone official release.
- Baseline redesign/runtime work and the initial branding/rotation changes are committed through `9d4a3b7` (the HEAD advanced during this pass). Follow-up rendering tests, Reduce Motion improvements, shared state icons, shortcut resource packaging and updated documentation are currently uncommitted. Start the next chat by inspecting `git status`; preserve these changes and do not reset or overwrite them.

## Remaining work from the project roadmap

### Make custom dropdowns work throughout the app

- The custom-styled dropdowns are used across the launcher but currently do not open/select reliably. Audit every use of `LauncherMenu` and any other custom menu/dropdown controls across Builds, Worlds, Profiles, Accounts, Settings, and the dashboard.
- Fix the shared control and verify every menu opens, shows the correct current value and available choices, updates the intended model state, closes cleanly, and remains keyboard/accessibility usable. Check clipping and hit-testing inside the launcher’s nested cards and scroll views. Prefer one solid shared fix over page-specific workarounds.
- Manually exercise the visible dropdowns in the built app, including build/version, profile, account, frame limit, and any workspace/content choices that use the custom control. Confirm changes trigger the expected real action or state refresh.

### Improve the Recent Activity empty state

- When there are no recent activity events, replace the current generic/placeholder entries with a purposeful empty state based on the attached reference: a clear headline and a short explanation that activity will appear after the player launches or plays Minecraft.
- Suggested copy: **“Your next adventure starts here”** with supporting text **“Launch Minecraft to see your recent activity.”** Include a direct action to the Play page (or launch when a build is already selected) so this state has a useful next step. Keep it concise and consistent with the dark-card/mint visual language.
- Preserve genuine activity when present; do not manufacture sample events. Verify both empty and populated states. Current UI lives in `BedrockDashboard.swift` → `recentActivity`.

### Rework the dashboard Current Session panel

- Replace the current profile/account summary rows with a two-tab friends view and a compact profile dropdown anchored at the bottom. Tighten the dropdown’s height/padding so it does not dominate the panel; preserve the screenshot’s rounded dark-card treatment and mint active state.
- The main table/list is for the player’s **online Xbox friends**, prioritized by whether they are actively playing Minecraft Bedrock Edition. Put Bedrock players first, especially friends the signed-in account can join. Make joinability obvious and expose a join action only when the Xbox/game state confirms it is available.
- Fill remaining space with online friends who are not currently in Bedrock. Keep them lower priority so Bedrock sessions are always surfaced first. Define useful empty, loading, offline, and unavailable states instead of showing fabricated/sample sessions.
- Implement the two tabs and friend data using the existing Xbox/account boundary. Verify what the current authenticated Xbox APIs can reliably provide for presence, Bedrock title detection, and joinability; document unsupported cases rather than implying they work. Respect account selection and avoid exposing tokens to Swift/UI.

The attached `CURRENT SESSION` reference shows the panel proportions and oversized profile selector to tighten. Current implementation is `BedrockDashboard.swift` → `session`; the existing panel displays selected profile and Xbox/offline account status and has no friends table or tabs.

### Validate accounts, profiles, and online play

- Exercise a second Microsoft account, global selection, profile-pinned selection, and Offline selection across restart and in-game identity. Verify Store and Xbox identity alignment, and ensure account changes do not leak prior credentials into a session.
- Validate normal play on a newly created managed profile, reauthentication/cancellation/expired credentials, account removal, and Offline fallback while preserving worlds and retained Store credentials.
- Validate Friends, Realms, invites, Marketplace, more public/private servers, reconnects, and account switching between sessions. One server join is proven; the other services are not. Record unsupported WineGDK/Gaming Services limits clearly.
- Repeat normal shutdown and forced-quit/crash recovery. Verify Wine exits, temporary RAM disks detach, and stale registry refresh tokens are removed.

### Measure graphics and finish user-flow validation

- Build a controlled D3DMetal/DXVK/DXMT comparison on supported hardware and the same game build/world/settings. Record successful launch, feature coverage, visual correctness, stability, frame pacing/FPS, memory, and power. Keep D3DMetal as the baseline/current winner until evidence supports a change. DXMT’s documented D3D10/11 target does not by itself establish compatibility with Minecraft’s D3D12 path; verify actual game requirements before treating it as viable.
- Record sustained performance across frame limits and VSync on/off; an earlier snapshot reached 124.62 FPS with VSync off, but sustained frame pacing and lower limits remain unmeasured.
- Test Preview and historical licensed downloads in addition to the verified Release catalogue path.
- Interactively verify archive/restore/removal/recovery/repair, content import/export, Finder Open With, backup/restore of a real world, and actual direct-launch/Steam shortcuts. The shortcut app was generated and signature-checked; actual shortcut launch remains unverified.

### Complete product and release work

- Implement reversible storage relocation and full corrupted-prefix rebuild/recovery; current repair handles selected components in place.
- Add runtime discovery/acquisition/update management for the supported Wine/GPTK runtime, while honoring the user’s decision to keep only GameHub x64/Wine 11/Rosetta in the launcher.
- Finish controller navigation and accessibility polish; assess release notes, self-update, and macOS rich-presence support.
- Make the app/backend self-contained; settle Wine/GPTK, Xodus, and WineGDK packaging, redistribution terms, source/license notices, signing and notarization. Test clean-Mac install, update, rollback, and removal without a development checkout.
- Review which BedrockOnLinux features have useful macOS equivalents; Linux-only Wayland/X11, UMU, ntsync, OptiScaler, and driver controls are not macOS requirements.

## Roadmap sources

Use `README.md` → “Remaining port work”, `docs/ui-overhaul-readiness.md` → “Remaining work”, `docs/native-launcher-port.md`, `docs/runtime-candidates.md`, `docs/runtime-investigation.md`, and `docs/validation.json`. Some status notes predate the completed UI redesign and may be stale; verify against current code and the latest user-confirmed results before treating a checkbox as open or complete.

## Logo and icon assets supplied by the user

The user supplied additional art for a future launcher pass. Treat the annotated screenshots as placement references only; do not copy them as product assets. The files to use are in `/Users/multision/Downloads/`:

- `mcbemacos.png`: new app icon (the second image in the first group). Use it for the launcher/app identity in place of the current cube-like mark where appropriate. The first image in that group is only a placement reference.
- `Minecraft_logo_2.svg`: supplied Minecraft wordmark/logo artwork. Preserve it as vector artwork and use only where the design calls for the full logo.
- `Minecraft_Preview.webp`: Minecraft Preview build logo. Use it for Preview builds.
- `minecrafticon.png`: Minecraft grass-block icon. Replace the small generic block symbol beside “Minecraft” labels, build/status metrics and empty-build states.
- `minecraft-story-mode-block-in-agar-io-worldcraft-3d-build-craft-minecraft-f34363fafcc7f91119395782d845e350 (1).png`: supplied blue/green Worlds block icon. Use beside Worlds and for world fallback/empty states.
- Builds library cards and installed-build tiles use the matching centered wordmark: `Minecraft_logo_2.svg` for Release and `Minecraft_Preview.webp` for Preview. The Builds page removes the old separate cube + Minecraft text treatment; the dashboard's Minecraft/Worlds navigation cards retain their text with the supplied block icons, as shown in reference image 6.

The screenshots numbered 3, 4, and 6 are layout references; do not add those screenshots to the app. Source art has now been copied from Downloads into the project Resources folder with transparent edges and SVG vectors preserved. The app builder packages every resource and generates a real `.icns` from the supplied app logo.
