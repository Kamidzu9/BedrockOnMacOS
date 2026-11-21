# Contributing to Blockintosh

Bug reports, compatibility fixes, documentation, tests and new features are
all welcome.

## How to contribute

1. For a large or architectural change, open an issue first so we can agree
   on the approach before you spend time on it.
2. Create a branch and open a pull request against `main`, or against the
   development branch the maintainers point you to.
3. Describe the change, link the issue, and list the Macs, macOS versions,
   runtimes and renderers you tested. Attach relevant logs, with access
   tokens, credentials and personal data removed.
4. Run the regression tests before you submit. See the
   [README](README.md#tests).
5. Do not submit code copied from proprietary SDKs, code from unauthorized
   decompilation, or code under a license that is incompatible with
   AGPL-3.0-only.
6. Keep existing copyright headers, license notices and third-party
   attributions. If you add third-party code, record it in
   [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and the table in
   [LICENSING.md](LICENSING.md).
7. Do not change the licensing files (`LICENSE`, `LICENSING.md`,
   `THIRD_PARTY_NOTICES.md`, `TRADEMARKS.md`, `CONTRIBUTOR-TERMS.md`) without
   agreement from the maintainers.
8. Read [CONTRIBUTOR-TERMS.md](CONTRIBUTOR-TERMS.md) and tick the licensing
   checkbox in the pull request template.

The maintainers review code quality, security, compatibility, architecture
and licensing before merging. A pull request may be declined or sent back for
changes.

## Changes to other projects

Changes to Wine, WineGDK, Xodus, Mullion, VKD3D-Proton and other upstream
projects live as patch files under `patches/`. They are licensed under the
upstream project's license, not the AGPL, so they can be sent upstream. Keep
each patch's original headers, and update its checksum in
`sources.lock.json` when you change it.

## Credit

Your commits credit you in the Git history. You are welcome to add your name
to [CONTRIBUTORS.md](CONTRIBUTORS.md) in your pull request. Notable changes
may also be mentioned in release notes.

## Forks

Forks are welcome. The AGPL lets you change and share Blockintosh, including
in your own product, as long as your version stays under the AGPL with its
source available. See [LICENSING.md](LICENSING.md). Please give a public fork
its own name and icon. See [TRADEMARKS.md](TRADEMARKS.md).

## Security

Please do not report security problems in public issues. Use GitHub's
private vulnerability reporting on the repository, or contact a maintainer
privately in the [Blockintosh Discord](https://discord.gg/GhkEQ6zz9R).
