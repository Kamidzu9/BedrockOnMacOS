"""Metadata-only setup checks and explicitly requested first-run operations."""
import subprocess

import launcher_accounts as accounts
from launcher_requirements import require_rosetta


def snapshot(profile, xodus):
    try:
        require_rosetta()
        rosetta = {'ready': True, 'message': None}
    except RuntimeError as error:
        rosetta = {'ready': False, 'message': str(error)}
    scope = accounts.store_scope(profile)
    return {'store': accounts.store_status(scope), 'storeScope': scope,
            'xodusAvailable': xodus.is_file(), 'rosetta': rosetta}


def sign_in(profile, expected_scope, xodus):
    scope = accounts.store_scope(profile)
    if scope != expected_scope:
        raise RuntimeError('The selected account changed. Check setup again before signing in.')
    import launcher_auth
    if launcher_auth.enabled():
        identifier = launcher_auth.add_account(lambda event: None, replace=accounts.resolve(profile))
        if accounts.resolve(profile) != identifier:
            accounts.assign(profile, identifier)
        return snapshot(profile, xodus)
    if not xodus.is_file():
        raise RuntimeError('Xodus is missing. Reinstall Blockintosh, then try again.')
    if scope != 'default' and b'BOM_XODUS_PROFILE' not in xodus.read_bytes():
        raise RuntimeError('This Xodus build cannot sign in for the selected account. Update Blockintosh.')
    # Xodus owns the Microsoft webview. Its output may contain authentication
    # details, so only a metadata snapshot is returned to the launcher.
    try:
        result = subprocess.run([str(xodus), 'login'], env=accounts.scope_environment(scope),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        raise RuntimeError('The Microsoft sign-in window could not open. Try again.') from None
    if result.returncode:
        raise RuntimeError('Sign-in was closed or could not finish. Open Microsoft sign-in and try again.')
    result = snapshot(profile, xodus)
    if not result['store']['available']:
        raise RuntimeError('Sign-in finished, but saved credentials could not be checked. Check setup again.')
    if not result['store']['saved']:
        raise RuntimeError('Sign-in is not complete yet. Open Microsoft sign-in and finish every prompt before closing the window.')
    return result


def install_rosetta(agreed):
    if not agreed:
        raise RuntimeError('Agree to Apple’s software license before installing Rosetta.')
    try:
        require_rosetta()
        return
    except RuntimeError as error:
        if 'Rosetta 2 is required' not in str(error):
            raise
    # The fixed command is elevated by macOS; the launcher never handles the
    # administrator password. Agreement is supplied only after the UI opt-in.
    script = ('do shell script "/usr/sbin/softwareupdate --install-rosetta '
              '--agree-to-license" with administrator privileges')
    try:
        result = subprocess.run(['/usr/bin/osascript', '-e', script],
                                capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        raise RuntimeError('Rosetta installation is taking longer than expected. Check setup again before retrying.') from None
    except OSError:
        raise RuntimeError('The macOS installer could not open. Try again.') from None
    if result.returncode:
        if '-128' in result.stderr:
            raise RuntimeError('Rosetta installation was cancelled. You can try again when you’re ready.')
        raise RuntimeError('Rosetta could not be installed. Check your internet connection and try again.')
    require_rosetta()
