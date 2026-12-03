# Blockintosh 0.7.1 Beta · Build 85

0.7.1-beta build 85: Minecraft for iOS runs natively on your Mac (experimental), controllers work in the Steam copies of Dungeons, Dungeons II and Legends, games start sooner, Play turns into Stop while a game is open, Dungeons mods can be uninstalled from their page, and the new look gets a bell, a pixel theme button and smoother tabs.

## What's new since build 84?

- Minecraft for iOS, running natively, as an experiment. Turn on "iOS edition (Blockintosh Native)" in Settings → Experimental, then choose iOS under Install a build. The launcher walks you through getting your own copy with your Apple Account: it installs ipsw (blacktop's tool, from Homebrew) and sets it up, then downloads the newest Minecraft for iOS your account owns, decrypts it on this Mac, checks every part and adds it to your library as a build. Already have a decrypted copy? Add it instead. Your administrator password goes only to macOS, and your Apple Account sign-in only to ipsw. Minecraft for iOS isn't included: you need your own copy on your Apple Account.

- The iOS edition runs on Apple silicon with Metal, without Wine, through PearRuntime. It's the mobile edition: its worlds are kept apart from your Windows builds, and the Windows enhancements (LeviLamina, BetterRTX, DLL injection) don't apply to it. It renders at your Mac's real resolution instead of iPad scaling, and follows window resizes and full screen in every graphics mode, filling the window under the title bar. Keyboard and mouse work like a Mac game: no beep on every key press, Esc stays in the game, and the cursor hides and locks while you play and moves freely in menus. VSync and the frame limit in Settings → Display & performance apply to it (VSync off runs uncapped), and quitting closes it cleanly.

- Controllers work in the Steam copies of Minecraft Dungeons, Dungeons II and Legends. Blockintosh now sets up Wine's SDL controller bus before the game starts, so the game finds your controller. Wine's crash dialog no longer pops up over those games either.

- Games start sooner. Minecraft's Windows builds reach their window in about 8 seconds instead of 14, Dungeons in 13.5 instead of 19, Dungeons II in 11 and Legends in 10 (on our test Mac, from the second launch on). Blockintosh signs in to Xbox while it checks the installation (and, for Steam copies, while Steam starts), checks the installation once instead of twice, sets up the licensed game's RAM disk in a tenth of the time and remembers what Wine says about your user. Steam copies start as soon as Steam has signed in: Blockintosh reads Steam's own log instead of asking Wine every few seconds, a question that once kept Dungeons II waiting 45 seconds after Steam was ready.

- While a game is open, its Play button turns into a red Stop button, in both looks and whatever theme you pick. Stop closes the game the way Cmd+Opt+Q does, for Bedrock (Windows and iOS builds), Dungeons, Dungeons II and Legends.

- Uninstall Dungeons and Dungeons II mods from their page. An installed file's "Installed" label is now a red Uninstall button. It asks first, and the mod's files are kept in Blockintosh's removed-mods folder in case you want them back; your game folder isn't touched. Mods in the game folder's own ~mods are still removed there, in Finder.

## smaller updates

- The new look: the pointing-hand cursor over buttons and tabs, an underline that slides to the tab you pick, tabs that stay clickable above the hero, and tab names that no longer wrap in a narrow window.

- The notifications button is a bell (a pixel bell in the new look, a system one in the classic look) instead of your Xbox picture.

- The theme button matches the bell, with Streamline's pixel paint palette, and the new look's header no longer shows status text beside it.

- The launcher no longer redraws itself on every frame while it's open, so it uses less CPU and power.

- iOS builds show an "iOS EDITION" banner on the Play page, like Windows 10 Edition builds.

- A new Experimental card in Settings, between Minecraft Startup and App & Storage, gathers the experiments in one place, whichever game or runtime is selected: Windows 10 Edition builds, the iOS edition and Xbox achievements (which was in Accounts).

## requirements

Requirements haven't changed. Apple silicon and macOS 15+ are required for the launcher and FEX. GPTK 4 needs macOS 27+, GPTK 3 needs macOS 15.4+, and Mullion supports macOS 15+. Rosetta gameplay needs Rosetta installed. You need your own Minecraft for Windows license; Minecraft isn't included. Dungeons, Dungeons II and Legends need your own copy too, from the Microsoft Store, Xbox Game Pass or Steam. The iOS edition needs Homebrew (to install ipsw) and your own Minecraft for iOS on your Apple Account.

## how it plays

Minecraft Bedrock plays stably across supported Macs on both Rosetta and FEX: singleplayer, Vibrant Visuals, Xbox sign-in, servers, Realms and joining friends all work. The iOS edition is new: it has been played with Minecraft 1.26.62, in worlds and menus, windowed and in full screen, in Fancy and Vibrant Visuals.

## known issues

- Marketplace only lets you get free content. Purchases aren't available.

- Xbox achievements are still a work in progress.

- Some Windows 10 Edition builds only start on Rosetta with GPTK. If one won't launch on FEX or Mullion, switch the profile's runtime.

- Windows 10 Edition 0.16 through 1.0.0.16 have no mouse support. That's in the game itself, and there's no fix yet; use a controller or the keyboard.

- After a resize or a full screen change, the iOS edition rebuilds its graphics, so the picture can pause for a moment. With VSync off it runs at your display's rate for a few seconds after leaving full screen.

## beta notes

Still a beta. The iOS edition is new here, so expect rough edges and send us the launch log in Discord. Back up important worlds before changing builds, runtimes or client mods.
