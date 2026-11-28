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


def applied_record(target):
    """Patches already applied to this checkout, by name and content digest.

    A reverse check alone cannot answer this: once a later patch edits the
    same lines, reversing an earlier one no longer applies, so re-running this
    script would try to apply it a second time and fail.
    """
    path = target / ".bom-applied-patches.json"
    try:
        value = json.loads(path.read_text())
        return (path, value if isinstance(value, dict) else {})
    except (OSError, ValueError):
        return (path, {})


def apply_patch(target, path, digest, applied):
    record, value = applied
    if value.get(path.name) == digest:
        return
    if git(target, "apply", "--reverse", "--check", str(path), check=False).returncode != 0:
        git(target, "apply", "--check", str(path))
        git(target, "apply", str(path))
    value[path.name] = digest
    record.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--gdk", action="store_true", help="Also prepare the WineGDK module source")
parser.add_argument("--gdk-only", action="store_true", help="Prepare WineGDK and its patch source without touching Xodus")
args = parser.parse_args()
names = (("BedrockOnLinux", "WineGDK") if args.gdk_only else
         (("BedrockOnLinux", "xodus", "WineGDK") if args.gdk else ("BedrockOnLinux", "xodus")))
for name in names:
    spec = lock[name]
    target = ROOT / "upstream" / name
    fresh = not target.exists()
    if fresh:
        target.parent.mkdir(parents=True, exist_ok=True)
        clone = ["git", "clone", "--no-checkout", "--depth", "1"]
        if name == "WineGDK":
            clone += ["--filter=blob:none", "--sparse"]
        subprocess.run([*clone, spec["url"], str(target)], check=True)
    current = git(target, "rev-parse", "HEAD").stdout.strip()
    if current != spec["commit"]:
        # A --no-checkout clone has no work tree yet, so status lists every file as deleted.
        if not fresh and git(target, "status", "--porcelain").stdout.strip():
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
applied = applied_record(target)
patches = ROOT / "upstream/BedrockOnLinux/third_party/xodus/patches"
for name, expected in lock["xodus_patches"].items():
    path = patches / name
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != expected:
        raise SystemExit(f"Patch checksum mismatch: {path}")
    apply_patch(target, path, digest, applied)
print("Pinned Xodus source and five reviewed patches ready.")

for path in sorted((ROOT / "patches/xodus").glob("*.patch")):
    expected = lock.get("local_xodus_patches", {}).get(path.name)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected and digest != expected:
        raise SystemExit(f"Local patch checksum mismatch: {path}")
    apply_patch(target, path, digest, applied)
print("Local macOS RAM-disk and profile patches ready.")
