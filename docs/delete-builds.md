# Deleting Minecraft builds

Builds → Your library: each build card has a trash button beside Reveal. It
asks for confirmation (naming any profiles that use the build), then runs
`launcher_service.py delete-build --game-dir <build>`.

The backend only removes a folder it discovered itself as an installed build
(`installed_games()`), and only inside the launcher's own library
(`games/<edition>/…` or the legacy `Minecraft` folder). It holds the operation
lock and refuses while Minecraft is running. The folder is renamed to
`.deleting-<name>` first, so the build leaves the library at once even if
removing its files is interrupted; anything left behind is reported with its path.

Profiles, worlds, packs, enhancements (LeviLamina, BetterRTX, DLL injection),
settings and sign-ins live outside the build and are kept. Profiles that had
the deleted build selected forget it and choose another build. Reinstalling the
same version from Builds works as before.
