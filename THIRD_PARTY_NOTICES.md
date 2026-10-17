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

The standalone blockintosh.pickers DLL uses the pinned WineGDK storage picker
and HSTRING vector implementation (Copyright 2026 BedrockOnLinux contributors,
LGPL-2.1-or-later). Its local macOS transport is in native/winrt/macos_picker.h,
with the adaptations in patches/winegdk/0004-native-macos-file-picker.patch and
0006-native-macos-save-picker.patch. Window ownership and modal message
dispatch are integrated by 0008-native-picker-modal-loop.patch. The legacy WinRT save picker is adapted
from the pinned BedrockOnLinux winegdk-native5/0010 patch, retained with its
LGPL-2.1-or-later notices in patches/winegdk/0005-file-save-picker.patch.
The selected-path save result is in native/winrt/macos_storage_file.h.
The StorageFile activation factory and caller-apartment completion in
patches/winegdk/0007-native-picker-completion.patch are adapted from the pinned
BedrockOnLinux winegdk-native5/0002 patch, retaining its LGPL-2.1-or-later notices.
The Swift NSOpenPanel/NSSavePanel helper and Python per-launch bridge are local sources.

The 0.6.3-beta build 20 runtime is McSoda 11.0-4 from Bottles, replacing
GameHub Wine. Its LGPL-2.1 notice is retained in licenses/McSoda-LGPL-2.1.txt
and runtime/wine/share/mcsoda/COPYING.LIB. Corresponding build recipes and
macOS patches are pinned to bottlesdevs/wine commit
5cf808c6e2259ffbb8d55e8d4049948d198b8019:
https://github.com/bottlesdevs/wine/tree/5cf808c6e2259ffbb8d55e8d4049948d198b8019
The runner's share/mcsoda/SOURCES.json identifies its Valve Wine base and
CrossOver 26.3.0 FOSS inputs; sources.lock.json retains those references.
Upstream McSoda is built without D3DMetal. Blockintosh adds the complete Apple
GPTK 4 beta 3 redistributable from the locally downloaded evaluation image.
Its License.rtf, Acknowledgements.rtf, Read Me.rtf and framework notices are
preserved under runtime/downloads/gptk-4.0-3. Apple components remain subject
to those terms. FEX, Minecraft, profiles and credentials are excluded.

Build 22 rebuilds McSoda's Mac driver only with the local LGPL Wine derivative
patch patches/mcsoda/0001-separate-relative-raw-mouse-motion.patch. Original
source notices are retained. The beta source archive includes the exact
prepared driver source and upstream recipe/source inputs; docs/mcsoda-mouse.md
describes the component rebuild against unchanged pinned McSoda core binaries.
sources.lock.json records the original component, patched input and source hashes.
Build 23 adds the local LGPL Wine derivative patch
patches/mcsoda/0002-update-d3dmetal-surfaces-on-resize.patch to the same driver.
It retains the upstream runtime core and corresponding source/rebuild materials.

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
checksums and exact archive member. No delegate binary is committed in this
source distribution; the local beta app includes the checksum-verified delegate.
Its runtime packaging and redistribution terms
remain separate from the LGPL source modules above.

The read-only GameInput archive reader uses olefile 0.47 (BSD-2-Clause) to read
the licensed player-owned MSI container, and macOS libarchive to decompress its
embedded cabinets. olefile’s installed distribution retains its license notice
in the bundled Python environment. GameInput payloads are extracted on the
player’s Mac; no Microsoft GameInput binaries are added to the distributed app.
