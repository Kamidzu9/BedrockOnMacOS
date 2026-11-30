# Open-source release checklist

Work to finish before the repository is made public under AGPL-3.0-only. This
replaces the PolyForm Shield checklist from the earlier licensing draft.

## Rights and consent

- [ ] Every person with commits in the history agrees in writing to license
      their existing work under AGPL-3.0-only. Until now the repository had no
      license, so this is needed for code already written. Current authors in
      `git log`: Mason, Avery Felts, koels.
- [ ] Confirm the copyright line. `LICENSING.md` uses "the Blockintosh
      contributors". Replace it with a person or legal entity if the team
      prefers.
- [ ] Confirm "version 3 only". The notices use `AGPL-3.0-only`. Switching to
      `AGPL-3.0-or-later` later is possible, but going the other way is not
      for copies already released.
- [ ] Confirm who decides on uses of the Blockintosh name and logo, and
      update `TRADEMARKS.md` if a named owner or contact address should
      appear there.

## Third-party compliance

- [ ] Confirm the source for every bundled binary is published or offered:
      Blockintosh Wine 6.0, the patched Xodus engine, the WineGDK modules and
      the DLL injector. Wine and Xodus have their own source requirements.
- [ ] Confirm Apple's GPTK license allows redistributing the GPTK 4 beta
      D3DMetal components inside the app. The notices describe it as coming
      from an evaluation image.
- [ ] Confirm the redistribution terms of the GDK-Proton threading delegate.
- [ ] Confirm the origin of every image in
      `native/BedrockOnMacOS/Sources/BedrockOnMacOS/Resources`,
      `native/MinecraftGameHost/Resources` and `sites/blockintosh/dist/assets`.
      Minecraft logos, artwork and screenshots belong to Mojang and Microsoft
      and are not licensed under the AGPL. Anything that is not the team's own
      work or clearly allowed should be replaced or listed in
      `THIRD_PARTY_NOTICES.md`.
- [ ] Check that each packaged app contains `LICENSE`,
      `THIRD_PARTY_NOTICES.md` and the `licenses` folder under
      `Contents/Resources/backend`.

## Repository cleanup

- [x] Remove or rewrite internal hand-off notes that are not useful to the
      public: `HANDOFF.md` and `docs/next-chat-handoff.md` are removed;
      `docs/unified-auth-handoff.md` keeps its implementation notes without
      personal inputs. (November 2026)
- [x] Replace personal home-folder paths (`/Users/...`) in docs, scripts and
      tests with generic paths. `git grep /Users/` lists them.
- [x] Decide whether `sites/blockintosh/.openai/hosting.json` should be
      public: it's untracked and ignored.
- [x] Run a secret scan over the full history, not just the current tree.
      No keys, tokens, private keys or credential files were found in any
      branch (November 2026). Commit author emails stay in the history.

## GitHub settings

- [ ] Branch protection on `main`: pull requests required, at least one
      approval, passing checks, no force pushes.
- [ ] Turn on private vulnerability reporting (`SECURITY.md` points to it).
- [ ] Set the repository license to AGPL-3.0 so GitHub detects `LICENSE`.
- [ ] Optional: add `.github/CODEOWNERS` with the maintainers' handles.
