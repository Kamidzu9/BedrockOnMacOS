# VKD3D world-loading freeze — November 4, 2026

The user reports working menus but a complete freeze when entering a world,
including with RTX, DLSS and spatial MetalFX disabled. The owner subsequently confirmed RTX as the trigger and requested that RTX
and DLSS be forcibly disabled on VKD3D for release. See
[the final policy](vkd3d-raytracing.md). The earlier all-features-off report
and collected evidence below are retained as investigation history; they do
not prove the compilation modes caused the Minecraft freeze.

## Local evidence

The launch at 19:57 UTC on November 4 used the bundled VKD3D RTX test app and
the pinned MetalSharp 5.0 / blockintosh9 runtime. Its child-graphics event
confirms:

- `GRAPHICS_BACKEND=vkd3d`, with both Vulkan loader variables pointing to the
  bundled MoltenVK manifest.
- RTX and DLSS off, `MVK_CONFIG_ENABLE_EXPERIMENTAL_RAY_TRACING=0`, spatial
  scale off and `VKD3D_METALFX_SPATIAL=0`.
- Metal Shader Converter active for graphics and compute pipelines, independently
  of the three feature toggles.

The log reached its 16 MiB limit. It contains 72,589 resource-table and 36,295
sampler-table warnings from `d3d12_command_list_update_descriptor_table_offsets`.
Those warnings also occurred in earlier menu-only comparisons; they do not
prove the cause of this freeze. Truncation prevents conclusions about the
game's final state. No frozen Minecraft process remained available for a stack
capture when investigated.

## Candidate change

Upstream commit
[`4cd6e0c7`](https://github.com/metalsharp/VKD3D-Proton-MacOS/commit/4cd6e0c7f7407561817d845dc8fda10927a3a47f)
changes MoltenVK's deferred-pipeline and parallel-stage compilation defaults
from on to off. It documents GCD worker starvation: compilation workers wait
for Metal completion handlers, but simultaneous pipeline compilation can occupy
all workers and prevent those handlers from running. Upstream observed this
with God of War Ragnarok; it has not been proven for Minecraft here.

Our pinned release predates that commit and contains both environment controls.
The VKD3D launch now explicitly sets:

```text
MVK_CONFIG_DEFERRED_PIPELINES=0
MVK_CONFIG_PARALLEL_STAGE_COMPILE=0
```

These apply even with all optional graphics features disabled. The game can
still compile pipelines from its own threads. The launcher clears inherited
values before selecting a renderer, and diagnostics now record both controls
and `METALSHARP_MSC`. No renderer binaries, shader caches, worlds or saved
profile feature preferences are changed.

Tests and gameplay validation are skipped at the user's request. The new
candidate needs a fresh game launch and a world-load check with optional
features off first. This is an upstream-supported workaround candidate, not a
verified Minecraft fix. If it still freezes, capture Advanced Freeze Diagnostics
while the game is frozen before choosing another renderer or compiler change.
