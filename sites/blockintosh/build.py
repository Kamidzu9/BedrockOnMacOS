"""Rebuild the static public pages; no network or third-party packages required."""
from pathlib import Path
from html import escape
from functools import lru_cache
import hashlib
import json
import re
import struct

ROOT = Path(__file__).resolve().parent
DIST = ROOT / 'dist'
screenshots = json.loads((ROOT / 'screenshots.json').read_text())
release = json.loads((ROOT.parent.parent / 'release.json').read_text())

@lru_cache(maxsize=None)
def asset_url(src):
    path = (DIST / src).resolve()
    if not path.is_relative_to((DIST / 'assets').resolve()) or not path.is_file():
        raise ValueError(f'Invalid screenshot asset: {src}')
    version = hashlib.sha256(path.read_bytes()).hexdigest()[:10]
    return escape(f'{src}?v={version}', quote=True)

def shot(slot):
    """Assigned captures must exist; pending captures use only explicit fallbacks."""
    capture = screenshots[slot]
    src = capture['src'] or capture.get('fallback')
    if not src:
        return None
    alt = capture['alt'] if capture['src'] else capture['fallbackAlt']
    return asset_url(src), escape(alt, quote=True)

def screenshot(slot):
    capture = shot(slot)
    if not capture:
        return ''
    src, alt = capture
    caption = escape(screenshots[slot]['caption'])
    return f'<figure class="product-capture" data-screenshot-slot="{slot}"><img id="capture-{slot}" src="{src}" alt="{alt}" loading="lazy"><figcaption>{caption}</figcaption></figure>'

# Validate every assigned capture before overwriting any generated page.
for slot in screenshots:
    shot(slot)

# Keep the shared icon symbols inline so the site also works on plain static hosting.
source = (DIST / 'index.html').read_text()
icons = source[source.index('<svg class="icon-library"'):source.index('</defs></svg>') + len('</defs></svg>')]
icons = re.sub(r'<symbol id="github".*?</symbol>', '', icons, flags=re.S)

def icon(name):
    return f'<svg aria-hidden="true"><use href="#{name}"/></svg>'

def button(text='Get Blockintosh'):
    return f'<button class="button primary" data-download>{icon("apple")} <span>{text}</span> {icon("download")}</button>'

DISCORD = 'https://discord.gg/GhkEQ6zz9R'
SITE_URL = 'https://blockintosh.multision.dev'
links = [('Features', 'features.html'), ('Changelog', 'changelog.html'), ('Documentation', 'docs.html'), ('Discord ↗', DISCORD)]

def page(filename, title, description, content):
    canonical = SITE_URL + ('/' if filename == 'index.html' else '/' + filename)
    embed = SITE_URL + '/' + asset_url('assets/blockintosh-icon.png')
    embed_width, embed_height = struct.unpack('>II', (DIST / 'assets/blockintosh-icon.png').read_bytes()[16:24])
    meta_title, meta_description = escape(title, quote=True), escape(description, quote=True)
    def nav():
        return ''.join(f'<a href="{url}"'+(' aria-current="page"' if url == filename else '')+(' target="_blank" rel="noopener noreferrer"' if url == DISCORD else '')+f'>{label}</a>' for label,url in links)
    html = f'''<!doctype html>
<html lang="en" prefix="og: https://ogp.me/ns#"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#101114"><meta name="description" content="{meta_description}">
<link rel="canonical" href="{canonical}">
<meta property="og:site_name" content="Blockintosh"><meta property="og:type" content="website"><meta property="og:url" content="{canonical}">
<meta property="og:title" content="{meta_title}"><meta property="og:description" content="{meta_description}">
<meta property="og:image" content="{embed}"><meta property="og:image:secure_url" content="{embed}"><meta property="og:image:type" content="image/png">
<meta property="og:image:width" content="{embed_width}"><meta property="og:image:height" content="{embed_height}"><meta property="og:image:alt" content="Blockintosh app icon">
<meta name="twitter:card" content="summary"><meta name="twitter:title" content="{meta_title}"><meta name="twitter:description" content="{meta_description}"><meta name="twitter:image" content="{embed}"><meta name="twitter:image:alt" content="Blockintosh app icon">
<title>{meta_title}</title>
<link rel="icon" href="favicon.ico?v=app-icon-1" type="image/x-icon" sizes="16x16 32x32 48x48">
<link rel="icon" href="{asset_url('assets/favicon-16.png')}" type="image/png" sizes="16x16">
<link rel="icon" href="{asset_url('assets/favicon-32.png')}" type="image/png" sizes="32x32">
<link rel="icon" href="{asset_url('assets/favicon-48.png')}" type="image/png" sizes="48x48">
<link rel="apple-touch-icon" href="{asset_url('assets/apple-touch-icon.png')}" sizes="180x180">
<link rel="stylesheet" href="styles.css?v=11"></head><body>
<a class="skip-link" href="#main">Skip to content</a>
{icons}
<header class="site-header"><div class="header-inner"><a class="brand" href="index.html" aria-label="Blockintosh home"><img class="pixel-logo" src="assets/blockintosh.svg" alt="" width="28" height="35">Blockintosh</a><nav class="desktop-nav" aria-label="Main navigation">{nav()}</nav><button class="menu-toggle icon-button" aria-expanded="false" aria-controls="mobile-menu" aria-label="Open navigation"><span></span><span></span><span></span></button></div><nav id="mobile-menu" aria-label="Mobile navigation" hidden>{nav()}</nav></header>
<main id="main">{content}</main>
<footer class="wrap"><div class="footer-main"><div class="footer-brand"><a class="brand" href="index.html"><img class="pixel-logo" src="assets/blockintosh.svg" alt="" width="25" height="31">Blockintosh</a><p>Your worlds. Your friends.<br>Now on your Mac.</p></div><div><h3>Explore</h3><a href="features.html">Features</a><a href="changelog.html">Changelog</a><a href="docs.html">Documentation</a></div><div><h3>Help</h3><a href="docs.html#requirements">Requirements</a><a href="docs.html#troubleshooting">Troubleshooting</a><a href="faq.html">Frequently asked questions</a><a class="discord-link" href="{DISCORD}" target="_blank" rel="noopener noreferrer">Join our Discord ↗</a></div></div><div class="footer-bottom"><span>Blockintosh · An independent community project.</span><span>Not an official Minecraft product. Not associated with Mojang, Microsoft, or Apple.</span></div></footer>
<dialog id="download-dialog" aria-labelledby="dialog-title"><button class="dialog-close icon-button" aria-label="Close download information">×</button><img src="assets/blockintosh-icon.png" alt="" width="56" height="56"><span class="card-label">BLOCKINTOSH BETA</span><h2 id="dialog-title">Let’s get you ready.</h2><p data-download-status role="status">Checking for a published download…</p><ul class="requirements"><li>Apple Silicon Mac; macOS 15.0+ for the launcher and FEX</li><li>Bundled GPTK 4: macOS 27.0+; bundled GPTK 3: macOS 15.4+</li><li>Mullion: macOS 15.0+; experimental</li><li>Rosetta is required for Rosetta gameplay</li><li>Your own Minecraft for Windows license</li><li>Beta distribution; the app is not notarized</li></ul><a class="button primary" data-release-download hidden>Download for macOS {icon('download')}</a><a class="dialog-source" href="docs.html">Read installation & compatibility notes {icon('arrow')}</a></dialog>
<script src="app.js?v=9" defer></script></body></html>'''
    (DIST / filename).write_text(html)

def intro(kicker, title, description):
    return f'<section class="wrap page-intro"><span class="card-label">{kicker}</span><h1>{title}</h1><p>{description}</p></section>'

def cards(items):
    artwork = {
        'feature-native.html': ('launcher-screenshot.png', 'The Blockintosh launcher on macOS'),
        'feature-worlds.html': ('worlds.png', 'Minecraft worlds artwork'),
        'feature-addons.html': ('addons.png', 'Minecraft add-ons artwork'),
        'feature-friends.html': ('launcher-screenshot.png', 'Blockintosh with Xbox friends in the launcher'),
        'changelog.html': ('minecraft-landscape.png', 'Minecraft landscape artwork'),
        'feature-enhancements.html': (None, None),
        'feature-controllers.html': (None, None),
    }
    slots = {'feature-native.html': 'play', 'feature-worlds.html': 'worlds',
             'feature-addons.html': 'addons', 'feature-friends.html': 'friends',
             'feature-enhancements.html': 'enhancements', 'feature-controllers.html': 'controllers'}
    result = '<div class="image-card-grid">'
    for symbol, title, text, url in items:
        image, alt = artwork[url]
        capture = shot(slots[url]) if url in slots else None
        presentation = '' if screenshots.get(slots.get(url), {}).get('kind') == 'scene' else ' product-image'
        backdrop = (f'<img class="product-backdrop" src="{capture[0]}" alt="" aria-hidden="true" loading="lazy">'
                    if capture and presentation else '')
        visual = (f'<div class="news-image{presentation}">{backdrop}<img class="product-foreground" src="{capture[0]}" alt="{capture[1]}" loading="lazy"></div>' if capture else
                  f'<div class="news-image"><img src="assets/{image}" alt="{alt}" loading="lazy"></div>' if image else
                  f'<div class="card-symbol" aria-hidden="true">{icon(symbol)}</div>')
        result += (f'<a class="news-card" href="{url}">{visual}'
                   f'<div class="news-copy"><h3>{title}</h3><p>{text}</p>'
                   f'<span class="text-link">Take a closer look {icon("arrow")}</span></div></a>')
    return result + '</div>'

features = [
    ('apple', 'Mac, through and through.', 'A native SwiftUI launcher with familiar controls, a macOS file picker, and Apple Keychain storage.', 'feature-native.html'),
    ('cube', 'Your worlds. Your way.', 'Shared worlds and add-ons when you switch runtimes. Separate profiles, accounts, Release and Preview stay separate.', 'feature-worlds.html'),
    ('grid', 'Make room for your add-ons.', 'Bring your worlds, resource packs, behavior packs, and other Minecraft content into your setup.', 'feature-addons.html'),
    ('users', 'Keep your people close.', 'Sign in to Xbox and join friends and servers in-game with your own licensed copy of Minecraft.', 'feature-friends.html'),
    ('grid', 'A new layer of possibility.', 'Optional client mods, BetterRTX presets and RTX pack tuning, together in Enhancements.', 'feature-enhancements.html'),
    ('play', 'Pick up your controller.', 'Navigate the launcher and play with a connected controller. DualSense gameplay has been checked on Rosetta and FEX.', 'feature-controllers.html'),
]
hero_src, hero_alt = shot('play')
page('index.html', 'Blockintosh — Bedrock on your Mac', 'Minecraft Bedrock on your Apple Silicon Mac. Meet Blockintosh, a native macOS launcher for your worlds, profiles, add-ons and Xbox friends.', f'''
<section class="hero"><div class="hero-grid" aria-hidden="true"></div><div class="wrap hero-content"><img class="hero-logo official-icon" src="assets/blockintosh-icon.png" alt="" width="76" height="76"><h1>Minecraft Bedrock.<br>Right at home on your Mac.</h1>{button('Get Blockintosh for macOS')}<p class="hero-support">Made for <strong>Apple Silicon.</strong> Currently in beta.</p><figure class="hero-preview"><img class="launcher-screenshot" src="{hero_src}" alt="{hero_alt}" fetchpriority="high" data-screenshot-slot="play"><figcaption class="preview-caption">This is Blockintosh.<span>The native macOS launcher.</span></figcaption></figure></div></section>
<section class="wrap section"><div class="section-heading"><span class="section-icon">{icon('cube')}</span><div><h2>Make yourself at home.</h2><p>Your favorite game. A launcher made for your Mac.</p></div><a class="button secondary heading-link" href="features.html">Explore features {icon('arrow')}</a></div>{cards([features[1], features[4], features[5]])}</section>
<section class="wrap section"><div class="notice release-highlights"><span class="card-label">RECENT WORK · {escape(release['version'])} BETA</span><h2>More ways to make it yours.</h2><p>Blockintosh Wine 3.0 brings Rosetta and FEX together in one download, with GPTK 3 included. Shared worlds follow your profile across runtimes, controller navigation reaches the launcher, and Enhancements brings client mods and shader tools into one place.</p><ul><li>Arke applies its recommended settings once, then keeps your choices.</li><li>Play and Enhancements show the current preparation step.</li><li>Updates from recent releases can download just what changed, with a full-download fallback.</li></ul><a class="text-link" href="changelog.html">Read the published release notes {icon('arrow')}</a></div></section>
<section class="wrap section"><div class="documentation"><div><span class="section-icon">{icon('home')}</span><h2>A little help getting started.</h2><p>From your first launch to your next world. Requirements, setup, profiles, and troubleshooting, all in one place.</p><a class="button secondary" href="docs.html">Read the documentation {icon('arrow')}</a></div><div class="docs-art" aria-hidden="true"><span class="doc-window"><span class="doc-dots">● ● ●</span><span class="doc-title">Hello, Blockintosh.</span><span class="doc-line"></span><span class="doc-line short"></span><span class="doc-check">✓ &nbsp; Check your Mac</span><span class="doc-check">✓ &nbsp; Sign in to your account</span><span class="doc-check">✓ &nbsp; Pick your next world</span></span></div></div></section>
<section class="wrap section"><div class="bottom-cta"><img src="assets/blockintosh-icon.png" alt="" width="64" height="64"><h2>Your next world is waiting.</h2><p>Bring Bedrock to your Mac with Blockintosh.</p><div class="cta-highlights"><span>{icon('check')} Native launcher</span><span>{icon('check')} Apple Silicon</span><span>{icon('check')} Your Minecraft license</span></div><div class="cta-actions">{button()}<a class="button secondary discord-button" href="{DISCORD}" target="_blank" rel="noopener noreferrer">{icon('users')} Join our Discord</a></div></div></section>''')
page('features.html', 'Features — Blockintosh', 'Explore shared worlds, controller navigation, client mods, shader tools and Blockintosh’s native Mac launcher.', intro('THE BLOCKINTOSH EXPERIENCE', 'All your possibilities.<br>One familiar home.', 'Explore the tools that bring Minecraft Bedrock to your Mac. Each feature has its own guide.') + '<section class="wrap content-section">'+ cards(features) + '</section><section class="wrap section"><div class="notice"><h2>A beta, shaped with its testers.</h2><p>Features continue to evolve. Singleplayer, Vibrant Visuals, Xbox sign-in, server joins, and in-game friends joining have been confirmed in development. Realms, Marketplace, and sustained performance still need wider testing.</p><a href="docs.html#requirements" class="text-link">Check compatibility '+icon('arrow')+'</a></div></section>')

feature_bodies = {
'native': ('Mac, through and through.', 'Built to belong on your desktop.', [('A native front door', 'The launcher is written in SwiftUI, with macOS controls and a native file picker. Minecraft itself runs through the bundled compatibility runtime.'), ('Credentials in Keychain', 'Microsoft credentials use Apple Keychain. Store sign-in and Xbox sign-in serve different purposes: one verifies game ownership, while the other enables online features.'), ('The runtime comes along', 'The packaged beta includes its backend and runtime components. You do not need a developer checkout to use a packaged build. Check the gameplay requirements before installing.')]),
'worlds': ('Your worlds. Your way.', 'Keep the places you care about close.', [('Switch runtimes. Keep your worlds.', 'FEX and Rosetta now share worlds and add-ons within the same launcher profile. Profiles, accounts, Release and Preview keep their own content. Runtime settings stay separate, so you can change how the game runs without leaving your adventures behind.'), ('A careful first move', 'The first launch brings older runtime folders into the shared library and keeps recovery backups. If two copies of a world differ, both are kept as separate saves. Conflicting pack versions stay in the backups; the launch log shows where to find them.'), ('Back up before experimenting', 'Close Minecraft before creating or restoring a .bomprofile archive. Keep a separate copy of important saves before changing Minecraft builds, runtimes or mods.')]),
'addons': ('A little more you.', 'Make your setup feel like your own.', [('Bring your content', 'The launcher handles Minecraft worlds and content such as .mcworld, .mcpack, .mcaddon, .mctemplate, and .mcskin files. Check the active profile and edition before importing.'), ('Manage installed packs', 'Use Add-ons to review installed content. Close Minecraft before removing packs. A multi-pack add-on is removed one component at a time.'), ('Keep a recovery copy', 'Removed packs are moved aside for recovery rather than silently discarded. Back up your profile before making larger content changes; worlds created from a template remain separate from the template itself.')]),
'friends': ('Keep your people close.', 'Your next adventure can be a shared one.', [('Your licensed game', 'Minecraft is downloaded through your Microsoft account and license. Blockintosh does not include a copy of Minecraft or replace the need to own Minecraft for Windows.'), ('Connect to Xbox', 'Xbox sign-in is separate from Microsoft Store sign-in. Use the account you intend to play with, then check your online status in the launcher and in-game.'), ('Friends and servers', 'Friends lists, server joins, and in-game joining have been confirmed in development. Realms, Marketplace, end-to-end invite flows, and additional account combinations remain beta validation work.')]),
'enhancements': ('A new layer of possibility.', 'Client mods and shader tools, in one place.', [('Start in Add-ons → Enhancements', 'Enhancements shows the selected profile, runtime and Minecraft build. Close Minecraft before installing or changing optional tools. The page shows preparation progress and explains when a selected build is unsupported.'), ('LeviLamina client mods', 'The experimental client loader supports Minecraft 1.26.60 Release. Other builds need a matching loader. Use Install Mod for compatible client mods; installing the loader does not mean every mod will work.'), ('BetterRTX and RTX pack tuning', 'Install a compatible BetterRTX .rtpack preset or use the native RTX tuner for fog, emissivity and roughness. Presets require a compatible Minecraft version, renderer and active RTX pack. Original files are kept for restoration.'), ('Arke setup that respects your choices', 'When Arke is installed, the launcher applies recommended graphics settings once and explains any changes before play. Later customizations stay yours. A one-time warning explains when a change could affect shaders.'), ('Keep compatibility in mind', 'Client mods, Arke, ray tracing and DLSS via MetalFX remain experimental. Results depend on your Minecraft build, renderer and content. Back up important worlds before trying a new setup. Use the launcher’s removal controls and review your runtime settings when returning to a simpler setup.')]),
'controllers': ('Pick up your controller.', 'From the launcher to your next world.', [('Connect before you play', 'Pair your controller in macOS Bluetooth settings or use a USB data cable. DualSense gameplay has been checked over Bluetooth on both Rosetta and FEX with Blockintosh Wine 3.0. DualShock 4 and DualSense mappings are configured automatically; other devices and connection modes may vary.'), ('Move around the launcher', 'Use the D-pad or left stick to move the mint focus ring. A / Cross selects, B / Circle goes back, LB / RB switches pages, and the right stick scrolls. Bring the launcher to the front to navigate it with your controller.'), ('Pair a PlayStation controller', 'For DualShock 4, hold Share + PS until the light flashes. For DualSense, hold Create + PS. Then select the controller in macOS Bluetooth settings. Minecraft may display Xbox button labels.'), ('Leave the game when you need to', 'Save and leave your world through Minecraft first. Command–Option–Q quits the game; you can also hold D-pad Up + Y / Triangle for two seconds. These shortcuts stop the session immediately, so unsaved progress can be lost.'), ('A note on extra features', 'Touchpad gestures, gyro, adaptive triggers, controller audio and PlayStation button artwork are not part of the current mapping. Rumble and additional controller combinations still need wider hardware testing.')])
}
for slug,(title,subtitle,sections) in feature_bodies.items():
    body = intro('FEATURES / '+slug.upper(), title, subtitle)
    body += '<div class="wrap article-layout"><aside class="article-nav"><a href="features.html">← All features</a>'+''.join(f'<a href="{url}">{label}</a>' for _,label,_,url in features)+'</aside><article class="prose">'
    slot = 'play' if slug == 'native' else slug
    capture = screenshot(slot)
    if capture:
        body += capture
    elif slug in ('worlds', 'addons'):
        body += f'<img class="article-image" src="assets/{slug}.png" alt="Minecraft {slug} artwork" width="1024" height="1024">'
    body += ''.join(f'<section><h2>{heading}</h2><p>{text}</p></section>' for heading,text in sections)
    body += '<a class="button secondary" href="docs.html">Read the setup guide '+icon('arrow')+'</a></article></div>'
    page(f'feature-{slug}.html', title+' — Blockintosh', subtitle, body)

page('changelog.html', 'Changelog — Blockintosh', 'Read Blockintosh release notes from the published launcher update feed.', intro('FROM THE LAUNCHER UPDATE FEED', 'Every update.<br>One place.', 'Release notes are loaded directly from the same published feed the launcher uses.') + '''<section class="wrap content-section releases-section"><div id="release-status" class="notice" role="status"><h2>Loading release notes…</h2><p>Checking for published launcher updates.</p></div><div id="release-list" aria-busy="true"></div><noscript><div class="notice"><h2>JavaScript is needed to load the feed.</h2><p>You can also open the <a href="https://raw.githubusercontent.com/multision/blockintosh-releases/main/updates/appcast.xml">launcher update feed</a> directly.</p></div></noscript></section>''')

docs = '''<section id="requirements"><h2>Check your Mac</h2><p>Blockintosh requires an Apple Silicon Mac and your own Minecraft for Windows license. Choose a runtime and renderer that support your macOS version.</p><div class="table-scroll"><table><thead><tr><th>Component</th><th>Requirement</th></tr></thead><tbody><tr><td>Native launcher</td><td>macOS 15.0 or later</td></tr><tr><td>FEX gameplay</td><td>macOS 15.0 or later; VKD3D-Proton or experimental Mullion</td></tr><tr><td>Rosetta with bundled GPTK 4</td><td>macOS 27.0 or later; Rosetta installed</td></tr><tr><td>Rosetta with bundled GPTK 3</td><td>macOS 15.4 or later; Rosetta installed</td></tr><tr><td>Experimental Mullion</td><td>macOS 15.0 or later; Rosetta installed when using the Rosetta runtime</td></tr><tr><td>Game ownership</td><td>Microsoft account with a valid Minecraft for Windows license</td></tr></tbody></table></div><p>Blockintosh Wine 3.0 bundles both Rosetta and FEX runtimes. GPTK 3 is included; a separate download is no longer required. The Metal 3 fallback setting does not lower GPTK 4’s macOS requirement. Features and performance vary by Mac, Minecraft build and renderer.</p></section>
<section id="install"><h2>Install Blockintosh</h2><ol><li>Check the requirements above and the <a href="changelog.html">published release notes</a>.</li><li>Use Get Blockintosh to find the latest published download.</li><li>Extract the app and move it to Applications before opening it.</li><li>Follow the setup prompts. The packaged build includes its backend and runtimes; no developer checkout is needed.</li></ol><p>The app is still in beta and is not notarized. If macOS blocks it, verify the download’s origin and follow the installation notes for that release.</p></section>
<section id="accounts"><h2>Sign in and choose a build</h2><ol><li>Use your Microsoft Store account to verify ownership and acquire Minecraft through your own license.</li><li>Choose Release or Preview, then select and download the build you want.</li><li>Sign in to Xbox separately for online features.</li><li>Choose your profile and launch Minecraft.</li></ol><p>Minecraft is not included with Blockintosh. Keep sign-in codes and account information private.</p></section>
<section id="runtime"><h2>Choose how Minecraft runs</h2><p>Open <strong>Settings → Runtime</strong> to choose Rosetta or FEX. Rosetta offers GPTK 4, GPTK 3 and experimental Mullion. FEX uses VKD3D-Proton by default, with Mullion as an experimental alternative. Use the requirements above to choose a supported renderer.</p><p>Each profile keeps its runtime and graphics preferences. Graphics changes apply on the next launch. RTX ray tracing and DLSS via MetalFX are experimental and depend on your renderer, Minecraft build and compatible content; enabling a toggle does not establish compatibility.</p></section>
<section id="profiles"><h2>Worlds, profiles, and backups</h2><p>FEX and Rosetta share worlds and add-ons within a launcher profile. Separate profiles, Minecraft accounts, Release and Preview keep their own data.</p><p>The first launch brings older runtime content into the shared library and retains recovery backups. If two versions of a world differ, both stay as separate saves. Conflicting pack versions remain in backups. The launch log records their location.</p><p>Close Minecraft before archiving, restoring or removing content. Profile archives use <code>.bomprofile</code> files; restored profiles start offline. Reconnect the intended account and keep a separate backup of important worlds before testing new builds, runtimes or mods.</p></section>
<section id="addons"><h2>Import and manage add-ons</h2><p>Use the import flow or macOS Open With for <code>.mcworld</code>, <code>.mcpack</code>, <code>.mcaddon</code>, <code>.mctemplate</code> and <code>.mcskin</code> files.</p><p>To remove a pack, close Minecraft and open <strong>Add-ons → Installed → select the pack → Remove Pack</strong>. Multi-pack add-ons are removed one component at a time. Removing a template keeps worlds already created from it.</p></section>
<section id="enhancements"><h2>Optional client mods and shaders</h2><p>Open <strong>Add-ons → Enhancements</strong> for the LeviLamina client loader, BetterRTX presets and native RTX pack tuning. Close Minecraft before changing them. Client loader and shader overlays are specific to the selected profile, runtime and Minecraft build.</p><p>The current client loader supports Minecraft 1.26.60 Release. Other builds need a matching loader. BetterRTX requires a compatible preset, renderer and active RTX resource pack. The launcher explains unsupported combinations; compatibility with every mod or preset is not guaranteed.</p><p>With Arke installed, recommended graphics settings are applied once and explained before launch when they change. Your later customizations are preserved. Read the <a href="feature-enhancements.html">Enhancements overview</a> before experimenting.</p></section>
<section id="controllers"><h2>Use a controller</h2><p>Connect your controller before pressing Play. DualSense gameplay over Bluetooth has been checked on Rosetta and FEX. DualShock 4 and DualSense mappings are configured automatically; Minecraft may show Xbox button labels.</p><p>In the launcher, use the D-pad or left stick to move focus, A / Cross to select, B / Circle to go back, LB / RB to switch pages and the right stick to scroll. See the <a href="feature-controllers.html">controller guide</a> for pairing, quit shortcuts and hardware limits.</p></section>
<section id="updates"><h2>Launcher updates</h2><p>The launcher uses Sparkle to check the published update feed. The website’s <a href="changelog.html">changelog</a> reads that same feed.</p><p>Updates from recent releases can download only the changed parts. Sparkle checks the update before installing and falls back to the full download when needed. New installations always download the full app. Let installation finish and the launcher relaunch before continuing.</p></section>
<section id="troubleshooting"><h2>Troubleshooting</h2><h3>The game will not start</h3><p>Check your macOS version against the selected renderer, the selected Minecraft build and the active profile. Rosetta gameplay requires Rosetta installed. Open <strong>Launcher activity → Open Launch Logs</strong> for the actual failure before changing your setup.</p><h3>Online features are unavailable</h3><p>Check Microsoft Store ownership and Xbox sign-in separately. Refresh expired Xbox sign-in and confirm the intended account. Realms and Marketplace still need wider testing.</p><h3>A mod or shader setup stops working</h3><p>Check that the loader, mod, preset and Minecraft build match. Graphics changes can affect Arke shaders. Restore your previous settings or remove the enhancement through the launcher before testing again.</p><h3>The game freezes or a beta behaves unexpectedly</h3><p>Record the launcher version, Minecraft build, runtime, renderer, macOS version and the steps that caused the problem. Keep a backup of your worlds and include the matching launch log when reporting the issue.</p><h3>The website has no downloads or release notes</h3><p>The public feed may be temporarily unreachable. Try again later. An empty changelog does not affect local worlds or profiles.</p></section>'''
docs = docs.replace('</section>\n<section id="profiles">', '</section>' + screenshot('runtime') + '\n<section id="profiles">')
contents=[('requirements','Requirements'),('install','Installation'),('accounts','Accounts & builds'),('runtime','Runtime & graphics'),('profiles','Worlds & profiles'),('addons','Add-ons'),('enhancements','Enhancements'),('controllers','Controllers'),('updates','Updates'),('troubleshooting','Troubleshooting')]
page('docs.html', 'Documentation — Blockintosh', 'Blockintosh requirements, installation, Microsoft and Xbox accounts, profiles, backups, add-ons and troubleshooting.', intro('BLOCKINTOSH DOCUMENTATION', 'From first launch<br>to your next world.', 'The practical guide to setting up and using the beta.')+'<div class="wrap article-layout"><aside class="article-nav" aria-label="On this page">'+''.join(f'<a href="#{slug}">{label}</a>' for slug,label in contents)+'</aside><article class="prose">'+docs+'</article></div>')
questions=[('What is Blockintosh?', 'Blockintosh is an independent, experimental macOS launcher for Minecraft Bedrock on Apple Silicon. It brings builds, profiles, worlds, add-ons, and Xbox sign-in into a native app.'),('Do I need to own Minecraft?', 'Yes. You need a Microsoft account with a valid Minecraft for Windows license. Minecraft is acquired through your account and is not included with the launcher.'),('Will it run on an Intel Mac?', 'The current project targets Apple Silicon Macs. Intel Macs are not supported by this setup.'),('Which macOS version do I need?', 'The launcher and FEX require macOS 15.0+. Bundled GPTK 4 requires macOS 27.0+; bundled GPTK 3 requires macOS 15.4+. Experimental Mullion supports macOS 15.0+. Rosetta is needed when using the Rosetta runtime.'),('Will my worlds follow me between runtimes?', 'Yes. FEX and Rosetta share worlds and add-ons within the same launcher profile. Separate profiles, accounts, Release and Preview keep their own data. Older content is brought together on launch with recovery backups.'),('Can I use client mods and shaders?', 'Add-ons → Enhancements offers an experimental LeviLamina client loader, BetterRTX presets and RTX pack tuning. Compatibility depends on your Minecraft build, runtime and renderer. Arke setup applies recommended graphics settings once and preserves later customizations.'),('Can I use a controller?', 'Yes. You can navigate the launcher with a compatible controller. Bluetooth DualSense gameplay has been checked on Rosetta and FEX; other devices and connection modes still need wider testing.'),('Where are downloads and release notes?', 'The Get Blockintosh buttons use the published update feed. Changelog has its own page and reads the same feed. If it has not been published, the site will say so instead of linking to an unavailable download.'),('What is still being tested?', 'Realms, Marketplace, sustained performance, additional account combinations, and wider Mac compatibility remain beta validation work. Singleplayer, Vibrant Visuals, server joins, and in-game joining have been confirmed in development.'),('Is this an official Minecraft product?', 'No. Blockintosh is an independent community project and is not affiliated with or endorsed by Mojang, Microsoft, or Apple.')]
page('faq.html','Frequently asked questions — Blockintosh','Answers about Blockintosh compatibility, Minecraft ownership, downloads and the beta.', intro('A FEW THINGS TO KNOW', 'Before you press play.', 'Answers to the most common questions about the beta.')+'<section class="wrap content-section"><div class="faq-list">'+''.join(f'<details><summary>{q}<span>+</span></summary><p>{a}</p></details>' for q,a in questions)+'</div></section>')
print(f'Built {len(list(DIST.glob("*.html")))} static public pages.')
pending = [slot for slot, capture in screenshots.items() if not capture['src']]
if pending:
    print('Screenshot pass pending: ' + ', '.join(pending))
