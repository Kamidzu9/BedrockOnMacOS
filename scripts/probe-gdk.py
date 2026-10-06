"""Load the experimental GDK DLL in an isolated GameHub Wine prefix."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parent.parent
work = ROOT / "artifacts/gdk-build"
engine = Path.home() / "Library/Application Support/com.gamemac.www/wine-engine/containers/wine_installations/10000073"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--fex", action="store_true", help="Use native ARM64EC Wine and FEX")
args = parser.parse_args()
if args.fex:
    engine = engine.parent / "10000074"
compiler = shutil.which("x86_64-w64-mingw32-gcc")
if not compiler or not (work / "xgameruntime.dll").is_file():
    raise SystemExit("Build the isolated GDK DLL first.")
subprocess.run([compiler, str(ROOT / "tests/gdk_load_probe.c"), "-o",
                str(work / "gdk_load_probe.exe")], check=True)
env = dict(os.environ)
env["WINEPREFIX"] = str(ROOT / "artifacts" /
                         ("gdk-fex-probe-prefix" if args.fex else "gdk-probe-prefix"))
env["WINEDEBUG"] = "-all"
env["WINEDLLOVERRIDES"] = "winemenubuilder.exe=d"
if args.fex:
    fex = engine.parents[2] / "downloads/FEX-0826/wine"
    if not fex.is_dir():
        raise SystemExit("Installed GameHub FEX component not found.")
    env["WINEDLLPATH"] = str(fex)
    env["WINEDLLOVERRIDES"] += ";libarm64ecfex=n,b;libwow64fex=n,b"
    for arch, dll in (("amd64", "libarm64ecfex.dll"), ("x86", "libwow64fex.dll")):
        subprocess.run([str(engine / "bin/wine"), "reg", "add",
                        "HKLM\\Software\\Microsoft\\Wow64\\" + arch,
                        "/ve", "/d", dll, "/f"],
                       env=env, check=True, timeout=120)
log = work / "gdk-load-probe.log"
log.unlink(missing_ok=True)
subprocess.run([str(engine / "bin/wine"), str(work / "gdk_load_probe.exe"),
                "xgameruntime.dll", "Z:" + str(log).replace("/", "\\")],
               cwd=work, env=env, check=True, timeout=120)
if not log.is_file() or "version range verified" not in log.read_text():
    raise SystemExit("The GDK probe did not report successful execution.")
print(log.read_text(), end="")
