# Third-party source notices

The packaged Python backend uses the prebuilt Homebrew arm64 Sequoia
bottles of OpenSSL 3.6.2, XZ Utils 5.8.4, SQLite 3.54.1 and mpdecimal 4.0.1. Their download checksums and exact
library/notice members are pinned under launcher_native_libraries in
sources.lock.json. The OpenSSL Apache-2.0 license and liblzma COPYING,
COPYING.0BSD and AUTHORS notices are included in the bundle's licenses directory.
SQLite’s upstream README is retained as launcher-sqlite-README.txt; mpdecimal’s
COPYRIGHT.txt is retained as launcher-mpdecimal-COPYRIGHT.txt.
These private copies replace build-machine dependencies requiring newer macOS;
Wine and GPTK inputs are pinned separately as described below.

The PE stack-reserve adjustment in scripts/wine-handoff.py is adapted from
BedrockOnLinux bol/fixups.py, MIT licensed. Its source checkout retains the
upstream LICENSE.

The patch in patches/xodus modifies GPL-3.0 Xodus source and is part of that
GPL-licensed derivative. Xodus's license is retained in upstream/xodus/LICENSE.
The rebuilt binary's corresponding source is the pinned tree with the five
BedrockOnLinux patches and the listed local macOS patches applied.

The experimental Blockintosh unified-auth engine is also a GPL-3.0 Xodus
derivative. It adds the shared-session sign-in patch supplied by Avery Felts
and the private credential transport in native/BlockintoshCore. The build
script stages the pinned source, all reviewed patches and that overlay under
artifacts/unified-auth/source. Experimental app packages include this complete
corresponding engine source (without build caches) under
Contents/Resources/backend/sources/blockintosh-core, including Xodus's LICENSE.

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

The build-46 runtime is built from community mcSoda recipe commit
2e65fdd4d801f6df18b96966db5cd93d4f6782b7:
https://github.com/koels-net/mcsoda/commit/2e65fdd4d801f6df18b96966db5cd93d4f6782b7 .
Its Valve Wine base is 7fc704ef49c50e9702c9983a5250d5738697bb04.
The local archive, runtime tree, core components, upstream patches and patched
Wine source diff are pinned in sources.lock.json. There is no published release
asset for this build. Upstream patches 0009–0012 replace the identical local
copies; no additional local driver patch is applied. Wine and its compiled
libraries target macOS 15.4 with newer-API availability errors enabled. Packaging
rejects newer deployment targets before relocating native dependencies and
ad-hoc signing; it does not lower their declarations to claim compatibility.

Wine and CrossOver msync retain LGPL-2.1-or-later terms;
licenses/Wine-LGPL-2.1.txt is included. The runtime also includes DXMT, MoltenVK,
wine-mono, wine-gecko, FreeType, SDL2, GnuTLS and its dependencies. Retain their
installed notices and corresponding source/build materials with redistribution.
The exact recipe and Wine base are pinned, but build paths, tools and all
transitive source archives are not fully locked for bit-reproducible builds.
The recipe and patched Wine source remain in upstream/mcsoda (which may link
to a local build directory). Complete corresponding-source availability remains
a public-release requirement. This release does not use GameHub Wine 11.

Blockintosh adds the complete Apple GPTK 4 beta 3 redistributable from the
locally downloaded evaluation image. License.rtf, Acknowledgements.rtf,
Read Me.rtf and framework notices remain under runtime/downloads/gptk-4.0-3.
Apple components remain subject to those terms. The optional GPTK 3 installer
uses the checksum-pinned NorseGaud/siliconcellar-renderers r1 mirror, extracting
only the complete framework, bridge and matched Direct3D components. The
Apple license, acknowledgements and readme PDFs are pinned to Sikarugir
revision 9bfd1b8292747687266462ab6e2fe1561d14a730 and retained in licenses/
and the installed renderer. The original framework LICENSE also remains intact.
The in-launcher flow displays Apple's license before the optional download.
Minecraft, profiles and credentials are excluded.

Native frame pacing is implemented by the launcher-owned
native/metal_frame_pacing.m, built as libBlockintoshMetal.dylib. It uses public
Objective-C/CAMetalLayer methods and does not modify the Wine runtime binaries.
See docs/mcsoda.md and docs/frame-pacing.md.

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
WineGDK source. The local patches in patches/gdk/, including the missing
server-certificate guard, are LGPL-2.1-or-later WineGDK derivatives. Their
checksums are recorded in sources.lock.json. Corresponding source is the pinned
xgameruntime module with the listed BedrockOnLinux follow-ups and these patches;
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

The private 0.6.6 build 68 FEX runtime uses the official MetalSharp Wine 5.0
relocatable archive, source commit 7b2c7fe70c3bcdf7a3daa0f0d0c0a644091c38a1.
It pins Wine fd0fa901a625d87dc4eff65a481045eb6666190e (LGPL-2.1-or-later),
FEX 6f23d9e8e2b24a967f27234e6d5efa83e3e9566e (MIT), Mullion
fd11e7fe4a4ed8e0aaf5c8b4f1e61a5379068521 (LGPL-2.1-or-later), and
VKD3D-Proton-MacOS 5.0 / 54537b668dad054b0bcebe7525435c84a205f014
(LGPL-2.1), with matched DXGI/DXVK (zlib), MoltenVK (Apache-2.0), NGX cores
and NVAPI. The release's other libraries and notices are retained in
runtime/metalsharp-5.0-blockintosh8/share/licenses and beside the graphics modules.
MetalSharp's own build glue and documentation are AGPL-3.0; WineMetalGL is LGPL-3.0.
Apple's Metal Shader Converter is unmodified and keeps its original signature,
license and acknowledgements in share/licenses/metal-shaderconverter.

Blockintosh rebuilds only the native Wine core and window/input driver with
patches/metalsharp5; upstream now supplies automatic MetalFX display scaling.
The selected renderer's own NGX and NVAPI implement optional DLSS via MetalFX;
no NVIDIA game feature DLLs are added. Exact archive, patch and output hashes
are recorded in sources.lock.json. Build instructions and pinned source URLs
are in docs/runtime-selection.md and scripts/build-metalsharp5-runtime.py.

## Blockintosh Wine 4.0 and optional enhancements

Both current runtime lanes use aaf2tbz/blockintosh-wine v4.0, based on
MetalSharp Wine 8.0, with VKD3D-Proton-MacOS 6.0, Mullion alpha 4 and
WineMetalGL 4.0.0. The Rosetta lane also includes DXVK-MacOS 3.1.1-macos.4. Signed bundles
retain their share/licenses trees, including Apple’s unmodified GPTK licenses
and acknowledgements. Source and archive pins are in sources.lock.json.
https://github.com/aaf2tbz/blockintosh-wine/releases/tag/v4.0

LeviLamina and its dependencies are downloaded only on request from their
official LiteLDev repositories; upstream license files in placed payloads are
kept. LeviLamina is LGPL-3.0/GPL-3.0 software; see its upstream license/EULA.
https://github.com/LiteLDev/LeviLamina

BetterRTX presets are user-selected third-party shader files, subject to their
authors’ terms. https://bedrock.graphics/

The native pack tuner implements Minecraft fog/MER formats independently. It
does not redistribute or embed the Windows Vanilla RTX App or its source code.
The upstream project is linked in the launcher for attribution and reference.
https://github.com/Vanilla-RTX/Vanilla-RTX-App
