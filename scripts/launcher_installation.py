"""Fail closed on missing/truncated game assets before touching player data."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
XODUS = ROOT / 'upstream/xodus/target/release/xodus-cli'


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
