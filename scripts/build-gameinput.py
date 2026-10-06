"""Build the pinned WineGDK GameInput implementation for isolated Wine tests."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
ROOT = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--engine", type=Path, default=Path.home() /
    "Library/Application Support/com.gamemac.www/wine-engine/containers/wine_installations/10000073")
args = parser.parse_args()
engine = args.engine.expanduser().resolve()
subprocess.run([sys.executable, str(ROOT / "scripts/prepare-sources.py"), "--gdk"], check=True)
source = ROOT / "upstream/WineGDK"
work = ROOT / "artifacts/gameinput-build"
work.mkdir(parents=True, exist_ok=True)
module = work / "dlls/gameinput"
shutil.copytree(source / "dlls/gameinput", module, dirs_exist_ok=True)
shutil.copytree(source / "include", work / "include", dirs_exist_ok=True)
generated = work / "generated"
generated.mkdir(exist_ok=True)
headers = engine / "include/wine/windows"
compiler = shutil.which("x86_64-w64-mingw32-gcc")
if not compiler: raise SystemExit("MinGW x86_64 compiler is required.")
def run(command):
    subprocess.run([str(c) for c in command], cwd=work, check=True)
run([engine / "bin/widl", "-m64", "-h", "-I", work / "include", "-I", headers,
     "-o", generated / "gameinput.h", work / "include/gameinput.idl"])
exports = [line.split("(")[0].split()[-1] for line in (module / "gameinput.spec").read_text().splitlines()
           if line.startswith("@ stdcall")]
(generated / "gameinput.def").write_text("EXPORTS\n" + "\n".join(exports) + "\n")
(generated / "standalone.c").write_text('#include "windef.h"\n#include "winbase.h"\nHRESULT WINAPI DllCanUnloadNow(void) { return S_FALSE; }\n')
for name in ("ntdll", "combase"):
    spec = source / "dlls" / name / (name + ".spec")
    if name == "ntdll":
        lines = [line for line in spec.read_text().splitlines()
                 if line.startswith("@") and line.split("(")[0].split()[-1].startswith(
                     ("Nt", "Zw", "Rtl", "Ldr", "Tp", "__wine_"))]
        spec = generated / "ntdll.spec"
        spec.write_text("\n".join(lines) + "\n")
    run([engine / "bin/winebuild", "--implib", "-b", "x86_64-w64-mingw32", "-E", spec,
         "-o", generated / ("lib" + name + ".a")])
run([compiler, "-shared", "-O2", "-D__WINESRC__", "-D__WINE_USE_MSVCRT", "-D_GAMEINPUT_",
     "-I", generated, "-I", work / "include", "-I", module, "-I", engine / "include", "-I", headers,
     *[module / name for name in ("gameinput.c", "inputdevice.c", "inputreading.c", "mouinput.c")],
     generated / "standalone.c", generated / "gameinput.def", "-L", generated, "-lntdll", "-lcombase",
     "-luser32", "-lhid", "-lsetupapi", "-ldinput8", "-ldxguid", "-lole32", "-luuid",
     "-o", work / "gameinput.dll"])
print(work / "gameinput.dll")
