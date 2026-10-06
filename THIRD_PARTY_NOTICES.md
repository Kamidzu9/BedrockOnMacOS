# Third-party source notices

The PE stack-reserve adjustment in scripts/wine-handoff.py is adapted from
BedrockOnLinux bol/fixups.py, MIT licensed. Its source checkout retains the
upstream LICENSE.

The patch in patches/xodus modifies GPL-3.0 Xodus source and is part of that
GPL-licensed derivative. Xodus's license is retained in upstream/xodus/LICENSE.
The rebuilt binary's corresponding source is the pinned tree with the five
BedrockOnLinux patches and the listed local macOS patches applied.

The WineGDK DLLs are built from LGPL Wine/WineGDK source with the indicated
BedrockOnLinux follow-up patches. Its corresponding build inputs and source
remain under upstream/WineGDK, artifacts/gdk-build, artifacts/winrt-build and
artifacts/gameinput-build. The local WinRT modifications in patches/winegdk
are LGPL-2.1-or-later Wine derivatives. Original copyright and license
headers are retained in copied and patched sources.

GameHub, FEX, GPTK and Minecraft binaries remain local external inputs.

The independently downloaded Gcenx Wine runtime and the Microsoft GameInput
redistributable from the licensed game remain local external inputs. They
are not redistributed by this repository.

The version-catalogue URL validation in scripts/launcher_service.py is adapted
from BedrockOnLinux bol/xodus.py, MIT licensed, copyright 2026 BedrockOnLinux
contributors. The full notice is retained in licenses/BedrockOnLinux-MIT.txt.
The SwiftUI interface is a native rewrite; Linux-specific engine, Qt, X11,
Wayland and package-manager code is not included in the app.

The account-aware content-folder selection and pack classification in
scripts/launcher_content.py follow BedrockOnLinux bol/content.py, MIT licensed
(copyright 2026 BedrockOnLinux contributors). The full notice is in
licenses/BedrockOnLinux-MIT.txt. Transactional archive staging and world export
are local implementations. The profile Keychain patch 0007 is part of the
GPL-3.0 Xodus derivative; its corresponding source is pinned Xodus with all
listed upstream/local patches applied.

The signed Xbox device/XSTS/SISU chain in scripts/xbox_preauth.py and
transactional Wine registry writer in scripts/offline_registry.py are adapted
from the pinned BedrockOnLinux bol/auth.py and bol/wine_registry.py (MIT,
copyright 2026 BedrockOnLinux contributors). The macOS port uses profile-scoped
Apple Keychain for canonical refresh tokens and disables automatic service
offer/terms acceptance. The full upstream notice remains in
licenses/BedrockOnLinux-MIT.txt. The isolated signing environment depends on
cryptography (Apache-2.0 OR BSD-3-Clause), cffi (MIT), and pycparser (BSD-3-Clause);
installed package distributions retain their license files. No dependency
binaries are committed.

The standalone windows.web JSON runtime is built from the pinned LGPL
WineGDK source. patches/gdk/0001-json-failed-output-cleanup.patch is a local
LGPL-2.1-or-later WineGDK derivative. Corresponding source is the pinned
xgameruntime module with the listed BedrockOnLinux follow-ups and this patch;
original notices are retained. No GameHub engine installation is modified.


The optional native Windows GDK threading delegate is obtained locally from
Weather-OS/GDK-Proton release10-32, using the archive and DLL checksums pinned
by the referenced BedrockOnLinux release. sources.lock.json records those
checksums and exact archive member. No delegate binary is committed or bundled
in this source distribution. Its runtime packaging and redistribution terms
remain separate from the LGPL source modules above.
