#!/bin/bash
# Run corewindow_probe.exe on each Blockintosh Wine 6.0 renderer lane, with the environment
# scripts/launcher_graphics.py runtime_plan() gives that lane, in throwaway prefixes under PROBE_WORK.
# See docs/uwp-feasibility.md. Build the probe first (MinGW-w64, x86_64):
#   x86_64-w64-mingw32-gcc -O1 -o "$PROBE_WORK/corewindow_probe.exe" tools/uwp-probes/corewindow_probe.c -luuid
# usage: PROBE_WORK=/some/empty/dir [BLOCKINTOSH_ENGINES=...] run-corewindow-lanes.sh <lane>...
#   lanes: rosetta-wined3d rosetta-gptk3 rosetta-gptk4 rosetta-mullion fex-vkd3d fex-mullion fex-dxvk11
# The first run in a prefix creates it, which can take longer than a probe's 120 s limit (FEX: about 3.5 minutes);
# run `wine wineboot -u` in that prefix first. A small window opens for about a second per run.
: "${PROBE_WORK:?set PROBE_WORK to a work directory outside the repository}"
HERE="$PROBE_WORK"
ENG="${BLOCKINTOSH_ENGINES:-$(cd "$(dirname "$0")/../.." && pwd)/artifacts/runtime/engines}"
X86="$ENG/blockintosh-wine-6.0-x86_64"; XC="$X86/Blockintosh Wine x86_64.app/Contents"
ARM="$ENG/blockintosh-wine-6.0-arm64"; AC="$ARM/Blockintosh Wine.app/Contents"
OUT="$HERE/results"; mkdir -p "$OUT"
run() { # lane wine prefix api env...
  local lane=$1 wine=$2 prefix=$3 api=$4; shift 4
  echo "===== $lane $api" | tee "$OUT/$lane-$api.log"
  env -i HOME="$HOME" PATH=/usr/bin:/bin:/usr/sbin:/sbin USER="$USER" TMPDIR="$TMPDIR" \
      WINEPREFIX="$prefix" WINEDEBUG=-all "$@" \
      /usr/bin/timeout 120 "$wine" "$HERE/corewindow_probe.exe" "$api" >>"$OUT/$lane-$api.log" 2>&1
  echo "exit $?" >> "$OUT/$lane-$api.log"
  cat "$OUT/$lane-$api.log"
}
for lane in "$@"; do
  case $lane in
  rosetta-*) W="$X86/bin/wine"; P="$HERE/prefix-x86_64";;
  fex-*) W="$ARM/bin/wine"; P="$HERE/prefix-arm64";;
  esac
  case $lane in
  rosetta-wined3d)
    for api in d3d11 d3d12; do run $lane "$W" "$P" $api; done;;
  rosetta-gptk3|rosetta-gptk4)
    G="$XC/share/metalsharp/runtime/d3dmetal-gptk3"; [ $lane = rosetta-gptk4 ] && G="$XC/share/metalsharp/runtime/d3dmetal-gptk4-beta3"
    E=(CX_ACTIVE_GRAPHICS_BACKEND=d3dmetal D3DMETAL_RUNTIME_DIR="$G" WINEDLLPATH_PREPEND="$G/wine"
       WINE_GPTK_LIBD3DSHARED_PATH="$G/external/libd3dshared.dylib" WINEDLLOVERRIDES="d3d11,d3d12,d3d12core,dxgi=b")
    [ $lane = rosetta-gptk4 ] && E+=(D3DM_MTL4=0 D3DM_SUPPORT_DXR=0)
    [ $lane = rosetta-gptk3 ] && [ ! -f "$G/wine/x86_64-windows/d3d12core.dll" ] && E[5]="WINEDLLOVERRIDES=d3d11,d3d12,dxgi=b;d3d12core=d"
    for api in d3d11 d3d12; do run $lane "$W" "$P" $api "${E[@]}"; done;;
  rosetta-mullion)
    L="$XC/lib/dxmt"
    E=(CX_ACTIVE_GRAPHICS_BACKEND=dxmt DXMT_RUNTIME_DIR="$L" WINEDLLPATH_PREPEND="$L"
       "WINEDLLOVERRIDES=d3d12,d3d12core,d3d11,dxgi,d3d10core,winemetal=b;amd_ags_x64=d" MULLION_D3D12_METAL4=0)
    for api in d3d11 d3d12; do run $lane "$W" "$P" $api "${E[@]}"; done;;
  fex-vkd3d)
    E=(GRAPHICS_BACKEND=vkd3d WINE_SONAME_LIBVULKAN="$ARM/lib/libvulkan.1.dylib"
       VK_DRIVER_FILES="$ARM/share/vulkan/icd.d/MoltenVK_icd.json" VK_ICD_FILENAMES="$ARM/share/vulkan/icd.d/MoltenVK_icd.json"
       MVK_CONFIG_DEFERRED_PIPELINES=0 MVK_CONFIG_PARALLEL_STAGE_COMPILE=0 VKD3D_CONFIG=force_raw_va_cbv
       METALSHARP_METAL_VERSION=3 "WINEDLLOVERRIDES=d3d12,d3d12core,dxgi=b;d3d11,d3d10core=d")
    run $lane "$W" "$P" d3d12 "${E[@]}";;
  fex-dxvk11)  # the same lane with DXVK's D3D11 allowed (the launcher disables D3D11 on FEX today)
    E=(GRAPHICS_BACKEND=vkd3d WINE_SONAME_LIBVULKAN="$ARM/lib/libvulkan.1.dylib"
       VK_DRIVER_FILES="$ARM/share/vulkan/icd.d/MoltenVK_icd.json" VK_ICD_FILENAMES="$ARM/share/vulkan/icd.d/MoltenVK_icd.json"
       METALSHARP_METAL_VERSION=3 "WINEDLLOVERRIDES=d3d12,d3d12core,dxgi,d3d11,d3d10core=b")
    run $lane "$W" "$P" d3d11 "${E[@]}";;
  fex-mullion)
    E=(GRAPHICS_BACKEND=dxmt MULLION_D3D12_METAL4=0 "WINEDLLOVERRIDES=d3d11,d3d10core=d")
    run $lane "$W" "$P" d3d12 "${E[@]}"
    E=(GRAPHICS_BACKEND=dxmt MULLION_D3D12_METAL4=0)
    run $lane-d3d11 "$W" "$P" d3d11 "${E[@]}";;
  esac
done
