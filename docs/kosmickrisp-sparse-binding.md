# KosmicKrisp private sparse-buffer binding — 2026-10-08

The private M1 backend now connects sparse `VkBuffer` creation and
`vkQueueBindSparse` to the tested GPU page-table layer. Enable
`MESA_KK_EXPERIMENTAL=bedrock_sparse_buffer`. This is a restricted implementation
for development: sparse Vulkan features and the sparse queue capability remain
unadvertised. Minecraft's tiled-resource tier and 12_1 availability do not change.

Sparse buffer creation allocates a zeroed, resident page table, preserves the
logical buffer size, returns a stable tagged device address, and reports 64 KiB
alignment and aligned memory requirements. The buffer owns its page-table
allocation and destroys it with the buffer. Storage-buffer, uniform-buffer, device-address, transfer and vertex-buffer usage
are accepted. Index, indirect and texel usage, external-memory creation and
unsupported creation flags are rejected.
Ordinary dense buffer creation remains supported.

Mesa's common sparse queue entry point supplies buffer binding submissions to
the driver's existing submit path. The driver validates resource/memory ranges,
encodes immutable physical page-address uploads, and copies them to page tables
on the GPU after queue semaphore waits. Null memory binds write zero entries.
Only specified entries change; a contiguous bind can replace several pages.
No host page-table mutation or queue-idle wait applies a binding change.
Queue signals and mapping fences follow the upload. Upload buffers and Metal
command allocators stay alive until completion callbacks, including during queue
teardown. Sparse image and opaque-image bindings remain rejected.

The private paging mode now exposes two ordinary queues and creates both queue
objects. This allows the synchronization test to keep reading an old mapping
while a binding submission waits on a different queue. Presentation continues to
use the first queue. With paging disabled, the original single queue remains.

Compiler address translation now also handles offset and bounded global constant
loads, plus bounded global loads. This fixes paged uniform-buffer descriptors;
bounded accesses preserve per-component zero results. Cache ABI 56 separates
the changed lowering from older compiled pipelines; all eight private flag
combinations have distinct cache identities.

## Verification

```sh
python3 scripts/build-kosmickrisp.py
python3 scripts/probe-kosmickrisp-sparse-binding.py
python3 scripts/probe-kosmickrisp-sparse-buffer.py
python3 scripts/probe-kosmickrisp-texel.py --suite --validate --sparse-addresses \
  --output artifacts/graphics-investigation/kosmickrisp-dgc-interlock-final-suite
python3 scripts/verify-kosmickrisp-integration.py
```

The binding test covers eleven mapping/data scenarios with robust buffer access
both enabled and disabled, with the paging flag alone and all three flags,
on ARM64 and x64/Rosetta. That is 92 GPU scenarios and 11,862,544 memory-value
comparisons, plus ten rejection groups. The four additional robust-mode cases use descriptor
base offset 64 and dynamic uniform array offsets near 4 GiB. The descriptor
bounds check now selects address zero before decoding a tagged address, avoiding
carry into the encoded table pointer. All four vector components read zero. The scenarios include unmapped pages,
rebinds, aliases, atomic add/compare-exchange, cross-page vectors, a partial last
page, nested device addresses, SSBO descriptor reads and uniform descriptor reads.
Memory requirements and tagged device addresses are checked as well.

Every scenario delays its mapping submission behind an unsignaled host timeline
semaphore. Before signaling, a second queue reads and verifies the old mapping;
the mapping fence must still be unsignaled. A subsequent partial bind waits on
the mapping timeline and signals a binary semaphore. The compute queue waits
on that binary semaphore, verifies data after remapping, and signals another
timeline value. Both mapping and compute fences are checked. These observations
catch premature CPU updates and broken ordering across the two queues.

Metal API validation is enabled. Khronos Vulkan validation is disabled **for this
private API test** because it intentionally calls sparse entry points while the
required sparse features/queue capability remain unadvertised. These results are
not Vulkan conformance evidence. The ordinary resource regression, interlock and
manual-address paging probes retain their Khronos validation checks. Reports are
checksum-linked under `artifacts/graphics-investigation/kosmickrisp-sparse-binding-final`.

## Remaining work

The [transfer and vertex integration](kosmickrisp-sparse-transfer.md) now implements
copy/fill/update, transfers through dense images and paged vertex attributes.
Sparse buffers still need native index/indirect fetch, texel-buffer views and
precompiled helper access paths. Tagged storage reads pass through all five graphics stages; graphics storage
writes and ordered sparse-buffer access still need verification. Sparse images still need tile layouts, filtered
sampling, residency queries, mip tails, minimum LOD and aliasing. Conservative
rasterization remains a separate Bedrock requirement. Keep public sparse feature
bits disabled until those paths have been implemented and tested.

Binding order follows the
[Khronos sparse resource rules](https://docs.vulkan.org/spec/latest/chapters/sparsemem.html):
applications must order mapping changes and resource access explicitly with
synchronization primitives, including when using the same queue.
