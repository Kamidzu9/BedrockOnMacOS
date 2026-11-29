# Transition backups

Every Blockintosh build uses the player's one data folder (`~/Library/Application Support/BedrockOnMacOS`): releases,
test builds and prototypes, ad hoc or Developer ID signed. Signing doesn't change where data lives. It only changes
which app macOS lets read the Keychain without asking, and 0.7.0 asks every account to sign in once more anyway (see
[unified-auth.md](unified-auth.md)).

What a different build can change is the launcher's own state and the Wine prefixes: a newer Wine upgrades a prefix's
registry the first time it runs it. So the first time a build with a different identity (bundle identifier, version,
build, channel or signing authority) runs any launcher command, `scripts/launcher_transition.py` saves:

- the launcher's state files: `account-selection.json`, `launcher-settings.json` and the other files at the top of the
  data folder, each account's `account.json` and `gamerpic.json`, profiles' `profile.json`, and `default/*.json`;
- every prefix's registry hives and markers (`system.reg`, `user.reg`, `userdef.reg`, `.update-timestamp`,
  `.blockintosh-*.json`), for GDK profiles and Windows 10 Edition prefixes alike.

Worlds, packs, games and prefixes' `drive_c` are not copied: launcher updates don't change them. Credentials are not
copied either: they stay in the Keychain, and account folders' secret files (`winegdk-preauth`) stay where they are.

Snapshots are in `transition-backups/` in the data folder, newest five kept. Settings → Advanced compatibility →
**Restore from before an update** lists them; restoring first saves the current state as its own snapshot, so a
restore can be undone. From a terminal: `launcher_service.py transition-list` and
`launcher_service.py transition-restore --snapshot <name>`. A restore puts the saved files back; files a newer build
added (a new account entry, say) stay.
