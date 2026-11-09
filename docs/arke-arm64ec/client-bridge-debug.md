# Blockintosh Arke Debug — build 79.1

This is a local test candidate, not a verified Arke compatibility fix. The app
inherits build 79's Swift launcher and signed Wine 2.0 runtimes unchanged.
It adds an AMD64 client hook bridge, Python staging and hook diagnostics.
It does not contain the patched Mullion candidate, Arke, Minecraft or player data.

## Test

1. Quit the other Blockintosh launcher and game before testing.
2. Double-click `Run-ABI-Probe.command` beside this file. It uses the included
   FEX runtime in a disposable prefix. Save `ABI-Results/summary.json` and the
   three logs. A passing `bridge` test must report `AFTER result=1021`,
   `NATIVE_CALLER result=1021`, and both restored values as `21`.
3. Open `Blockintosh-Arke-Debug-build79.1.app`. Select **Runtime: FEX**, then
   **VKD3D** first. Use Minecraft **1.26.60 Release** with LeviLamina **26.60.5**
   and **Arke 0.1.0** installed in that profile. If you only installed Arke in
   Rosetta, install LeviLamina for FEX and copy your existing `arke` mod folder
   into the FEX profile's mods folder using Add-ons → Enhancements → Open Mods.
   This test build does not move mods or settings between runtimes.
4. Launch and first check whether the menu loads. Then open a test world and
   try a shader you already tested under Rosetta. Record the shader and its
   version. Close the game before repeating with Mullion.
5. Send the launch log and its matching `*.arke-bridge.log` from
   `~/Library/Application Support/BedrockOnMacOS/logs/launches`, the ABI probe
   results, and a screenshot if rendering works or looks corrupt.

The bridge activates automatically only in this app, only for FEX/VKD3D or
FEX/Mullion, and only when the exact pinned Arke 0.1.0 binary is installed.
It prints `Arke ARM64EC client bridge enabled (debug)` when staging succeeds.
Unknown Arke binaries stop before launching rather than receiving an untested
binary patch. Set `BOM_ARKE_EC_BRIDGE=0` in the launcher's environment for an
unbridged diagnostic launch; the normal app is also an unchanged control.

The hook proxy logs `BOM_ARKE_BRIDGE initialized`, the native module/RVA, entry
addresses, hook results and pointer replacement counts. `REJECT` means it
stopped the test process before handing an unsupported native entry to the x64
hook engine. It does not silently disable Arke or report that as success.

## How it works

Only the RAM-staged Arke DLL's `LeviLamina.dll` import name changes, to
`bomarkehk.dll`. That proxy forwards 29 imports directly to the installed
LeviLamina DLL and intercepts `hook`, `hookEx` and `unhook`.

Normal x64 targets pass through to LeviLamina. For native ARM64EC targets in
DXGI/D3D12, the proxy allocates an x64 entry with a hookable prefix and a tail
jump to the original method. After LeviLamina hooks the x64 entry, exact
aligned pointers to that native method in its module's read-only data are
atomically redirected to the entry. Both the detour's original-function
trampoline and ordinary calls still reach the original ARM64EC implementation.
Renderer instructions and on-disk renderer files are untouched. Entries remain
allocated until process exit so disabling Arke does not leave dangling pointers.

This does not translate arbitrary x64 patches into ARM64 instructions. It uses
Wine/FEX's existing x64/ARM64EC transitions at a hookable x64 boundary. It covers
the observed COM/vtable hook pattern; native targets without eligible pointer
references are rejected. Shader compatibility and geometry correctness still
require testing in game.

## Validation and limits

The bridge and revised ABI probe compile with LLVM-MinGW 20261020. Static checks
verify all 32 required proxy exports. Python tests cover import redirection,
architecture/malformed-input rejection, FEX/debug gating, profile preservation
through linked mod directories, and rejection of an unknown Arke binary.
The fixture exercises floating-point and stack arguments, the x64 detour and
original trampoline, an ARM64EC caller, and hook removal.

Wine runtime testing remains pending. This session's sandbox blocks the Wine
server socket, and automatic approval review rejected an elevated execution
request because sandbox approvals are disabled. The previous probe's Unix DLL
argument and missing C++ runtime dependency were corrected; its earlier
`LOAD_FAILED error=126` was not evidence about bridge behavior.
