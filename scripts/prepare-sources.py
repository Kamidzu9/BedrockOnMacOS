"""Recreate pinned acquisition sources without resetting existing work."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent.parent
lock = json.loads((ROOT / "sources.lock.json").read_text())

def git(path, *args, check=True):
    return subprocess.run(["git", "-C", str(path), *args], check=check,
                          capture_output=True, text=True)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--gdk", action="store_true", help="Also prepare the WineGDK module source")
parser.add_argument("--gdk-only", action="store_true", help="Prepare WineGDK and its patch source without touching Xodus")
args = parser.parse_args()
names = (("BedrockOnLinux", "WineGDK") if args.gdk_only else
         (("BedrockOnLinux", "xodus", "WineGDK") if args.gdk else ("BedrockOnLinux", "xodus")))
for name in names:
    spec = lock[name]
    target = ROOT / "upstream" / name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        clone = ["git", "clone", "--no-checkout", "--depth", "1"]
        if name == "WineGDK":
            clone += ["--filter=blob:none", "--sparse"]
        subprocess.run([*clone, spec["url"], str(target)], check=True)
    current = git(target, "rev-parse", "HEAD").stdout.strip()
    if current != spec["commit"]:
        if git(target, "status", "--porcelain").stdout.strip():
            raise SystemExit(f"{target} has changes; refusing to replace them.")
        git(target, "fetch", "--depth", "1", "origin", spec["commit"])
        git(target, "checkout", "--detach", spec["commit"])
    if name == "WineGDK":
        git(target, "sparse-checkout", "set", "include", "dlls/xgameruntime",
            "dlls/combase", "dlls/ntdll/unix", "dlls/twinapi.appcore", "dlls/wintypes", "dlls/windows.ui.core.textinput", "dlls/gameinput", "dlls/windows.web", "dlls/windows.storage")

if args.gdk_only:
    print("Pinned WineGDK source and community patch source ready.")
    raise SystemExit(0)

target = ROOT / "upstream/xodus"
patches = ROOT / "upstream/BedrockOnLinux/third_party/xodus/patches"
for name, expected in lock["xodus_patches"].items():
    path = patches / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Patch checksum mismatch: {path}")
    if git(target, "apply", "--reverse", "--check", str(path), check=False).returncode == 0:
        continue
    git(target, "apply", "--check", str(path))
    git(target, "apply", str(path))
print("Pinned Xodus source and five reviewed patches ready.")

for path in sorted((ROOT / "patches/xodus").glob("*.patch")):
    expected = lock.get("local_xodus_patches", {}).get(path.name)
    if expected and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Local patch checksum mismatch: {path}")
    if git(target, "apply", "--reverse", "--check", str(path), check=False).returncode == 0:
        continue
    git(target, "apply", "--check", str(path))
    git(target, "apply", str(path))
print("Local macOS RAM-disk and profile patches ready.")
