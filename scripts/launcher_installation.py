"""Fail closed on missing/truncated game assets before touching player data."""
import json
from pathlib import Path
import subprocess
import launcher_auth

ROOT = Path(__file__).resolve().parents[1]
XODUS = launcher_auth.core_path() if launcher_auth.enabled() else ROOT / 'upstream/xodus/target/release/xodus-cli'


def download_problem(game):
    """Explain the launcher's discovery failure without guessing its cause."""
    game = Path(game)
    missing = []
    try:
        if not any((game / name).is_file() for name in ('appxmanifest.xml', 'AppxManifest.xml')):
            missing.append('AppxManifest.xml')
        missing += [name for name in ('Minecraft.Windows.exe', '.xodus-streaming.msixvc')
                    if not (game / name).is_file()]
    except OSError as error:
        return 'Could not read the downloaded files: ' + str(error) + '.'
    return ('Missing required files: ' + ', '.join(missing) + '.' if missing
            else 'The downloaded app manifest is invalid or could not be read.')


def verify(game):
    try:
        result = subprocess.run([str(XODUS), 'verify-install', str(Path(game).resolve())],
                                capture_output=True, text=True, timeout=60)
        report = json.loads(result.stdout)
        if (not isinstance(report, dict) or type(report.get('checkedFiles')) is not int
                or report['checkedFiles'] < 1 or not isinstance(report.get('incompleteFiles'), list)):
            raise ValueError('Invalid installation inventory result')
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise RuntimeError('Minecraft installation verification failed. Reinstall this build before launching. '
                           'Your worlds have not been modified.') from error
    if result.returncode or report['incompleteFiles']:
        raise RuntimeError('Minecraft has missing or incomplete game files. Reinstall this same build to repair '
                           'its assets before launching. Your worlds have not been modified.')
    return report


def folder_bytes(folder):
    total = 0
    for path in Path(folder).rglob('*'):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def delete_build(game, installed, library_roots):
    """Remove one shared Minecraft build from the launcher's library.

    Only a folder the launcher itself discovered as an installed build, and that
    lives directly in one of its library folders, is removed. Profiles, worlds,
    packs, enhancements and sign-ins are stored elsewhere and are kept. The
    folder is first renamed to a hidden name so the build disappears from the
    library atomically, even if removing its files is interrupted.
    """
    import shutil
    game = Path(game).resolve()
    record = next((g for g in installed if Path(g['path']).resolve() == game), None)
    if record is None:
        raise RuntimeError('That Minecraft build is no longer installed. Refresh Builds and try again.')
    roots = [Path(root).resolve() for root in library_roots]
    if not any(game == root or game.parent == root or game.parent.parent == root for root in roots):
        raise RuntimeError('Blockintosh only removes builds stored in its own library. Remove this folder in Finder.')
    size = folder_bytes(game)
    hidden = game.with_name('.deleting-' + game.name)
    if hidden.exists():
        shutil.rmtree(hidden)
    game.rename(hidden)
    shutil.rmtree(hidden, ignore_errors=True)
    if hidden.exists():
        raise RuntimeError('Some files of Minecraft ' + record['version'] + ' could not be removed. '
                           'The build was taken out of the library; remove ' + str(hidden) + ' in Finder.')
    return {'path': str(game), 'version': record['version'], 'edition': record['edition'], 'freedBytes': size}
