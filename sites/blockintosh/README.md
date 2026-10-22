# Blockintosh public website

Buildless static HTML, CSS, and JavaScript for cPanel hosting. No application server, analytics, public repository, or external fonts required.

## Pages

- `index.html`: landing page, white app icon, image cards linking to their own pages, and the supplied real launcher screenshot. The pixel apple SVG appears only in the navbar and footer.
- `features.html`: feature overview linking to four dedicated feature pages.
- `feature-native.html`, `feature-worlds.html`, `feature-addons.html`, `feature-friends.html`: feature details.
- `changelog.html`: live release history from `updates/appcast.xml`.
- `docs.html`: requirements, installation, accounts/builds, profiles, backups, add-ons, updates, and troubleshooting.
- `faq.html`: common beta questions.

`build.py` owns the common HTML shell and page content. After changes, regenerate pages with `python3 sites/blockintosh/build.py` from the repository root. CSS and JavaScript are edited directly in `dist/`.

The visual direction retains the supplied CheatBreaker reference's centered composition, dotted background, rounded inset cards, and mint Blockintosh palette. Public pages have no repository links or source-code branding. Attached artwork is copied unchanged.

## Preview and validation

From the repository root:

```sh
python3 sites/blockintosh/build.py
python3 sites/blockintosh/check.py
node --check sites/blockintosh/dist/app.js
python3 -m http.server 4173 --directory sites/blockintosh/dist
```

Visit http://localhost:4173. Public archive and release-note links use HTTPS; GitHub permissions remain unchanged.

## Release data

Both changelog and download buttons use the public `blockintosh-releases/main/updates/appcast.xml` feed on raw.githubusercontent.com. There is no separate hand-maintained website changelog. The reader supports Sparkle version metadata on items or enclosures, sorts builds newest first, and excludes future-dated or non-macOS items. It does not silently offer an older download if the latest entry has an unusable archive URL.

For release notes it prefers the structured JSON sidecar emitted by `scripts/sparkle-appcast.py` beside the HTML notes. The public feed and sidecar host supports cross-origin reads. It falls back to sanitized linked HTML, plain Markdown, or inline RSS descriptions. Feed content is rendered as data; scripts, embeds, event handlers, unsafe links, and private-repository links are not inserted into the page. The web page does not verify Sparkle signatures; the launcher handles update verification.

When the feed is missing, malformed, empty, or unreachable, the website shows an honest empty/unavailable state. No fixture news or fake downloads are bundled. A missing feed is expected until release hosting is set up. Build 52 replaces the previous formatting-test notes with real beta release notes.

## cPanel upload

See [CPANEL.md](CPANEL.md). Upload the **contents** of `dist/` to the subdomain's dedicated document root. Include `.htaccess` and all `.html` pages, not just the homepage. Preserve the server's `updates/` directory across page deployments. The upload ZIP contains only public static assets, not private repository sources or this generator.

## Responsive layout

Phone layouts use single-column cards, full-width primary actions, compact spacing, and larger touch targets. Tablet layouts pair cards and turn an odd last card into a horizontal feature. Documentation navigation scrolls within its own row. The menu collapses below 951px and resets when returning to desktop. Discord uses the direct `https://discord.gg/GhkEQ6zz9R` invite in navigation, footer, and homepage actions. Cards have no image overlays.
