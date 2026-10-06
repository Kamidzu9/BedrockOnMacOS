"""Build the pinned WineGDK WinRT module for isolated macOS Wine tests."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from build_patches import apply_build_patch

ROOT = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--engine", type=Path, default=Path.home() /
    "Library/Application Support/com.gamemac.www/wine-engine/containers/wine_installations/10000073")
args = parser.parse_args()
engine = args.engine.expanduser().resolve()
subprocess.run([sys.executable, str(ROOT / "scripts/prepare-sources.py"), "--gdk"], check=True)
source = ROOT / "upstream/WineGDK"
work = ROOT / "artifacts/winrt-build"
work.mkdir(parents=True, exist_ok=True)
for name in ("twinapi.appcore", "wintypes", "windows.ui.core.textinput", "windows.web"):
    shutil.copytree(source / "dlls" / name, work / "dlls" / name, dirs_exist_ok=True)
shutil.copytree(source / "include", work / "include", dirs_exist_ok=True)
for patch in sorted((ROOT / "patches/winegdk").glob("*.patch")):
    apply_build_patch(work, patch)
generated = work / "generated"
generated.mkdir(exist_ok=True)
headers = engine / "include/wine/windows"
compiler = shutil.which("x86_64-w64-mingw32-gcc")
if not compiler:
    raise SystemExit("MinGW x86_64 compiler is required.")
def run(command):
    subprocess.run([str(c) for c in command], cwd=work, check=True)
module = work / "dlls/twinapi.appcore"
for name in ("shobjidl", "windows.foundation", "windows.security.exchangeactivesyncprovisioning",
             "windows.system.profile", "windows.system.userprofile",
             "windows.ui.viewmanagement", "windows.applicationmodel.datatransfer",
             "windows.applicationmodel.core", "windows.foundation.metadata", "windows.media", "windows.storage.streams", "windows.globalization", "windows.ui.text.core", "windows.ui.viewmanagement.core", "windows.data.json"):
    run([engine / "bin/widl", "-m64", "-h", "-I", work / "include", "-I", headers,
         "-o", generated / (name + ".h"), work / "include" / (name + ".idl")])
run([engine / "bin/widl", "-m64", "-h", "-I", work / "include", "-I", headers,
     "-o", generated / "wintypes_private.h", work / "dlls/wintypes/wintypes_private.idl"])
# This standalone PE exports implemented entry points only; it is not a full Wine build.
exports = [line.split("(")[0].split()[-1] for line in (module / "twinapi.appcore.spec").read_text().splitlines()
           if line.startswith("@ stdcall") and "DllRegisterServer" not in line and "DllUnregisterServer" not in line]
(generated / "twinapi.appcore.def").write_text("EXPORTS\n" + "\n".join(exports) + "\n")
for name in ("ntdll", "combase"):
    spec = source / "dlls" / name / (name + ".spec")
    if name == "ntdll":
        # MinGW targets UCRT. Wine's legacy ntdll swprintf has a different ABI;
        # leave CRT functions to the compiler's own runtime import libraries.
        lines = [line for line in spec.read_text().splitlines()
                 if line.startswith("@") and line.split("(")[0].split()[-1].startswith(
                     ("Nt", "Zw", "Rtl", "Ldr", "Tp", "__wine_"))]
        spec = generated / "ntdll.spec"
        spec.write_text("\n".join(lines) + "\n")
    run([engine / "bin/winebuild", "--implib", "-b", "x86_64-w64-mingw32", "-E",
         spec, "-o", generated / ("lib" + name + ".a")])
(generated / "standalone.c").write_text(' #include "windef.h"\n#include "winbase.h"\nHRESULT WINAPI DllCanUnloadNow(void) { return S_FALSE; }\n')
run([compiler, "-shared", "-O2", "-D__WINESRC__", "-D__WINE_USE_MSVCRT", "-D_CONTRACT_GEN",
     "-I", generated, "-I", work / "include", "-I", module, "-I", engine / "include", "-I", headers,
     *sorted(module.glob("*.c")), generated / "standalone.c", generated / "twinapi.appcore.def", "-L", generated,
     "-lntdll", "-lcombase", "-ladvapi32", "-lole32", "-luser32", "-luuid",
     "-o", work / "twinapi.appcore.dll"])
for name in ("wintypes", "windows.ui.core.textinput", "windows.web"):
    module = work / "dlls" / name
    exports = [line.split("(")[0].split()[-1] for line in (module / (name + ".spec")).read_text().splitlines()
               if line.startswith("@ stdcall") and "DllRegisterServer" not in line and "DllUnregisterServer" not in line]
    (generated / (name + ".def")).write_text("EXPORTS\n" + "\n".join(exports) + "\n")
    run([compiler, "-shared", "-O2", "-D__WINESRC__", "-D__WINE_USE_MSVCRT", "-D_CONTRACT_GEN",
         "-I", generated, "-I", work / "include", "-I", module, "-I", engine / "include", "-I", headers,
         *sorted(module.glob("*.c")), generated / "standalone.c", generated / (name + ".def"),
         "-L", generated, "-lntdll", "-lcombase", "-lole32", "-luuid", "-o", work / (name + ".dll")])
run([compiler, "-municode", "-O2", "-I", generated, "-I", work / "include", "-I", headers,
     ROOT / "tests/winrt_probe.c", "-L", generated, "-lcombase", "-lole32", "-luuid",
     "-o", work / "winrt_probe.exe"])
run([compiler, "-O2", "-I", generated, "-I", work / "include", "-I", headers,
     ROOT / "tests/json_probe.c", "-L", generated, "-lcombase", "-lole32", "-luuid",
     "-o", work / "json_probe.exe"])
print(work / "twinapi.appcore.dll")
