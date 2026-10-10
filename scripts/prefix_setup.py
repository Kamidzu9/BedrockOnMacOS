"""Small, verifiable setup operations for an isolated Wine prefix."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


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


def install_gameinput(wine, prefix, installer, env, *, repair=False):
    """Copy the licensed MSI payload directly; never run MSI installation actions."""
    from launcher_gameinput import extract_payload
    prefix, installer = Path(prefix), Path(installer)
    destination = prefix / 'drive_c/Program Files/Microsoft GameInput'
    redist = destination / 'x64/GameInputRedist.dll'
    if redist.is_file() and not repair:
        return redist
    if not installer.is_file():
        raise SystemExit("The selected licensed game has no bundled GameInput installer.")
    if not destination.resolve().is_relative_to(prefix.resolve()):
        raise SystemExit('The GameInput directory points outside this profile. Restore a local runtime directory first.')
    prefix.mkdir(parents=True, exist_ok=True)
    print(('Restoring' if repair else 'Preparing') + ' Microsoft GameInput from the licensed game payload...', flush=True)
    with tempfile.TemporaryDirectory(prefix='.gameinput-', dir=prefix) as temporary:
        staging = Path(temporary)
        files = extract_payload(installer, staging)
        for relative in files:
            target = destination / relative
            if not target.parent.resolve().is_relative_to(prefix.resolve()):
                raise SystemExit('A GameInput directory points outside this profile.')
            target.parent.mkdir(parents=True, exist_ok=True)
            if install_dll(staging / relative, target):
                print('Installed GameInput payload:', relative, flush=True)
    # The MSI normally invokes this same helper. Register from the canonical C:
    # location so service paths cannot retain a literal %SystemDrive% directory.
    print('Registering the Microsoft GameInput runtime (timeout: 60 seconds)...', flush=True)
    try:
        subprocess.run([str(wine), 'regsvr32', '/s',
                        r'C:\Program Files\Microsoft GameInput\x64\GameInputRedist.dll'],
                       env=env, cwd=prefix, check=True, timeout=60)
    except subprocess.TimeoutExpired as error:
        raise SystemExit('GameInput runtime registration timed out. Close Blockintosh and retry Repair.') from error
    except subprocess.CalledProcessError as error:
        raise SystemExit(f'GameInput files were restored, but runtime registration failed (Wine exit {error.returncode}). Try Repair again.') from error
    service = destination / 'x64/GameInputRedistService.exe'
    if service.is_file():
        print('Registering the Microsoft GameInput service (timeout: 60 seconds)...', flush=True)
        try:
            subprocess.run([str(wine), r'C:\Program Files\Microsoft GameInput\x64\GameInputRedistService.exe',
                            '/serviceconfig'], env=env, cwd=prefix, check=True, timeout=60)
        except subprocess.TimeoutExpired as error:
            raise SystemExit('GameInput service registration timed out. Close Blockintosh and retry Repair.') from error
        except subprocess.CalledProcessError as error:
            raise SystemExit(f'GameInput files were restored, but service registration failed (Wine exit {error.returncode}). Try Repair again.') from error
    if not redist.is_file():
        raise SystemExit('The licensed GameInput payload did not provide the required x64 runtime.')
    return redist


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
