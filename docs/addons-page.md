# Add-ons page

The catalog uses the launcher's existing panorama, artwork, dark frames, mint
controls and shared page shell. Project cards navigate to a full detail page;
Overview contains the creator description, setup links, screenshots and project
metadata, and Files contains version history and explicit install actions. Back
and Escape return to the mounted catalog with its search, filters, page and
scroll position intact.

Catalog and file pagination keep Previous available after a failed later-page
request, disable navigation while loading and reset the page shell to the top
when changing pages, filters or tabs. Catalog Next uses the proxy's page size
and total, with a 10,000-result ceiling; empty pages cannot advance indefinitely.

Decorative artwork ignores pointer input. SwiftUI's clipped `scaledToFill`
images can otherwise intercept clicks outside their visible frames, including
the All Add-ons back button above the project hero. Parent cards retain their
own explicit click regions.

Installed packs have a dedicated manifest detail page with their icon,
description, version, content type, minimum Minecraft version and Finder action.
CurseForge receipts link them to their project and identify files already
installed in the selected profile and edition. Installed packs are filtered to
the selected Release/Preview edition. Existing import, duplicate detection,
operation locking and author distribution restrictions remain enforced by the
backend. Required file dependencies are identified but installed separately.

Installed-pack details now include **Remove Pack**, with a profile/edition
confirmation. The backend requires Minecraft to be closed and holds the
launcher operation lock. Only an enumerated pack from the exact profile and
edition can be removed; linked paths/content are rejected. Files move to the
prefix’s `.removed-packs` recovery folder with the original location recorded.
Worlds and other pack components are preserved, and successful removal returns
to the refreshed Installed list. A multi-pack add-on is removed per component.

`mods-detail --project ID` uses Prism's existing project and description proxy
endpoints. Author HTML becomes native text with HTTP(S) setup links; scripts,
styles and embedded frames are omitted. Description failures preserve metadata
and screenshots and offer a retry. Image URLs are restricted to the Forge CDN;
external project/download links are restricted to CurseForge.

Validation (2026-10-09):

- Release build, local app packaging and strict ad-hoc signature verification.
- 25 focused Python checks: 8 add-on detail tests, 12 content tests and 5 launcher
  service tests. On macOS, use `TMPDIR=/private/tmp` for the content tests to avoid
  the system `/var` versus `/private/var` temporary-directory alias.
- Live proxy detail/file decoding and native catalog, project overview/files,
  installed-pack details, and Escape/back navigation checks. Existing player
  packs were inspected without importing, updating or removing them.
- Catalog, overview, files and installed detail renders at 1280×760 and 960×660
  in `artifacts/addons-preview`. Remote images use placeholders in synchronous
  renders; live native checks verified actual project artwork.
- A broader 89-test launcher run has 10 failures/errors in Friends and DXMT
  tests; those same cases fail in the unchanged Git baseline. No fixes to those
  unrelated components are included here.
