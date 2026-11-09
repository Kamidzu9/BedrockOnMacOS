# Arke / ARM64EC investigation

Arke 0.1.0 runs with the x86_64 Rosetta/GPTK 4 runtime on the test Mac, but
the user reports geometry corruption. Native FEX renderer output has not been
validated with Arke. Changing renderer is not yet a confirmed rendering fix.

## Identified crash location

The captured Mullion flight record reports `EXCEPTION_ILLEGAL_INSTRUCTION`
(`0xc000001d`) at `d3d12core.dll+0x26c450`, after LeviLamina enables Arke.
The pinned Mullion DLL's COFF symbols resolve this address exactly to:

`mullion::MTLD3D12CommandQueueImpl<true>::ExecuteCommandLists(unsigned int, ID3D12CommandList* const*)`

The file's original instructions there are ARM64 instructions, beginning
`ff c3 02 d1` (`sub sp, sp, #0xb0`). The same method has an ARM64EC symbol
and no `EXP+#...` hybrid-patchable x64 fast-forward entry. These observations
support an x64 hook/native-entry interop failure; they do not prove every
part of Arke's hook/trampoline behavior. An earlier VKD3D crash occurred in
DXGI at a different native entry and has not been symbolicated to a method.

Microsoft describes x64 fast-forward sequences as the ARM64EC mechanism for
compatibility with existing x64 hook implementations. Applying
`__declspec(hybrid_patchable)` to a non-exported function requests such an entry.
The LLVM-MinGW fixture confirms this also generates an x64 FFS for a virtual
method pointer, rather than exposing only its native ARM64EC implementation.

References:

- https://learn.microsoft.com/en-us/windows/arm/arm64ec-abi#fast-forward-sequences
- https://github.com/aaf2tbz/mullion/tree/f5dad40efdc5b66518ac19ba304106deaf7e810c
- https://github.com/TsudaKageyu/minhook/tree/v1.3.4

## Candidate patch and limits

`patches/mullion/0002-arm64ec-command-queue-hook-entry.patch` annotates the
identified queue method on ARM64EC builds. It applies cleanly to Mullion commit
`f5dad40efdc5b66518ac19ba304106deaf7e810c`, used by Blockintosh Wine 2.0.

This is a **targeted candidate**, not a verified Arke fix. The four Windows
ARM64X modules (D3D12 loader/core, DXGI and WineMetal) have now been rebuilt with
it. The core's `ExecuteCommandLists` x64 FFS was verified at RVA `0x464000`,
beginning `48 8b c4 48 89 58 20 55 5d e9`. No patched runtime has been installed,
and further Arke hook targets may need the same treatment. VKD3D/DXGI requires its own corresponding
entry-point audit. A successful fixture test does not establish Arke or shader
compatibility. Arke imports LeviLamina's memory hook API; the generic test uses
MinHook to isolate the ABI issue, not to reproduce that implementation exactly.

## Reproduce the ABI test

`tests/arm64ec_hook_target.cpp` supplies ordinary and hybrid-patchable virtual
methods with integer and floating-point arguments and stack arguments.
`tests/arm64ec_hook_probe.c` is an AMD64 executable which verifies a native
call, applies an x64 hook to the patchable method, calls the original through
its relocated trampoline, then removes the hook and verifies restoration.

Build using `scripts/build-arm64ec-hook-probe.py`, passing `--toolchain` (the
LLVM-MinGW bin directory), `--minhook` (unmodified v1.3.4 sources), and `--output`.
The builder verifies pinned MinHook source hashes (LF line endings, trailing
file whitespace normalized) and checks the generated FFS
symbols. The test DLL is ARM64X; the hook executable is AMD64.

Run `scripts/probe-arm64ec-hooks.py` with `--wine`, `--binaries`, and `--output`.
It creates a new prefix inside the output directory and launches no game or
player profile. `--reproduce-native-crash` also attempts the unsafe ordinary
native-entry hook on the test fixture only; it is off by default. A failed
preparation or wrong hook result is never counted as success.

The local build/static checks pass. Runtime execution in the Codex sandbox
stops before the fixture loads: `wineserver: bind: Operation not permitted`.
`results/summary.json` records that as **blocked**, not as an ABI test failure
or pass. Run the probe from a normal Terminal session for the runtime result.

An escalated execution request was also made after the user explicitly asked
for it. The tool rejected the request before presenting a prompt because this
session's granular permission configuration has `sandbox_approval: false`.

## Renderer build details

The candidate source was reconstructed from clean cached Mullion commit
`d0745fb0bc817802e0c6dbad989dc6b9a3a58365` plus upstream's source delta to the
pinned `f5dad40e` commit. All 65 added/modified source files were checked against
GitHub's Git blob SHA-1s after excluding the documented annotation; removed
source files were removed. Existing checkout modifications were not used.

The PE build uses LLVM-MinGW 20261020, Meson 1.9.1, Ninja 1.13.0 and the pinned
Wine 2.0 import libraries. Cached `winebuild` tooling stamps the Wine builtin
marker. The original Wine 2.0 native `winemetal.so` is copied unchanged to the
candidate: no Wine core or native Metal bridge has been patched.

The Metal command shader and its two project headers are byte-identical to the
cached build, so its compiled AIR/metallib were reused with recorded hashes.
The Metal CLI is unavailable in this environment. No CPU object files were
reused; the Windows modules were rebuilt from source. The version header labels
the candidate `f5dad40e-arke-hook-entry-candidate`.

The diagnostic bundle includes the exact source tree, patch and build metadata.
It has not been installed into a signed runtime or tested with Arke. It must be
tested as a controlled overlay before considering launcher integration.

## Client-only debug candidate (build 79.1)

The follow-up candidate avoids replacing Mullion. See
[`client-bridge-debug.md`](client-bridge-debug.md) for its test procedure and limits.
`native/arke_bridge/` supplies an AMD64 import proxy for the exact local Arke
0.1.0 binary. It forwards ordinary LeviLamina imports and x64 hooks, and gives
native DXGI/D3D12 vtable targets separately allocated x64 hook entries. Only
exact read-only function-pointer references are redirected in memory; renderer
instructions and on-disk runtime files are unchanged.

`scripts/launcher_arke_bridge.py` changes only the verified RAM launch copy of
Arke, gated by the separate debug bundle's marker and FEX backend. The base
launcher remains unaffected. `scripts/build-arke-bridge.py` builds the proxy;
`scripts/build-arke-debug.py` packages the inherited build-79 launcher and
unchanged runtimes with the bridge and a disposable-prefix ABI test.

The ABI fixture now includes a `bridge` mode and tests native callers as well
as x64 callers, original trampolines and hook removal. Its DLL path is converted
to a Windows `Z:` path, and RTTI is disabled to remove the unbundled `libc++.dll`
dependency responsible for the previous Terminal test's load failure.

Both binaries build, all proxy exports/forwarders and the installed Arke's
import-name-only edit were statically verified, and 31 focused Python tests
pass. The packaged debug app passes deep/strict signature verification, with
all inherited runtime payload hashes preserved. Runtime testing remains pending:
the Wine server socket is sandbox-blocked, and this new chat's explicit
escalation request was automatically rejected by the same approval policy.
