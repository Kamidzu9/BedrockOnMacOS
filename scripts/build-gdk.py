"""Experimental standalone x86_64 WineGDK DLL build with community mcSoda tools."""
import argparse
from launcher_paths import ENGINE as ENGINE_ID, engine_root
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from build_patches import apply_build_patch

ROOT = Path(__file__).resolve().parent.parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--engine", type=Path, default=engine_root(ENGINE_ID))
parser.add_argument("--diagnostic", action="store_true")
parser.add_argument("--output", type=Path)
args = parser.parse_args()
engine = args.engine.expanduser().resolve()
subprocess.run([sys.executable, str(ROOT / "scripts/prepare-sources.py"), "--gdk-only"], check=True)
source = ROOT / "upstream/WineGDK"
work = args.output.resolve() if args.output else ROOT / ("artifacts/gdk-diagnostic-build" if args.diagnostic else "artifacts/gdk-build")
work.mkdir(parents=True, exist_ok=True)
# Work only on an isolated copy of the module and headers.
shutil.copytree(source / "dlls/xgameruntime", work / "dlls/xgameruntime", dirs_exist_ok=True)
shutil.copytree(source / "include", work / "include", dirs_exist_ok=True)
patches = ROOT / "upstream/BedrockOnLinux/third_party/winegdk-native5"
for pattern in ("0003-*", "0006-*", "0009-*"):
    patch = next(patches.glob(pattern))
    apply_build_patch(work, patch)
patch_lock = json.loads((ROOT / "sources.lock.json").read_text()).get("local_gdk_patches", {})
for patch in sorted((ROOT / "patches/gdk").glob("*.patch")):
    if hashlib.sha256(patch.read_bytes()).hexdigest() != patch_lock.get(patch.name):
        raise SystemExit("Local GDK patch checksum mismatch: " + str(patch))
    apply_build_patch(work, patch)
if args.diagnostic:
    import importlib.util
    spec = importlib.util.spec_from_file_location("gdk_async_instrument", ROOT / "scripts/instrument-gdk-async.py")
    instrumentation = importlib.util.module_from_spec(spec); spec.loader.exec_module(instrumentation)
    instrumentation.instrument(work / "dlls/xgameruntime")
generated = work / "generated"
generated.mkdir(exist_ok=True)
headers = engine / "include/wine/windows"
widl = engine / "bin/widl"
winebuild = engine / "bin/winebuild"
compiler = shutil.which("x86_64-w64-mingw32-gcc")
if not compiler:
    raise SystemExit("MinGW x86_64 compiler is required.")
def run(command):
    subprocess.run([str(c) for c in command], cwd=work, check=True)
module = work / "dlls/xgameruntime"
for name, idl in (("xuser", work / "include/xuser.idl"),
                  ("xgame", work / "include/xgame.idl"),
                  ("provider", module / "provider.idl")):
    run([widl, "-m64", "-h", "-I", work / "include", "-I", headers,
         "-o", generated / (name + ".h"), idl])
run([winebuild, "--def", "-b", "x86_64-w64-mingw32", "-E",
     module / "xgameruntime.spec", "-o", generated / "xgameruntime.def"])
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
sources = sorted(p for p in module.rglob("*.c") if "tests" not in p.parts)
run([compiler, "-shared", "-O2", "-D__WINESRC__", "-D__WINE_USE_MSVCRT",
     "-I", generated, "-I", work / "include", "-I", module,
     "-I", engine / "include", "-I", headers,
     *sources, generated / "xgameruntime.def",
     "-L", generated, "-lntdll", "-luser32", "-ladvapi32", "-lcrypt32",
     "-lcombase", "-lwinhttp", "-lbcrypt",
     "-o", work / "xgameruntime.dll"])
run([compiler, "-O2", ROOT / "tests/gdk_store_probe.c",
     "-o", work / "gdk_store_probe.exe"])
run([compiler, "-O2", "-D__WINESRC__", "-I", module,
     "-I", work / "include", "-I", headers, ROOT / "tests/gdk_threading_probe.c",
     "-o", work / "gdk_threading_probe.exe"])
# Production packaging ships this runtime only when this record matches the
# current pinned patch set (build-feature-debug.py).
if not args.diagnostic:
    lock = json.loads((ROOT / "sources.lock.json").read_text())
    (work / "gdk-build.json").write_text(json.dumps({
        "wineGDK": lock["WineGDK"]["commit"],
        "localPatches": lock.get("local_gdk_patches", {}),
        "sha256": hashlib.sha256((work / "xgameruntime.dll").read_bytes()).hexdigest()}, indent=2) + "\n")
print(work / "xgameruntime.dll")
run([compiler, "-O2", "-D__WINESRC__", "-D__WINE_USE_MSVCRT",
     "-I", generated, "-I", work / "include", "-I", module,
     "-I", engine / "include", "-I", headers,
     ROOT / "tests/gdk_http_certificate_probe.c",
     "-L", generated, "-lntdll", "-lwinhttp", "-lcrypt32", "-lole32",
     "-o", work / "gdk_http_certificate_probe.exe"])

if args.diagnostic:
    run([compiler, "-O2", "-D__WINESRC__", "-DBOM_EXPECT_DIAGNOSTIC_PROXY", "-I", module,
         "-I", work / "include", "-I", headers, ROOT / "tests/gdk_threading_probe.c",
         "-o", work / "gdk_async_trace_probe.exe"])
