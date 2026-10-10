# Home news

The home screen has two news cards in the existing Figma-inspired frame: the
latest Minecraft changelog and a launcher development update. Read More opens
a native, selectable article inside the launcher. Back to News and Escape
return to the mounted home screen; the navigation rails remain available.
Blockintosh appears as a working name on the launcher card, not a product-wide
rename.

For 0.6.0-beta, the Blockintosh card contains the complete first-beta overview:
builds/play, Store and Xbox accounts, friends/notifications, profiles/recovery,
worlds and add-ons (including removal), settings, bundled runtime/storage, and
the features and validation work outside the beta’s current support boundary.
Its small label is now Release Notes. App identity uses Blockintosh.

Minecraft news follows `selectedBuild.edition`, with Release as the default
when no build is selected. `launcher_service.py news --edition release|preview`
reads Mojang's public Help Center API at `feedback.minecraft.net`, using
sections `360001186971` (Release) and `360001185332` (Beta/Preview). The latest
published article is chosen by creation date; Java articles, drafts and outdated
articles are excluded. HTML becomes native headings, paragraphs and list items;
scripts, styles and embedded frames are omitted. The reader has an optional
link to the original Mojang article.

Each channel has its own atomic cache in `artifacts/launcher/news`. News is
checked every 15 minutes while the home view is mounted; fresh cached results
avoid another network request. Retry bypasses the cache. On a failed refresh,
saved articles remain readable and the card shows Saved / Retry. With no cached
article, it shows an unavailable state and Retry. Responses are bounded to 4 MB
and requests time out after 20 seconds.

Edit `news/launcher.json` to author the launcher update. It contains a stable
article ID, title, summary, ISO date, source and native text blocks (`heading`,
`paragraph`, `bullet`). The build helper bundles it as `launcher-news.json`, so
launcher news appears immediately and remains readable without the network.
The backend also reads the workspace copy when returning the combined feed.

Validation (2026-10-09): native release build and strict signature verification;
20 focused backend tests (news, add-ons and launcher service); live Release and
Preview feed decoding; actual native Read More, Back and Escape navigation;
live build switching; catalog page changes and scroll reset. Native renders
cover home, Preview, no installed build, offline state and both article readers
at 1280×760 and 960×660 in `artifacts/news-preview`.
