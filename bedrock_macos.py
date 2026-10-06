#!/usr/bin/env python3
"""Experimental macOS acquisition and runtime diagnostics for Windows Bedrock."""
import argparse
import json
import os
from pathlib import Path
import platform
import plistlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PRODUCTS = {"release": "9NBLGGH2JHXJ", "preview": "9P5X4QVLC2XR"}
DEFAULT_ENGINE = Path.home() / "Library/Application Support/com.gamemac.www/wine-engine"

def binary_info(path):
    path = Path(path)
    try:
        with path.open("rb") as handle:
            header = handle.read(32)
    except OSError:
        return {"path": str(path), "format": "missing"}
    kind = "unknown"
    arch = None
    if header[:4] == bytes.fromhex("7f454c46"):
        kind = "ELF"
    elif header[:4] in (bytes.fromhex("cffaedfe"), bytes.fromhex("feedfacf")):
        kind = "Mach-O"
        endian = "little" if header[:4] == bytes.fromhex("cffaedfe") else "big"
        cpu = int.from_bytes(header[4:8], endian)
        arch = {0x01000007: "x86_64", 0x0100000c: "arm64"}.get(cpu, hex(cpu))
    elif header[:4].hex() in ("cafebabe", "bebafeca", "cafebabf", "bfbafeca"):
        kind = "Mach-O universal"
    elif header.startswith(b"#!"):
        kind = "script"
    elif header.startswith(b"MZ"):
        kind = "PE"
    return {"path": str(path), "format": kind, "architecture": arch}

def read_manifest(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}

def doctor(engine_root, xodus):
    engines, fex = [], []
    installations = engine_root / "containers/wine_installations"
    if installations.is_dir():
        for location in sorted(installations.iterdir()):
            manifest = read_manifest(location / "manifest.json")
            if not manifest:
                continue
            loader = binary_info(location / "bin/wine")
            if loader["format"] == "script":
                loader["wrapped_loader"] = binary_info(location / "Wine.app/Contents/MacOS/wine")
            dll_root = location / "lib/wine"
            mapped = []
            for ntdll in dll_root.glob("*-unix/ntdll.so"):
                try:
                    if b"WINE_DLL_FILE_MAP" in ntdll.read_bytes():
                        mapped.append(str(ntdll))
                except OSError:
                    pass
            engines.append({
                "id": location.name, "name": manifest.get("name"),
                "version": manifest.get("version"),
                "architecture": manifest.get("architecture"),
                "loader": loader, "image_map_markers": mapped,
                "xgameruntime_dlls": [str(p) for p in dll_root.glob("*-windows/xgameruntime.dll")],
            })
    downloads = engine_root / "downloads"
    if downloads.is_dir():
        for location in sorted(downloads.iterdir()):
            if "fex" in location.name.lower():
                fex.append({"name": location.name,
                            "unix_libraries": [binary_info(p) for p in
                                               sorted(location.glob("wine/*-unix/*"))]})
    version = None
    try:
        with Path("/Applications/GameHub.app/Contents/Info.plist").open("rb") as handle:
            version = plistlib.load(handle).get("CFBundleShortVersionString")
    except (OSError, ValueError, plistlib.InvalidFileException):
        pass
    info = binary_info(xodus)
    return {
        "host": {"system": platform.system(), "architecture": platform.machine(),
                 "macos": platform.mac_ver()[0]},
        "gamehub_version": version, "engines": engines, "fex_components": fex,
        "xodus": info,
        "acquisition_binary_available": (platform.system() == "Darwin" and
            info["format"] in ("Mach-O", "Mach-O universal") and os.access(xodus, os.X_OK)),
        "gameplay_verified": False,
        "limitations": [
            "FEX Wine libraries do not demonstrate a Linux executable runtime.",
            "Image-map marker presence is not a functional loader test.",
            "Live sign-in and licensed extraction passed on the development Mac; this scanner does not check accounts.",
            "This scanner does not run Minecraft; recorded development gameplay evidence is in docs/validation.json.",
            "The development x64/D3DMetal route uses standalone GDK/WinRT modules and native GameInput; FEX gameplay is not established.",
        ],
    }

def run_xodus(binary, args):
    if platform.system() != "Darwin":
        raise SystemExit("This prototype requires macOS.")
    if binary_info(binary)["format"] not in ("Mach-O", "Mach-O universal") or not os.access(binary, os.X_OK):
        raise SystemExit("Build native Xodus: python3 scripts/build-xodus.py")
    # Keep the real home directory and upstream's native macOS Keychain backend.
    return subprocess.call([str(binary), *args])

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xodus", help="Native xodus-cli binary")
    parser.add_argument("--engine-root", type=Path, default=DEFAULT_ENGINE)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("doctor", help="Read-only installed runtime inspection")
    check.add_argument("--json", action="store_true")
    commands.add_parser("login", help="Open Xodus Microsoft sign-in")
    commands.add_parser("xodus-help", help="Show native Xodus help")
    for name in ("resolve", "download"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--edition", choices=PRODUCTS, default="release")
        if name == "download":
            cmd.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    binary = Path(args.xodus or os.environ.get("BOM_XODUS") or
                  ROOT / "upstream/xodus/target/release/xodus-cli").expanduser().resolve()
    if args.command == "doctor":
        report = doctor(args.engine_root.expanduser(), binary)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print("BedrockOnMacOS experimental runtime check")
            print("GameHub:", report["gamehub_version"] or "not found")
            for engine in report["engines"]:
                print(f"  {engine['id']}: {engine['name']} ({engine['architecture']})")
                print("    main-image map marker:", "present; untested" if
                      engine["image_map_markers"] else "not found")
                print("    xgameruntime.dll:", "present; untested" if
                      engine["xgameruntime_dlls"] else "not found")
            for component in report["fex_components"]:
                formats = sorted({p["format"] for p in component["unix_libraries"]})
                print("FEX:", component["name"], ", ".join(formats))
            print("Native Xodus:", "available" if
                  report["acquisition_binary_available"] else "build required")
            print("Recorded development test: singleplayer, inputs and Vibrant Visuals passed; see docs/validation.json")
        return 0
    if args.command == "login":
        return run_xodus(binary, ["login"])
    if args.command == "resolve":
        return run_xodus(binary, ["download", "--dry-run", PRODUCTS[args.edition]])
    if args.command == "download":
        destination = args.destination.expanduser().resolve()
        return run_xodus(binary, ["streaming", PRODUCTS[args.edition], str(destination)])
    return run_xodus(binary, ["--help"])

if __name__ == "__main__":
    sys.exit(main())
