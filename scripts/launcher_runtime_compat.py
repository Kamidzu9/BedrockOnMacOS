"""App-wide, per-launch Gaming Services compatibility from runtime diagnostics.

Never patch the licensed executable or permanently disable version checks.
The host may retry one observed Gaming Services revision when the user opts
in; a newer GDK interface always requires a runtime implementation update.
"""
from contextlib import contextmanager
import fcntl
import json
import os
import re
import subprocess

import launcher_graphics as graphics
import launcher_profiles as profiles

MISMATCH = re.compile(r'BOM_RUNTIME_VERSION_MISMATCH gdk=(\d+) services=(\d+) maximum=(\d+)')
GDK_INTERFACE = 10002
SETTING = 'runtimeCompatibilityRetry'


@contextmanager
def settings_lock():
    profiles.DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    with os.fdopen(os.open(profiles.DATA / '.runtime-compatibility.lock',
                           os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield profiles.DATA / 'launcher-settings.json'


def read_settings(path):
    if path.is_symlink() or path.parent.is_symlink() or path.exists() and path.stat().st_size > 16384:
        raise RuntimeError('The launcher settings are invalid.')
    settings = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(settings, dict) or SETTING in settings and not isinstance(settings[SETTING], bool):
        raise RuntimeError('The launcher settings are invalid.')
    return settings


def legacy_opt_in():
    for profile in profiles.profiles():
        path = graphics.settings_path(profile['id'])
        try:
            if path.is_symlink() or path.parent.is_symlink() or path.stat().st_size > 16384:
                continue
            settings = json.loads(path.read_text())
            if isinstance(settings, dict) and settings.get('previewRuntimeCompatibility') is True:
                return True
        except (OSError, ValueError):
            continue
    return False


def enabled():
    # Persist migration once, so later profile imports/removal cannot change an
    # app-wide choice. A saved False always takes precedence over legacy flags.
    with settings_lock() as path:
        settings = read_settings(path)
        if SETTING not in settings:
            settings[SETTING] = legacy_opt_in()
            profiles.atomic_json(path, settings)
        return settings[SETTING]


def save(value):
    with settings_lock() as path:
        profiles.atomic_json(path, {**read_settings(path), SETTING: bool(value)})


def attempt(command, env, on_staged=None):
    mismatch = None
    initialized = False
    with subprocess.Popen(command, env=env, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors='replace', bufsize=1) as child:
        for line in child.stdout:
            print(line, end='', flush=True)
            if on_staged and 'Licensed main image staged on verified RAM disk.' in line:
                on_staged()
            match = MISMATCH.search(line)
            if match:
                mismatch = tuple(map(int, match.groups()))
            if 'BOM_RUNTIME_INITIALIZED ' in line:
                initialized = True
        code = child.wait()
    # A later optional-component check must not restart a completed session.
    if initialized:
        mismatch = None
    return code, mismatch


def launch(command, env, *, allow_retry, on_staged=None):
    env = dict(env)
    # Keep the existing runtime DLL's environment protocol; its historical name
    # does not restrict it to Preview. Only this launcher may grant a retry.
    env.pop('BOM_GDK_PREVIEW_SERVICES', None)
    def run_attempt():
        return attempt(command, env, on_staged) if on_staged else attempt(command, env)
    code, mismatch = run_attempt()
    if mismatch:
        gdk, services, maximum = mismatch
        if allow_retry and gdk == GDK_INTERFACE and maximum < services <= 0xFFFFFFFF:
            print('This build requests Gaming Services ' + str(services) +
                  '. Retrying once with the app-wide experimental compatibility option.', flush=True)
            env['BOM_GDK_PREVIEW_SERVICES'] = str(services)
            code, mismatch = run_attempt()
        if mismatch:
            gdk, services, maximum = mismatch
            if gdk != GDK_INTERFACE:
                raise RuntimeError('This build requires an unsupported GDK interface (' + str(gdk) + '). Update the compatibility runtime before launching it.')
            if allow_retry:
                raise RuntimeError('Gaming Services compatibility retry did not resolve this build’s runtime mismatch (services ' + str(services) + '). Update the compatibility runtime before launching it.')
            raise RuntimeError('This build requests Gaming Services ' + str(services) +
                ', newer than the tested runtime (' + str(maximum) + '). Enable Gaming Services compatibility retry in Settings to try once with this revision.')
    if code:
        raise subprocess.CalledProcessError(code, command)
