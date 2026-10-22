# cPanel deployment and Sparkle hosting

Proposed site: `https://blockintosh.multision.dev/`
Proposed Sparkle feed: `https://blockintosh.multision.dev/updates/appcast.xml`

These are planned addresses. The local landing-page work does not create DNS records, configure cPanel, issue certificates, or publish a Sparkle feed.

## 1. Create the subdomain

In Namecheap cPanel, open **Domains → Create A New Domain** and enter `blockintosh.multision.dev`. Deselect **Share document root** and choose a dedicated directory, for example `blockintosh.multision.dev/`. Do not replace your main site's document root.

If `multision.dev` uses Namecheap hosting nameservers, cPanel manages the corresponding DNS zone. If DNS is hosted elsewhere, add the `blockintosh` record at that DNS provider, pointing to the hosting account's shared IP shown in cPanel. Keep existing parent-domain records.

Wait for DNS to resolve to the host, then confirm SSL is active for the exact subdomain using the account's SSL tools or Namecheap support. Check `https://blockintosh.multision.dev/` before enabling cPanel's **Force HTTPS Redirect**. The `.dev` domain requires working HTTPS in browsers.

References:
- https://www.namecheap.com/support/knowledgebase/article.aspx/9190/29/how-to-create-a-subdomain-in-cpanel/
- https://www.namecheap.com/support/knowledgebase/article.aspx/9776/2237/how-to-create-a-subdomain-for-my-domain/
- https://www.namecheap.com/support/knowledgebase/article.aspx/9387/2218/what-is-namecheap-ssl-and-how-do-i-use-it/

## 2. Upload the landing page

In File Manager, open the subdomain's dedicated document root. Upload and extract the supplied landing-page ZIP there. `index.html`, all other `.html` pages, `styles.css`, `app.js`, `assets/`, and `.htaccess` should sit directly in that directory, without an extra `dist/` folder. Enable **Show Hidden Files** to see `.htaccess`.

The `.htaccess` disables directory listing and asks caches to revalidate HTML, XML, and JSON. HTTPS redirect is managed in cPanel after the certificate works. No PHP or Node setup is necessary.

Check the homepage, attached launcher screenshot, feature pages, documentation, FAQ, changelog, download dialog, and mobile navigation over HTTPS. Download buttons read the latest macOS archive URL from `updates/appcast.xml`. Until that feed is published, they show an unavailable state. Public pages never send visitors to the private repository.

For later page uploads, replace the page files and assets while preserving `updates/` and existing release archives.

## 3. Set up Sparkle once

Run from the repository root on the Mac used to sign releases:

```sh
python3 scripts/sparkle-appcast.py --keys
```

The tool stores the private signing key in the login Keychain and writes the public key to `artifacts/sparkle/public-key.txt`. Keep the signing identity safe and backed up; do not put private keys on your web host. Preserve this identity for future releases.

Build a release that embeds the chosen feed URL and public key. Use a unique app/archive name for each build so previously published archives are never overwritten. For example, after setting the intended version and incrementing the build in `release.json`:

```sh
BOM_SPARKLE_FEED_URL=https://blockintosh.multision.dev/updates/appcast.xml \
  python3 scripts/build-native-app.py \
  --output artifacts/releases/Blockintosh-0.6.5-build52.app
```

Replace build 52 with the actual release build. Review real release notes in `news/launcher.json` before generating a feed: the current build 51 notes include test fixtures. Follow the existing beta packaging and distribution checks in `docs/beta-release.md`.

## 4. Generate and upload each update

```sh
python3 scripts/sparkle-appcast.py \
  --app artifacts/releases/Blockintosh-0.6.5-build52.app \
  --download-url-prefix https://blockintosh.multision.dev/updates/
```

The generator writes signed archives, HTML notes, JSON notes, appcast XML, and any generated deltas under `artifacts/sparkle/feed/`. Preserve the feed directory between releases. Upload the generated contents to `updates/` under the subdomain's document root. Upload archives, notes, and deltas first, then replace `appcast.xml` last so the feed never advertises files still uploading.

Check that the appcast's enclosure and release-note links all use public HTTPS addresses. Confirm the XML and every referenced file are reachable without login. Test an upgrade from an older configured build to a higher build, including install and relaunch, before announcing availability.

Already distributed apps that lack `SUFeedURL` cannot discover this feed; users need to install a configured build manually first. The current code also sets `SUEnableAutomaticChecks=False`: it supports manual checks, and background automatic checks need a separate product/configuration change.

Sparkle reference: https://sparkle-project.org/documentation/

## 5. Keep website releases synchronized

The website reads `updates/appcast.xml` directly on each visit to Changelog, and when opening the download dialog. Each appcast entry supplies its title, version/build, publication date, release-note URL, and archive URL. No website rebuild is needed when a new release is published.

The existing publisher creates matching `.html` and `.json` release notes. Upload both: the website prefers JSON for structured native-style notes and safely renders HTML when JSON is unavailable. Keep notes and archive filenames unique per release. Linked files must be public and must not point into a private repository.

Validate the generated feed and review the real notes before upload. Do not publish the current formatting-playground notes as a public release. The static landing ZIP deliberately does not include an `updates/` directory or an empty appcast, so extracting a newer site ZIP cannot overwrite your release history.
