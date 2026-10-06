"""Small, verifiable setup operations for an isolated Wine prefix."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess


def quoted(value):
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def value_line(name, value):
    encoded = f"dword:{value:08x}" if isinstance(value, int) else quoted(value)
    return (quoted(name) if name else "@") + "=" + encoded


def registry_matches(registry, entries):
    """Check persisted HKLM values, without starting a Wine helper.

    Only our single-line REG_SZ/REG_DWORD values are compared. Missing,
    unreadable, or different values require a real Wine registry import.
    This never edits Wine's system.reg directly.
    """
    try:
        contents = Path(registry).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    sections = {}
    current = None
    for line in contents.splitlines():
        match = re.match(r"^\[(.*?)\](?: \d+)?$", line)
        if match:
            current = match[1].casefold()
            sections[current] = set()
        elif current is not None and (line.startswith('"') or line.startswith("@=")):
            sections[current].add(line)
    return all(
        {value_line(name, value) for name, value in values.items()}
        <= sections.get(key.replace("\\", "\\\\").casefold(), set())
        for key, values in entries.items()
    )


def registration_text(entries):
    lines = ["Windows Registry Editor Version 5.00", ""]
    for key, values in entries.items():
        lines.append("[HKEY_LOCAL_MACHINE\\" + key + "]")
        lines.extend(value_line(name, value) for name, value in values.items())
        lines.append("")
    return "\r\n".join(lines)


def install_dll(source, destination):
    """Reuse identical regular files; replace symlinks without following them."""
    source, destination = Path(source), Path(destination)
    def digest(path):
        with path.open("rb") as stream:
            result = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                result.update(block)
            return result.digest()
    if not destination.is_symlink() and destination.is_file():
        if source.stat().st_size == destination.stat().st_size and digest(source) == digest(destination):
            return False
    temporary = destination.with_name(".bom-" + str(os.getpid()) + "-" + destination.name)
    try:
        shutil.copy2(source, temporary)
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return True


def configure_registry(wine, prefix, env, entries):
    prefix = Path(prefix)
    if registry_matches(prefix / "system.reg", entries):
        print("Registry setup already present; skipping Wine registry helpers.", flush=True)
        return False
    prefix.mkdir(parents=True, exist_ok=True)
    registration = prefix / ".bedrock-setup.reg"
    registration.write_text(registration_text(entries), encoding="utf-16")
    print("Applying prefix registry setup (timeout: 60 seconds)...", flush=True)
    try:
        subprocess.run([str(wine), "reg", "import", "Z:" + str(registration).replace("/", "\\")],
                       env=env, check=True, timeout=60)
    except subprocess.TimeoutExpired as error:
        raise SystemExit("Wine registry setup timed out before Minecraft launched. "
                         "Close any game using this experimental prefix and retry.") from error
    return True
