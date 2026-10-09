# Bedrock on macOS — next chat handoff

Updated 2026-10-09. Workspace: `/Users/multision/Desktop/GitHub Desktop/BedrockOnMacOS`.

## Latest KosmicKrisp filtered sampling work — 2026-10-09

Continue from `artifacts/graphics-investigation/mesa-kosmickrisp-reduction-source`
and `kosmickrisp-sparse-reduction-local`, using the complete 45-file
`patches/kosmickrisp/bedrock-sparse-reduction.patch`. Cache ABI is 144. Read
[private filtered sampling](kosmickrisp-sparse-reduction.md) for reproduction,
precision rules and limits. The ABI-112/96/64/56 packages remain preserved.

Sparse 2D/array sampling now implements bilinear/trilinear filtering, per-tap
residency, component-wise MIN/MAX reduction, sampler LOD bounds/bias, fractional
image-view minimum LOD and SPIR-V MinLod. Dense 2D/array MIN/MAX and fractional
view minimum LOD use native texel reads with software filtering. Border component
replacement and double-applied sampler bias were corrected. Public sparse and
sampler-min/max capabilities remain false; both private sparse flags are required.

The exact signed universal driver passes 3,870 native GPU scenarios: 2,108 new
filter scenarios (207,224,832 comparison flags), 240 original color scenarios,
236 image cases and the full 1,286-case rendering regression. Both shader
rejections and both default-off rejections pass. The new matrix covers 13 sparse
and 18 dense formats, 17 scenarios, ARM64/x86_64 and image-only/combined flags;
1,244 software scenarios retain strict 0.000002 tolerance, while 864 native
weighted-control scenarios use the documented hardware precision bound. The
aggregate auditor `scripts/verify-kosmickrisp-sparse-reduction.py` passes and
writes `kosmickrisp-sparse-reduction-integration-verification.json`.

Wine exits zero with direct/ExecuteIndirect red/green and 2,560 ROV values passing.
It still rejects 12_0/12_1: tiled resources 0, ROVs 1, conservative rasterization
0. Minecraft gameplay is not verified. Next driver work remains additional sparse
texel sizes/compression, gather/shadow/cube/aniso, other views and attachments,
alias/coherency and sparse texel buffers, broader dense MIN/MAX, and conservative
rasterization tier 1. Implicit fragment derivatives and float16 texture outputs
need dedicated tests. Do not expose full tiled-resource tier 2 from this subset.

Patch SHA256 `53ccc69e6c6cfff9a729815a540af082399eb41595cb2272522d3b2f3bcfe1b8`;
driver SHA256 `2faa5f33d59ceb77317d0f4510f9023e328a7a74bf6058159436438cad49db70`.
The patch applies cleanly and byte-matches all 45 tested source files.
The intermediate ABI-128 filter package is diagnostic, not an accepted baseline.

## Preserved KosmicKrisp sparse color work — 2026-10-09

Continue from `artifacts/graphics-investigation/mesa-kosmickrisp-color-source`
and `kosmickrisp-sparse-color-local`, using the complete 45-file
`patches/kosmickrisp/bedrock-sparse-color.patch`. Cache ABI is 112. Read
[private sparse color images](kosmickrisp-sparse-color.md). The ABI-96 image
package below is preserved with its successful full rendering audit.

Twenty 32-bit color formats now use Mesa NIR pack/unpack helpers. Integer,
normalized, float, sRGB, packed RGB10A2/R11G11B10/RGB9E5, BGRA and RG16 formats
pass 240 native-texture comparisons across fetch/nearest-sample, clear and
unformatted storage-write phases on both architectures and private flag modes.
All 84,625,920 comparison flags match. Native sRGB decoding differs slightly
from the mathematical formula; tests compare the same 8-bit re-encoding for
RGB while retaining strict alpha/other-float checks. Initial precision evidence
is saved under `kosmickrisp-sparse-color-srgb-diagnostic`.

The new driver also passes all 236 original image cases, 134,448,808 values and
two default-off rejections, plus Wine direct/ExecuteIndirect and 2,560 ROV values.
`scripts/verify-kosmickrisp-sparse-color.py` audits all 476 native cases against
the signed universal driver and 45 patched source files. The full ordinary
1,286-case rendering suite is accepted against ABI-96; it has not been repeated
against ABI-112 and must not be counted in the ABI-112 aggregate.

Patch SHA256 `af2af0e5b823dde2cc9030eb6d8257a15ac8d8bf7730905ce487befb646be6c1`;
driver SHA256 `534d05c67694ba2671e415f6b5e6b24bd29cca1926bdcdb1c5fba64636416d89`.
Keep public sparse features and queue flags false. Minecraft 12_1 remains
unsupported: tiled resources 0, conservative rasterization 0. Next work: other
texel sizes, compressed formats, filtering/per-tap residency/minLOD/minmax,
other views and attachments, then conservative rasterization tier 1. Nearest
sampling and same-format views are the current contract.

## Preserved KosmicKrisp sparse-image work — 2026-10-08

Continue from `artifacts/graphics-investigation/mesa-kosmickrisp-image-source`
and `kosmickrisp-sparse-image-local`, using the complete 45-file
`patches/kosmickrisp/bedrock-sparse-image.patch`. Cache ABI is 96. Read
[private sparse images](kosmickrisp-sparse-image.md). The ABI-56 and ABI-64
packages below remain preserved. The new flag `bedrock_sparse_image` requires
`bedrock_sparse_buffer`; add DGC/interlock for combined probes. Public sparse
features and sparse queue flags remain false.

R32_UINT 2D/array images now use software 64 KiB tiles and per-layer mip tails,
queued rectangular/opaque page binds, shader residency, physical aliases,
point sampling, storage operations/atomics, copies and clears. Acceptance passes
236 GPU readbacks in 136 groups, two default-off rejections and 134,448,808 values
on both architectures. The final correction pads texture offsets with zero
for the array layer; a subset-view/swizzle/offset case verifies it. The same
driver passes Wine direct/ExecuteIndirect and 2,560 ROV values. The full ordinary
regression passes 1,286 rendering cases plus two shader rejections under
`kosmickrisp-sparse-image-regression-final`. The aggregate auditor
`scripts/verify-kosmickrisp-sparse-image.py` succeeds for all 1,522 native GPU
cases, 45 source files, signatures, test/log hashes and the Wine readbacks.
Its report is `kosmickrisp-sparse-image-integration-verification.json`.

Patch SHA256 `21d00399487f86d4b4515de3be10dbf613eae34798f394e94c2594bda33a5c2c`;
driver SHA256 `6edca8f03406d20c85805baa502ae89a2c7793755bc1f2384e956b4ebcc8e5ed`.
The patch proof cleanly applies all 45 files and byte-matches the build source.
Keep this accepted build/source fixed when extending image support.

Minecraft 12_1 remains unavailable: Wine reports tiled resources 0 and conservative
rasterization 0. Next work is broader sparse formats, filtered sampling/per-tap
residency, minimum-LOD operands, M1 software min/max filtering, other views and
attachment/alias behavior, then conservative rasterization tier 1. Explicit LOD
nearest sampling is tested; implicit derivatives/gradients/bias are not yet
equivalently tested. Do not expose full tier 2 from the R32 subset.

## Preserved KosmicKrisp fetch work — 2026-10-08

Continue from `artifacts/graphics-investigation/mesa-kosmickrisp-fetch-source`
and `kosmickrisp-sparse-fetch-local`, using the complete
`patches/kosmickrisp/bedrock-sparse-fetch.patch`. Cache ABI is 64. The previous
ABI-56 source/driver remains frozen with its accepted audit. The fetch package
has also passed its final aggregate audit. Read
[private native fetching](kosmickrisp-sparse-fetch.md) for commands and limits.
Index, indirect and conditional buffer usage now work through execution-time GPU
gathering. DGC streams/counts, native index promotion, tessellation/geometry
helpers and conditional/count paths are covered by 672 fetch cases. The new
driver also passes all 1,286 ordinary regressions, the binding/transfer/paging
and interlock suites, and Wine direct/ExecuteIndirect/ROV diagnostics. Its
paged-vertex rerun passes 288 cases. `scripts/verify-kosmickrisp-sparse-fetch.py`
audits 2,492 native GPU cases, two shader-rejection checks and 2,560 Wine ROV values
against the same driver and 39 patch files. Keep sparse capabilities false. Minecraft 12_1 remains
blocked by tiled resources tier 2 and conservative rasterization tier 1.


## Preserved ABI-56 baseline — 2026-10-08

User explicitly requested KosmicKrisp only; MetalSharp/BedrockOnLinux are
references. See [KosmicKrisp implementation](kosmickrisp-bedrock-investigation.md).
The saved `patches/kosmickrisp/bedrock-texel-dgc.patch` implements single-texel
buffer alignment and private GPU-preprocessed root-CBV DRAW/DRAW_INDEXED/DISPATCH.
Default build/probe output is `kosmickrisp-texel-local`, compiled with Xcode clang
on ARM64/x64. The builder applies the pinned patch and records its checksum.
All 1,286 final GPU readbacks and two shader-rejection checks pass Metal/Khronos
validation on Apple M1, including
red/green indexed/non-indexed pixel readback and restored blue CBV state.
DGC now also accepts GPU-generated VERTEX_BUFFER tokens (addresses, view sizes,
strides), tested with zero stride and empty views. Sequence-index tokens,
separate compute state snapshots/reset and inherited dispatch-base clearing are
verified. GPU-selected INDEX_BUFFER tokens now work through bounds-checked
vertex shader index fetch and non-indexed Metal indirect draws, with Vulkan
8/16/32-bit and DXGI 16/32-bit encodings. Tests cover signed baseVertex,
firstIndex/baseInstance, empty/truncated views, repeated indices and generated
vertex buffers together. Primitive restart is explicitly rejected for generated
index bindings; only triangle lists have been GPU-verified. Cache UUIDs now
include all three private flags, with default-off exposure and cache isolation tests on both
architectures. Run `scripts/probe-kosmickrisp-texel.py --suite --validate --sparse-addresses` for the full
suite; its verification report includes current driver/test/log hashes.
Pipeline execution sets now support 64 entries, GPU pipeline selection, host
updates and restored compiled shader state. Tests cover changed compute local
sizes, sparse entry population and overlapping draw order. DGC now supports
existing tessellation control/evaluation emulation, with bound indices, generated
vertices and execution sets; both tessellation stages verify the generated CBV.
Generated index-buffer tokens with tessellation or geometry are explicitly
rejected. Execution
still encodes populated candidates per sequence on the CPU; native Metal ICBs and
large-count performance are not implemented or verified.
DGC requires `MESA_KK_EXPERIMENTAL=bedrock_dgc` and remains an incomplete subset.
Geometry now uses shared poly lowering with KosmicKrisp GPU allocation, compute
vertex/geometry scheduling and a raster vertex variant, including tessellation
input, dynamic output counts, empty output, invocations, points/lines and array
layers. Fixed an intermittent emulation buffer overrun: thread-count grids were
being sent to a threadgroup-count dispatch. Emulated vertex/TCS/TES/GS now use
Metal 4 indirect thread dispatch with matching six-word arguments; tessellation
grid allocation/stride and local sizes were corrected. Five targeted repeats
passed 160 extra GPU readbacks. ALL_GRAPHICS layouts now accept narrower actual pipelines, including VF
with generated index bindings. Execution-set token stages match the initial
pipeline independently of the layout mask. Geometry shaders with storage-memory
side effects are explicitly rejected; transform feedback remains unsupported.
Do not enable this private subset for player launches.

The fresh final-driver x64 Wine/vkd3d diagnostic now enables EXT DGC and passes
direct and root-CBV ExecuteIndirect red/green GPU readback at 11_1. Use explicit
`--execute-indirect --indirect-feature-level 11_1` for this diagnostic; Bedrock's
12_1 requirement and vkd3d's reported capabilities remain unchanged. The old
texel-alignment and stage-mask rejections, and unsupported SPIR-V Geometry
warnings, are gone. This still uses the explicit no-transform-feedback vkd3d
experiment and does not establish full 11_1 compliance. Both 12_0/12_1 remain
unavailable. The current-driver capability query reports tiled resources 0,
ROVs 1 with private interlock enabled, conservative rasterization 0, resource binding tier 3 and additional
typed UAV loads supported. Evidence is under
`artifacts/graphics-investigation/kosmickrisp-interlock-dgc-x64-wine-final`.
The full checksum-linked native report is
`artifacts/graphics-investigation/kosmickrisp-dgc-interlock-final-suite/verification.json`
and the root `kosmickrisp-verification.json`. Next requirements: sparse/tiled
resources, conservative rasterization, broader interlock coverage, geometry memory
side effects/transform feedback, remaining DGC actions/shader-object sets,
generated index bindings with emulated vertices and native Metal ICB execution.
BedrockOnLinux's restored NV DGC is a translator patch. Full Minecraft rendering
remains unverified.

The next interlock implementation now has native M1 evidence:
`python3 scripts/probe-metal-interlock.py` passes seven ordered variants on both
architectures with seven failing unordered controls (each variant covers 32,768
memory samples, including multiple draws). Evidence lives under
`artifacts/graphics-investigation/metal-interlock-ordering`. Buffer address
chains order when their root is directly accessed as a `device` resource with
a raster order group; turning the root into an integer before loading loses
ordering. Images require typed nested image descriptors annotated with a
raster order group. Root-only annotations and untyped root casts fail the image
controls. KosmicKrisp now implements typed MSL image descriptor aliases and direct ordered
root-buffer access, selected by `MESA_KK_EXPERIMENTAL=bedrock_interlock`. Use
`bedrock_dgc,bedrock_interlock,bedrock_sparse_buffer` for the current combined probes. Pixel/sample interlock
runs each pass eight scenarios on both architectures, including generated push
indices, execution-set switches, explicit preprocessing and restored ordinary
draws. The tests restore pipelines from serialized cache data and check default,
DGC-only, interlock-only and combined feature exposure/cache isolation. Storage
buffers and unsigned 2D/array images pass 163,840 total memory comparisons.
D3D12 now reports ROVsSupported and passes vkd3d's unchanged ROV DXBC shaders:
512 single-sample plus 2,048 four-sample float values all equal 247. The descriptor
lowering preserves the original resource address for null-image checks, avoiding
the initial zero-output failure. Reports: `kosmickrisp-interlock-pixel-final`,
`kosmickrisp-interlock-sample-final`, and
`kosmickrisp-interlock-integration-verification.json`. The reproducible patch has
39 files. Interlock remains default-off, M1-tested, non-conformant and limited to
64 surviving typed image aliases per shader. Atomics, more image formats/dimensions
and independently supplied physical-storage-buffer addresses need more tests.
Tiled tier 2 and conservative rasterization tier 1 remain the feature-level gates;
Minecraft still cannot create its required 12_1 device.


## Paged-buffer foundation — 2026-10-08

Implemented `kk_nir_lower_sparse_buffer.c` plus private tagged-address ABI in
`kk_sparse.h`, behind `MESA_KK_EXPERIMENTAL=bedrock_sparse_buffer`. Read
[kosmickrisp-sparse-buffer.md](kosmickrisp-sparse-buffer.md) for reproduction and
limits. Twelve paged GPU scenarios pass with the flag alone and all three private
flags on both architectures, plus dense controls: 50 cases, 7,307,312 memory
comparisons. This verifies aliases, rebinding, unmapped zero/discard/atomic
behavior, cross-page vectors, nested pointers and bounds. Eight cache modes per
architecture remain distinct, with all Vulkan sparse features still false.
Private buffer creation and QueueBindSparse now use the tagged address ABI.
Page tables are owned by buffers; immutable uploads update only bound entries
on the GPU after semaphore waits. Paging mode creates two ordinary queues.
Cross-queue delayed remaps, mapping/compute fences, timeline-to-binary chains,
contiguous/partial binds, SSBO/UBO descriptors and robust/non-robust accesses pass
92 GPU cases and 11,862,544 comparisons, plus ten rejection groups. The private
API test disables Khronos validation because sparse capabilities stay false;
Metal validation remains enabled. Transfer and vertex usage are now accepted;
index/indirect/texel usage and image binds remain rejected. Cache ABI is now 56. See
[binding integration](kosmickrisp-sparse-binding.md) and the
`kosmickrisp-sparse-binding-final` report. Next implement
native index/indirect/texel fetch, precompiled helpers and sparse images. Tagged
vertex attributes through native, tessellation and geometry rendering now pass;
tagged storage reads also pass in all five graphics stages. Graphics-stage
storage writes and ordered sparse-buffer access still need tests. Ordinary interlock/DGC tests run with lowering on.
The pinned patch has 39 files. Full Minecraft/12_1 remains blocked by tiled
resources and conservative rasterization; no feature-level override was added.

Transfer integration now routes sparse copies through Mesa's address-based meta
kernels with saved/restored compute state. Dense-image staging gathers/scatters
active rows and preserves padding, with explicit Metal compute/blit barriers.
All 72 transfer cases and 56,641,536 comparisons pass. The image cases cover
arrays, 3D, mips, BC1, depth and stencil; sparse image residency is still absent.
Typed vertex loads now become checked global loads, and paging translation runs
after VBO/poly lowering. Native, tessellated and geometry draws pass 288 cases
across float32/half/snorm16/snorm8, including remapping after recording,
GPU-written attributes, a missing page and restored ordinary draws. Paged CBV
data spans two physical pages and verifies storage reads through VS/FS/TCS/TES/GS. These raw
API tests deliberately disable Khronos sparse validation and retain Metal
validation. Run `scripts/probe-kosmickrisp-sparse-transfer.py` and
`scripts/probe-kosmickrisp-sparse-vertex.py`; see
[kosmickrisp-sparse-transfer.md](kosmickrisp-sparse-transfer.md).
The 39-file patch cleanly applies and byte-matches the pinned checkout. Driver
cache ABI is 56. The integration auditor links these reports to the accepted
universal driver plus the full ordinary Vulkan and Wine regressions.

The fetch phase above now gathers `kk_draw_command.index_buffer`,
`indirect_command`, and predicate addresses into resident command-pool scratch.
This supersedes the earlier design candidate. It runs after prior GPU writes,
preserves state, and covers direct/indirect, DGC, tessellation, geometry and
count/predicate paths. Whole-view index gathering still needs performance work.
Sparse images must also implement
sampling/residency/minimum LOD/min-max filtering/aliasing and standard tile/mip-tail layout before
vkd3d can report tier 2. M1 already exposes shader minimum LOD, but residency feedback and min/max
filtering remain false in every private mode. Conservative rasterization remains
separate.

## Vulkan-to-Metal follow-up — 2026-10-07

See [MetalSharp investigation](metalsharp-bedrock-investigation.md). Tested the
checksum-verified public MetalSharp v1.0 bundle. It creates D3D12 12_1 and accepts
root-CBV + DRAW signatures, but that signature result is a false positive for
execution. Found and experimentally corrected a real legacy graphics PSO ABI
defect: the runtime inserts MS/AS shader fields into the standard descriptor,
shifting StreamOutput and later fields by 32 bytes. The new version-pinned
repair script writes only a derived diagnostic bundle and records its edits.

The new --execute-indirect GPU readback probe passes direct and indirect drawing
on D3DMetal. Corrected MetalSharp passes direct red/green drawing but produces
black for indirect. Original Minecraft faults in pipeline-state hashing;
corrected Minecraft creates graphics pipelines, then loses the Metal device
with InvalidResource error 9. No menu/world rendering was verified. Both game
attempts used a separate prefix and the verified RAM-disk launcher. Player
graphics stay on D3DMetal; no capability flags were spoofed by our repair.

Diagnostics support --dxgi-dll, --vkd3d-debug and --execute-indirect in
probe-graphics.py, plus --experimental-vkd3d-runtime in launch-experiment.py.
Next: restore the legacy descriptor ABI in the runtime source, implement actual
state-changing ExecuteIndirect, and independently diagnose the invalid Metal
resource. Do not treat device/signature creation as renderer acceptance.

Further welcome-screen diagnosis: the user confirms everything stops updating.
Metal validation found mismatched unused depth/stencil pipeline attachments.
The explicit native Metal compatibility dylib fixes that mismatch; all four GPU
readback paths pass on ARM64 and Rosetta. Minecraft displays at least 60 frames
before the separate Invalid Resource/device-loss fault. Neither MoltenVK live
resource checks nor disabling Metal heaps prevents it. API validation additionally
logs oversized argument-buffer reflection lengths; causality remains unproven.
The diagnostic library is enabled only with --metal-compatibility-library and an
explicit experimental runtime. BOM_METAL_TRACE_FRAMES=1 logs presentation.

[Initial KosmicKrisp baseline, superseded by the current focus above](kosmickrisp-bedrock-investigation.md): official Mesa
0b2fa0445c now builds for ARM64 and x64/Rosetta, with a universal signed driver
and relative ICD manifest under artifacts/graphics-investigation/kosmickrisp-local.
Reproduce with scripts/build-kosmickrisp.py; the source checkout is pristine.
Both architectures enumerate M1. x64 Wine can load it, resolving the old SDK
architecture barrier. Earlier patched vkd3d refuses single-texel alignment;
MetalSharp's relaxed runtime creates 11_1 devices but cannot create 12_1.
EXT DGC is still absent. The earlier conversation proposed a root-CBV/Metal ICB
implementation; it did not supply an implemented patch. Real buffer-view
alignment, state-changing indirect execution and feature coverage remain work.

## Native window and game status — 2026-10-06

Removed the root 22-point mask and decorative border from LauncherView. Window
corners now belong to macOS; inner card radii are unchanged. Home's top-right
status is simply Minecraft while idle/in menus, with no duplicated launcher
operation status. Confirmed play shows a session label plus IN-GAME and elapsed
time, updated by TimelineView. The game status keeps its artwork during launch
operations and uses the active local world's icon when available.

launcher_game_session.py reads open db/LOCK files from the actual Minecraft
process (pgrep/lsof), scoped to discovered saves, to establish local play. A
bounded little-endian NBT reader checks MultiplayerGame/LANBroadcast. Offline
worlds show Singleplayer; LAN hosting also requires an open LAN UDP port.
Multiplayer-enabled worlds otherwise show Local world with Multiplayer enabled,
because no reliable live player count is available. Split-screen appearance and
recently-played files are historical caches and are deliberately not live proof.
Local observed start times persist in DATA/game-sessions, scoped by prefix/PID/
world, and clear on world exit. Read timeouts retain the native last snapshot.

The existing owner-presence request now reads level=all independently of friends
privacy, parsing only active Windows Release/Preview title activity. Server/
Realm names and friend, split-screen or LAN mode labels appear when advertised.
Remote activity is account/title scoped, expires after 45 seconds and clears on
exit/account changes. Generic Minecraft/menu presence never means IN-GAME.
Remote duration starts when first observed; full historical playtime cannot be
reconstructed. The Wine heartbeat itself only announces Minecraft, so detailed
remote modes can remain unavailable. No tests or live game validation were run;
native/Python recompilation only, per the user's standing preference.

## Add-ons and save discovery — 2026-10-06

Home's first library card is now Add-ons. Both cards have matching compact footers
with counts above the buttons, fixed 15-point padding and 12-point spacing.
ModsPage uses Prism's existing CurseForge proxy for
debounced searches, content/sort filters, paginated file selection and imports.
Author-disabled distribution opens the canonical CurseForge file page; allowed
downloads use the API URL, bounded HTTPS CDN streaming and supplied size/hash
verification. Local .zip/.mcaddon/.mcpack/.mcworld files are inspected for actual
Bedrock world data and manifest module types, including nested archives, rather
than guessing BP/RP from filenames. Duplicate installed pack UUIDs are rejected
without changing existing packs. Imports target the selected build edition.
Installed packs are scanned from manifests within the selected Wine profile.

World discovery previously picked one folder using the latest options.txt. It
now scans GDK Release/Preview account and Shared folders plus legacy UWP saves
within the selected prefix. IDs include relative locations, so identical folder
names in different accounts/editions cannot collide. Save timestamps consider
LevelDB data/log files as well as level.dat. Content polling continues every five
seconds while Minecraft/another operation is active. A profile-scoped seven-day
journal preserves observed save days, so a later save does not erase older chart
bars; unseen historical sessions cannot be reconstructed. Journal files live in
DATA/world-activity and never modify game saves. Only recompilation was requested;
no automated tests or end-to-end Minecraft/pack import validation were run.

## Current graphics and friends policy — 2026-10-06

DXMT has been removed from selection, runtime planning and diagnostic options.
Saved DXMT profile preferences and archived profiles use D3DMetal as the baseline.
DXVK remains visible but disabled. This supersedes the earlier DXMT-enabled notes.
The home card now contains all Xbox friends, including offline friends, sorted
with active Bedrock players first, then other online friends, then offline friends.
The known Windows/Preview, Xbox, Android, iOS, Switch and PlayStation title IDs
are recognized in both PeopleHub field casings. Automatic refresh runs every
30 seconds while Home is active and on app activation; tabs and manual refresh
were removed. Only recompilation was requested for these changes; no tests or
live Xbox/game validation were run.

## Friends, presence, Preview and launch follow-up — 2026-10-06

This section supersedes the older disabled-graphics and untested-Friends notes.

- D3DMetal remains the baseline. DXVK is disabled in selection, launches and
  shortcuts pending DX12 support. DXMT stays enabled for D3D11 testing and
  disables the optional AMD AGS helper that crashed before Bedrock's fallback.
  Release reached DXMT device creation and frame submission; gameplay/FPS
  remain unverified. Selection survives shortcuts and archives, including
  preserving an older disabled choice without launching it. Attempts to combine
  DXMT DXGI with D3DMetal D3D12 or native VKD3D did not create a DX12 device.
  See [graphics startup investigation](graphics-startup-investigation.md).
- Play now checks the current account's Microsoft Store scope before preparing
  Wine/Xbox. A native popup explains that Store sign-in is still required and
  offers Sign in or Cancel. The service repeats the check under its operation
  lock. The production popup and cancellation were verified with an isolated
  native fixture; both real saved accounts currently have Store credentials.
  Credential presence does not prove Store/Xbox identity equivalence.
- Preview 1.26.6030.0 requested GDK interface 10002 / Gaming Services 7849;
  the previous WineGDK limit was 6247. A checksum-pinned runtime patch raises
  that limit, fixes the registry query, and independently rejects newer GDK
  interfaces. The owner confirms Preview gets in-game, loads friends and can
  play/join, as does Release 1.26.5203.0.
- Settings has an opt-in Preview compatibility retry. Safe runtime markers
  identify an initialization mismatch; the launcher retries one exact newer
  services revision only after the first attempt exits and RAM cleanup ends.
  It never patches the licensed executable, accepts newer GDK interfaces, or
  restarts a completed session because of a later optional-component warning.
  Do not treat NtQueryWnfStateData or /etc/machine-id warnings alone as proof
  of a fatal exit: they occur in owner-confirmed successful sessions.
- The dashboard has Minecraft/Online friends tabs and a compact profile picker.
  PeopleHub's measured contract-5 social/decoration request succeeds with the
  selected account: seven friends were read. Offline friends are excluded;
  known Windows Release/Preview and owner-verified iOS title IDs sort first.
  Other console/mobile title IDs still need verification. No launcher Join action is
  advertised: presence does not establish session access or a Wine join bridge.
  The in-game Friends tab remains the validated way to join.
- The owner reported their own account Offline in both editions. The pinned
  Linux presence heartbeat is now ported: selected-account POST active after
  licensed staging, every 240 seconds; POST inactive during teardown; bounded
  backoff and failures that do not block gameplay. Accounts has a per-profile
  “Show me online while playing” preference. Offline selection publishes nothing.
  During a real Preview launch Xbox accepted the heartbeat and a read-only
  GET returned Online; the native dashboard also displayed Online. The owner
  confirmed Online in Minecraft and from another device. Normal exit returned
  zero, detached the RAM disk, cleared Xbox presence successfully, and removed
  the Wine registry refresh token. Xbox then reported Away, its transitional
  service state, rather than an active playing session.
- Validation: 113 Python tests pass, including account boundaries, credential
  redaction, graphics-stack isolation, Store gating, bounded compatibility
  retries and presence cleanup during an in-flight first heartbeat. Native
  release build and strict ad-hoc signature verification pass. The final isolated
  GDK version-range probe passes, including rejection of newer interfaces with
  a legacy registry bypass. The real iOS Minecraft friend row and both tabs
  were inspected in the native dashboard; presence preference off/on saved
  successfully and was restored enabled.

Still open: sustained backend comparisons, Realms/invites/Marketplace coverage,
new-profile and crash-recovery play checks, reversible storage relocation/full
prefix rebuild, runtime acquisition/update, controller/accessibility completion,
and standalone signed/notarized packaging with redistribution review. Do not
mark the whole roadmap complete based on friends/presence work.

## Latest implementation pass — 2026-10-06

- Settings now offers only GameHub x64 / Wine 11 / Rosetta, followed by a
  divider and separate D3DMetal, DXVK and DXMT graphics cards. D3DMetal is the
  supported baseline; the follow-up above enables installed DXVK/VKD3D and
  DXMT as experiments. No sustained graphics comparison has been run.
- Graphics selection lives in per-profile `launch-settings.json`, travels
  through launch arguments and direct-shortcut configuration, and survives
  profile archive/restore. Older archives default to D3DMetal.
- The launcher service rejects FEX/Wine 10 selection. Legacy prefix IDs remain
  in storage/archive/recovery and Xbox cleanup so existing saves and files are
  retained. A previously saved obsolete runtime requires explicit selection
  of GameHub x64 in Settings; no automatic prefix migration occurs.
- `LauncherMenu` now uses its visible label as the native menu control instead
  of a blank overlay. Profile, account, version and FPS choices mark their
  current selection; the dashboard profile selector is more compact.
- Recent Activity has the adventure empty state and a Play/View Builds action.
  Existing saved-world activity is preserved.
- `LauncherPanorama.swift` locates six faces in the selected build's vanilla
  resource pack, decodes PNG/Radiance HDR with ImageIO, tone-maps HDR, projects a
  1280×720 scene, and caches by build path/source size/modification time. It runs
  off the main thread, retries for newly available assets, crossfades scene
  changes, and honors Reduce Motion. Unsupported/missing assets use the supplied
  default. Arbitrary prefix resource-pack caches are deliberately excluded
  because their build provenance is unknown. Library key art is unchanged.
- Validation: 87 Python tests pass; native panorama fixture checks pass for
  PNG/HDR, missing/malformed/mismatched faces, cache reuse/invalidation/repair,
  plus the installed 1.26.5203.0 build. The generated panorama was inspected for
  tone mapping and face continuity. Native release build and strict ad-hoc
  signature verification pass.
- Live app checks: profile dropdown selection switched to the existing empty
  profile and back, verifying empty/populated activity; FPS selection updated
  its draft; the real Release catalogue populated and keyboard selection
  updated its version; Escape dismissed menus. Profile-account choices and
  Accounts/Worlds action menus opened with expected items. Original profile,
  download choice and saved frame pacing were retained. No new game launch,
  account-binding mutation, or world mutation was performed.

## Branding and continuous panorama follow-up — 2026-10-06

Comparison with commit `a33533a` found two missing requirements: the supplied
image replacements had not been packaged/wired in, and the panorama was a
single fixed camera view rather than Minecraft's continually rotating scene.
Both are now addressed in the working tree:

- All five supplied assets are stored in the app's source Resources folder and
  copied into the app bundle. `mcbemacos.png` supplies the rail mark and actual
  Finder/Dock icon. The original Minecraft SVG and Preview WebP are centered
  on Builds library cards and installed-build tiles, chosen by build edition.
- The supplied grass-block icon replaces the generic cube beside Minecraft,
  build status/metrics and empty-build states; the blue/green world block is
  used beside Worlds and in world fallback/empty states. Saved world thumbnails
  and library background artwork still come from real local data.
- The panorama cache now retains the full 2048×1024 spherical environment.
  A GPU-rendered skybox camera continually makes a slow 360° turn, while scene
  changes retain the existing crossfade. Rendering is capped at 30 FPS and
  pauses when the app is inactive, its window is hidden/minimized, or Reduce
  Motion is enabled. The supplied static background remains the fallback.
- Swift source/caching checks cover all six sphere directions and the wrap
  seam, along with the existing source and cache cases. Rendered-frame checks
  verify continued movement, a seamless full turn, and Reduce Motion stopping
  and re-enabling movement. The installed build's rendered views were reviewed.

The friends/session panel is now implemented as described above. Graphics game
comparisons and the remaining play/release validation below are still open.
The earlier instructions below are design context; the runtime/menu/activity/
panorama implementation items above are now implemented.

## Goal

Continue the launcher redesign across the whole app, using the Sense Client Figma canvas and its motion-design video as visual references. Keep the product Bedrock on macOS: retain real launcher data and actions, and do not copy Sense Client branding or sample social content. The current redesign has been applied across all seven native pages and their shared components; future work should preserve that cohesive visual language as functionality is added.

The Figma canvas and video were supplied in the prior chat. The user explicitly asked not to navigate away from the prepared Figma scene. The attached runtime screenshot is the visual reference for the next Settings change; it shows one selected runtime and two alternatives in stacked, rounded dark cards.

## Runtime and graphics direction from the user

- Remove **GameHub FEX** (Wine 11 ARM64EC/FEX) and **GameHub Wine 10** from the launcher’s selectable runtime choices. Keep **GameHub x64 — Wine 11 / Rosetta** as the runtime.
- In Settings, keep the GameHub x64 runtime card, then add a clear divider and a separate graphics-backend selector for **D3DMetal**, **DXVK**, and **DXMT**. Match the reference’s nested dark cards, mint selected state, clear labels, and concise status text.
- Test the graphics backends before deciding which choices are supported in the official build. D3DMetal is the current winner and the proven baseline; do not present DXVK or DXMT as validated until tested. Reflect the evidence in availability/status labels and choose the official default/support set from results.
- Keep runtime selection and graphics-backend selection as distinct concepts in the model and UI. The current `engine` setting drives runtime, prefix, and launch configuration; graphics currently covers VSync/FPS only. Carry the backend choice through launch configuration and profile persistence without silently changing a user’s runtime data.
- Remove obsolete FEX/Wine 10 selectable IDs from the launcher’s supported UI/service paths where appropriate. Do not remove user data or installed runtime files as a side effect; any prefix migration or cleanup needs its own explicit, recoverable behavior.

Relevant code: `native/BedrockOnMacOS/Sources/BedrockOnMacOS/LauncherPages.swift` (Settings runtime rows), `LauncherModel.swift` (engine persistence and launch args), `BedrockDashboard.swift` (runtime label), `scripts/launcher_profiles.py` (per-runtime prefix map), `scripts/launcher_xbox.py` (runtime IDs), and `scripts/launcher_service.py` (runtime dispatch and graphics settings). Experimental engine paths also exist in `scripts/launch-experiment.py` and diagnostic scripts; distinguish supported launcher behavior from retained research tooling.

## Window background and build panoramas

- The user supplied `https://i.redd.it/yryvxu5jjy9d1.png` as the default image under the app-wide blur. It has been downloaded to `native/BedrockOnMacOS/Sources/BedrockOnMacOS/Resources/launcher-default-background.png`, packaged by `scripts/build-native-app.py`, and wired as the current full-window default. The blur was eased slightly. Keep this image as the fallback when a build panorama cannot be extracted.
- Implemented: extract/remake the in-game panorama for the selected installed Minecraft build and use it as a continuously rotating app background instead of reusing the build’s hashed key art. Current key art lookup in `LauncherImages.gameArtworkPath` remains useful for the library cards.
- Implemented: crossfade between scenes when the selected build changes or a newly installed build’s panorama becomes available; the panorama also moves continuously while the build stays selected. Respect Reduce Motion and assemble assets off the UI thread.
- Installed data has six-face `textures/ui/panorama_0.png` … `panorama_5.png` assets in some resource-pack caches, and current build data also has `panoramahdr_*.hdr` assets. Investigate which source is stable and how to reconstruct/compose it into a suitable app image, and cache the result per build. Fall back to the downloaded default on missing or unsupported panorama data.

## Current state and preservation

- The native UI redesign spans Play, Builds, Worlds, Profiles, Accounts, Settings, and Activity, with shared styles, staged page entrance, artwork, and real local launcher data.
- Xbox gamerpic resolution replaced generated fake skin faces. A readable selected classic skin is used when available; otherwise the real Xbox gamerpic is the fallback. The current selected Marketplace skin texture was not readable locally.
- The 0.5.0 profile lifecycle includes archive/restore, recoverable profile removal, and backed-up in-place runtime repair. Xbox sign-in, server join, and in-game friends/joining in Release and Preview were confirmed; GameHub x64/Wine 11 with D3DMetal reached a singleplayer world with working input and Vibrant Visuals.
- Prior branding validation: 88 Python tests passed, including shortcut resource/icon preservation. The current follow-up suite passes 113 tests. Native Release build and strict ad-hoc signature verification pass. Full-sphere/cache and rendered-motion Swift checks pass. Isolated Release/Preview Builds, dashboard and Worlds layouts were reviewed; all five packaged assets render natively. No new gameplay or online-service claim comes from this pass.
- A local development preview is at `artifacts/BedrockOnMacOS.app`. It still depends on the checkout, prepared Python/backend modules, and installed GameHub Wine/GPTK runtime; it is not a standalone official release.
- Inspect the actual HEAD rather than relying on historical commit numbers. The graphics, Store launch gate, Preview compatibility, friends/presence and current documentation follow-up are uncommitted in this pass. Start the next chat by inspecting `git status`; preserve these changes and do not reset or overwrite them.

## Remaining work from the project roadmap

### Make custom dropdowns work throughout the app

- The custom-styled dropdowns are used across the launcher but currently do not open/select reliably. Audit every use of `LauncherMenu` and any other custom menu/dropdown controls across Builds, Worlds, Profiles, Accounts, Settings, and the dashboard.
- Fix the shared control and verify every menu opens, shows the correct current value and available choices, updates the intended model state, closes cleanly, and remains keyboard/accessibility usable. Check clipping and hit-testing inside the launcher’s nested cards and scroll views. Prefer one solid shared fix over page-specific workarounds.
- Manually exercise the visible dropdowns in the built app, including build/version, profile, account, frame limit, and any workspace/content choices that use the custom control. Confirm changes trigger the expected real action or state refresh.

### Improve the Recent Activity empty state

- When there are no recent activity events, replace the current generic/placeholder entries with a purposeful empty state based on the attached reference: a clear headline and a short explanation that activity will appear after the player launches or plays Minecraft.
- Suggested copy: **“Your next adventure starts here”** with supporting text **“Launch Minecraft to see your recent activity.”** Include a direct action to the Play page (or launch when a build is already selected) so this state has a useful next step. Keep it concise and consistent with the dark-card/mint visual language.
- Preserve genuine activity when present; do not manufacture sample events. Verify both empty and populated states. Current UI lives in `BedrockDashboard.swift` → `recentActivity`.

### Rework the dashboard Current Session panel

- Replace the current profile/account summary rows with a two-tab friends view and a compact profile dropdown anchored at the bottom. Tighten the dropdown’s height/padding so it does not dominate the panel; preserve the screenshot’s rounded dark-card treatment and mint active state.
- The main table/list is for the player’s **online Xbox friends**, prioritized by whether they are actively playing Minecraft Bedrock Edition. Put Bedrock players first, especially friends the signed-in account can join. Make joinability obvious and expose a join action only when the Xbox/game state confirms it is available.
- Fill remaining space with online friends who are not currently in Bedrock. Keep them lower priority so Bedrock sessions are always surfaced first. Define useful empty, loading, offline, and unavailable states instead of showing fabricated/sample sessions.
- Implement the two tabs and friend data using the existing Xbox/account boundary. Verify what the current authenticated Xbox APIs can reliably provide for presence, Bedrock title detection, and joinability; document unsupported cases rather than implying they work. Respect account selection and avoid exposing tokens to Swift/UI.

The attached `CURRENT SESSION` reference supplied the panel proportions. `BedrockDashboard.swift` → `session` now implements the two tabs, real online friends, own presence and compact profile selector; launcher session joining remains unsupported.

### Validate accounts, profiles, and online play

- Exercise a second Microsoft account, global selection, profile-pinned selection, and Offline selection across restart and in-game identity. Verify Store and Xbox identity alignment, and ensure account changes do not leak prior credentials into a session.
- Validate normal play on a newly created managed profile, reauthentication/cancellation/expired credentials, account removal, and Offline fallback while preserving worlds and retained Store credentials.
- Validate Friends, Realms, invites, Marketplace, more public/private servers, reconnects, and account switching between sessions. One server join is proven; the other services are not. Record unsupported WineGDK/Gaming Services limits clearly.
- Repeat normal shutdown and forced-quit/crash recovery. Verify Wine exits, temporary RAM disks detach, and stale registry refresh tokens are removed.

### Measure graphics and finish user-flow validation

- Build a controlled D3DMetal/DXVK/DXMT comparison on supported hardware and the same game build/world/settings. Record successful launch, feature coverage, visual correctness, stability, frame pacing/FPS, memory, and power. Keep D3DMetal as the baseline/current winner until evidence supports a change. DXMT’s documented D3D10/11 target does not by itself establish compatibility with Minecraft’s D3D12 path; verify actual game requirements before treating it as viable.
- Record sustained performance across frame limits and VSync on/off; an earlier snapshot reached 124.62 FPS with VSync off, but sustained frame pacing and lower limits remain unmeasured.
- Test Preview and historical licensed downloads in addition to the verified Release catalogue path.
- Interactively verify archive/restore/removal/recovery/repair, content import/export, Finder Open With, backup/restore of a real world, and actual direct-launch/Steam shortcuts. The shortcut app was generated and signature-checked; actual shortcut launch remains unverified.

### Complete product and release work

- Implement reversible storage relocation and full corrupted-prefix rebuild/recovery; current repair handles selected components in place.
- Add runtime discovery/acquisition/update management for the supported Wine/GPTK runtime, while honoring the user’s decision to keep only GameHub x64/Wine 11/Rosetta in the launcher.
- Finish controller navigation and accessibility polish; assess release notes, self-update, and macOS rich-presence support.
- Make the app/backend self-contained; settle Wine/GPTK, Xodus, and WineGDK packaging, redistribution terms, source/license notices, signing and notarization. Test clean-Mac install, update, rollback, and removal without a development checkout.
- Review which BedrockOnLinux features have useful macOS equivalents; Linux-only Wayland/X11, UMU, ntsync, OptiScaler, and driver controls are not macOS requirements.

## Roadmap sources

Use `README.md` → “Remaining port work”, `docs/ui-overhaul-readiness.md` → “Remaining work”, `docs/native-launcher-port.md`, `docs/runtime-candidates.md`, `docs/runtime-investigation.md`, and `docs/validation.json`. Some status notes predate the completed UI redesign and may be stale; verify against current code and the latest user-confirmed results before treating a checkbox as open or complete.

## Logo and icon assets supplied by the user

The user supplied additional art for a future launcher pass. Treat the annotated screenshots as placement references only; do not copy them as product assets. The files to use are in `/Users/multision/Downloads/`:

- `mcbemacos.png`: new app icon (the second image in the first group). Use it for the launcher/app identity in place of the current cube-like mark where appropriate. The first image in that group is only a placement reference.
- `Minecraft_logo_2.svg`: supplied Minecraft wordmark/logo artwork. Preserve it as vector artwork and use only where the design calls for the full logo.
- `Minecraft_Preview.webp`: Minecraft Preview build logo. Use it for Preview builds.
- `minecrafticon.png`: Minecraft grass-block icon. Replace the small generic block symbol beside “Minecraft” labels, build/status metrics and empty-build states.
- `minecraft-story-mode-block-in-agar-io-worldcraft-3d-build-craft-minecraft-f34363fafcc7f91119395782d845e350 (1).png`: supplied blue/green Worlds block icon. Use beside Worlds and for world fallback/empty states.
- Builds library cards and installed-build tiles use the matching centered wordmark: `Minecraft_logo_2.svg` for Release and `Minecraft_Preview.webp` for Preview. The Builds page removes the old separate cube + Minecraft text treatment; the dashboard's Minecraft/Worlds navigation cards retain their text with the supplied block icons, as shown in reference image 6.

The screenshots numbered 3, 4, and 6 are layout references; do not add those screenshots to the app. Source art has now been copied from Downloads into the project Resources folder with transparent edges and SVG vectors preserved. The app builder packages every resource and generates a real `.icns` from the supplied app logo.
