# Licensing

Blockintosh is free software. The project's own code is licensed under the
**GNU Affero General Public License, version 3 only** (SPDX identifier
`AGPL-3.0-only`). The full license text is in [LICENSE](LICENSE).

Some files in this repository come from other projects and keep their own
licenses. Those files are listed below and in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). The AGPL does not replace
their terms.

## Copyright notice

```
Blockintosh, a native macOS launcher for Minecraft Bedrock Edition
Copyright (C) 2026 the Blockintosh contributors

This program is free software: you can redistribute it and/or modify it
under the terms of the GNU Affero General Public License, version 3, as
published by the Free Software Foundation.

This program is distributed in the hope that it will be useful, but WITHOUT
ANY WARRANTY, without even the implied warranty of MERCHANTABILITY or
FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License
for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
```

This notice is adapted from the "How to Apply These Terms" section at the end
of the license. The contributors are listed in
[CONTRIBUTORS.md](CONTRIBUTORS.md) and in the Git history.

## What the AGPL covers

Unless a file or folder below says otherwise, everything in this repository is
under AGPL-3.0-only. That includes the SwiftUI launcher in `native/`, the
Python backend in `scripts/` and `bedrock_macos.py`, the native helpers, the
tests, the documentation and the website source in `sites/blockintosh`.

## Files under other licenses

| Path | License | Origin |
|---|---|---|
| `scripts/offline_registry.py`, `scripts/xbox_preauth.py` | MIT | Adapted from BedrockOnLinux. Notice in `licenses/BedrockOnLinux-MIT.txt` |
| Ported parts of `scripts/wine-handoff.py`, `scripts/launcher_service.py`, `scripts/launcher_content.py` | MIT notice retained, file as a whole AGPL-3.0-only | Adapted from BedrockOnLinux |
| `patches/xodus/`, `native/BlockintoshCore/` | GPL-3.0 | Changes to Xodus. They are part of the GPL Xodus derivative |
| `patches/winegdk/`, `patches/gdk/`, `native/winrt/` | LGPL-2.1-or-later | Changes to WineGDK and Wine |
| `patches/mcsoda/`, `patches/metalsharp/`, `patches/metalsharp5/` | LGPL-2.1-or-later | Changes to Wine based runtimes |
| `patches/mullion/` | LGPL-2.1-or-later | Changes to Mullion |
| `patches/vkd3d/` | LGPL-2.1 | Changes to VKD3D-Proton |
| `patches/kosmickrisp/` | MIT | Changes to Mesa's KosmicKrisp driver |
| `tests/graphics_rov_shaders.h` | LGPL-2.1 | VKD3D-Proton test shaders. License kept beside it |
| `licenses/` | Each file's own terms | Upstream license texts and Apple's GPTK notices |

A patch file is a change to another project. It is offered under that
project's license so it can be merged back upstream and so the patched
result stays compatible.

## Names, logos and game content

The AGPL covers code and documentation. It does not grant any trademark
rights. See [TRADEMARKS.md](TRADEMARKS.md) for how the Blockintosh name and
logo may be used.

Minecraft, Mojang, Xbox, Microsoft and Apple names, logos, artwork and
in-game screenshots belong to their owners. They are not licensed under the
AGPL. The repository uses them only to identify the game and the platform.
No Minecraft game files are included.

## If you redistribute Blockintosh

The AGPL lets anyone use, study, change and share Blockintosh, including in
commercial or competing products. In return, every copy has to stay free
software. When you share a copy, built or as source, you need to:

1. Keep the license, the copyright notice and the third-party notices.
2. Offer the complete corresponding source for any binary you ship. That
   includes your own changes and the build scripts needed to rebuild it.
3. License your changes under AGPL-3.0-only.
4. Mark your version as changed, with a date, so people can tell it apart
   from the original.
5. Keep any "Appropriate Legal Notices" the app shows, as described in
   section 5 of the license.
6. Follow the separate license of every third-party component you include.
   Some of them, such as Wine and Xodus, have their own source requirements.

If you change Blockintosh and let people use your changed version over a
network, section 13 of the AGPL also asks you to offer those users the source.

A modified build must not be presented as an official Blockintosh release.
That is a trademark matter, not a license restriction. See
[TRADEMARKS.md](TRADEMARKS.md).

## Third-party components

Blockintosh downloads or bundles several runtimes and libraries, including
Wine, FEX, Mullion, VKD3D-Proton, MoltenVK, DXMT, Apple's Game Porting
Toolkit, Xodus, WineGDK, Sparkle and a private Python build. Each keeps its
own license. The complete inventory, with source and compliance notes, is in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Apple's Game Porting Toolkit is proprietary. It is not covered by the AGPL,
and its own license applies to anyone who downloads or redistributes it.

## Contributions

Contributions are accepted under the same license as the files they change.
See [CONTRIBUTING.md](CONTRIBUTING.md) and
[CONTRIBUTOR-TERMS.md](CONTRIBUTOR-TERMS.md).

## Questions

Open an issue on the
[project repository](https://github.com/multision/BedrockOnMacOS/issues) or
ask in the [Blockintosh Discord](https://discord.gg/GhkEQ6zz9R). This page is
a summary. The license text in [LICENSE](LICENSE) is what applies.
