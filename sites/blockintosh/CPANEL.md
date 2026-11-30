# Website upload and GitHub releases

The website is hosted at https://blockintosh.multision.dev/. Public downloads live in https://github.com/multision/blockintosh-releases; the source is public at https://github.com/multision/BedrockOnMacOS under AGPL-3.0-only.

## Live update feed

The app and website both read:

https://raw.githubusercontent.com/multision/blockintosh-releases/main/updates/appcast.xml

Release HTML and JSON notes are kept beside that feed in the release-only repository. This removes the need to upload update metadata to cPanel for every release. Public release archive URLs point to the exact GitHub release tag and filename. Repository/source navigation remains hidden on the website.

## Upload this website revision

The November refresh includes the supplied still images and a trimmed HD
controller GIF, plus browser icons from the supplied app icon and compact link previews.
The upload ZIP below has been regenerated. See
[SCREENSHOTS.md](SCREENSHOTS.md) for the media inventory and optional future captures.
The original large controller MOV is retained locally and excluded from the ZIP.

Upload the contents of a freshly prepared `artifacts/blockintosh-landing-cpanel.zip` into your existing subdomain document root. Include `app.js`, all HTML pages, styles, assets, and `.htaccess`. No Node or PHP setup is required. The site uses the public GitHub feed for releases and download selection.

Do not replace your main domain's files or delete existing server content. No credentials or signing keys are included in the website ZIP.

## Prepare future updates

1. Increment the build in `release.json`, and write real release notes in `news/launcher.json`.
2. Build with `BOM_SPARKLE_FEED_URL=https://raw.githubusercontent.com/multision/blockintosh-releases/main/updates/appcast.xml`.
3. Preserve the existing Sparkle Keychain identity. The public key is recorded in the release repo as `sparkle-public-key.txt`; the private key stays in the signing Mac's login Keychain.
4. Run the appcast tool with separate archive and notes URL prefixes:

```sh
python3 scripts/sparkle-appcast.py \
  --app artifacts/releases/Blockintosh-VERSION-buildBUILD.app \
  --download-url-prefix https://github.com/multision/blockintosh-releases/releases/download/TAG/ \
  --release-notes-url-prefix https://raw.githubusercontent.com/multision/blockintosh-releases/main/updates/
```

5. Upload and verify the signed archive and checksums on the matching release before publishing the updated appcast.
6. Copy the appcast and matching HTML/JSON notes into the release repo's `updates/` directory, commit under your Git identity, and push. Preserve prior releases and notes.
7. Confirm feed, notes, archive URL, signature, and install/relaunch behavior. Builds without a feed require a manual first install. Background automatic checks remain disabled.

The appcast is public metadata. Keep signing private keys, tokens, player data, and unreleased runtime implementations out of both the release repo and web uploads.

## Static-host configuration

The bundled `.htaccess` redirects HTTP requests to `https://blockintosh.multision.dev`, preserves certificate-validation endpoints, disables directory listing/content negotiation, and blocks hidden files, Git metadata, and common backup files. Pages and metadata revalidate; versioned scripts/styles and image assets have a one-day browser cache. Text responses can use gzip when the server module is available.

Security headers include MIME sniffing protection, a referrer policy, same-origin framing, and a Content Security Policy. The CSP allows the site's own scripts/styles/assets and fetches to `raw.githubusercontent.com` for release data. Normal GitHub download and Discord navigation links remain usable. Add new external resource hosts to that policy deliberately if the website's dependencies change.

Apache 2.4 syntax and local HTTP/HTTPS response behavior were checked. The live Namecheap configuration still needs the uploaded file; place it in this subdomain's document root, not the parent site's root. SSL must already be active for the subdomain.
