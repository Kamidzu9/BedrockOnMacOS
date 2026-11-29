"""Build the pinned native macOS Xodus CLI."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
if platform.system() != "Darwin":
    raise SystemExit("This build helper requires macOS.")
env = dict(os.environ)
rustup = Path("/opt/homebrew/opt/rustup/bin")
if rustup.is_dir():
    env["PATH"] = str(rustup) + os.pathsep + env.get("PATH", "")
for tool in ("cargo", "protoc"):
    if not shutil.which(tool, path=env.get("PATH")):
        raise SystemExit(f"Required build tool missing: {tool}")
subprocess.run([sys.executable, str(ROOT / "scripts/prepare-sources.py")], check=True)
subprocess.run(["cargo", "+" + env.get("BOM_RUST_TOOLCHAIN", "nightly"), "build",
                "--release", "--locked", "--manifest-path",
                str(ROOT / "upstream/xodus/Cargo.toml"), "-p", "xodus-cli"],
               env=env, check=True)
sys.path.insert(0, str(ROOT / "scripts"))
from build_signing import sign_keychain_client
sign_keychain_client(ROOT / "upstream/xodus/target/release/xodus-cli")
