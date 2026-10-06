"""Per-launch Preview services compatibility, based on safe runtime diagnostics.

Never patch the licensed executable or permanently disable version checks.
The host may retry one observed Gaming Services revision when the user opts
in; a newer GDK interface always requires a runtime implementation update.
"""
import json
import re
import subprocess

import launcher_graphics as graphics
import launcher_profiles as profiles

MISMATCH = re.compile(r'BOM_RUNTIME_VERSION_MISMATCH gdk=(\d+) services=(\d+) maximum=(\d+)')
GDK_INTERFACE = 10002


def enabled(profile):
    path = graphics.settings_path(profile)
    if not path.exists():
        return False
    if path.is_symlink() or path.stat().st_size > 16384:
        raise RuntimeError('The profile launch settings are invalid.')
    value = json.loads(path.read_text())
    return isinstance(value, dict) and value.get('previewRuntimeCompatibility') is True


def save(profile, value):
    path = graphics.settings_path(profile)
    if path.is_symlink() or path.parent.is_symlink() or path.exists() and path.stat().st_size > 16384:
        raise RuntimeError('The profile launch settings are invalid.')
    settings = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(settings, dict):
        raise RuntimeError('The profile launch settings are invalid.')
    settings.setdefault('graphicsBackend', graphics.DEFAULT)
    profiles.atomic_json(path, {**settings, 'previewRuntimeCompatibility': bool(value)})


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


def launch(command, env, *, preview, allow_retry, on_staged=None):
    env = dict(env)
    # A shell or another profile must not opt this account into a retry.
    env.pop('BOM_GDK_PREVIEW_SERVICES', None)
    def run_attempt():
        return attempt(command, env, on_staged) if on_staged else attempt(command, env)
    code, mismatch = run_attempt()
    if mismatch:
        gdk, services, maximum = mismatch
        if preview and allow_retry and gdk == GDK_INTERFACE and maximum < services <= 0xFFFFFFFF:
            print('Preview requests Gaming Services ' + str(services) +
                  '. Retrying once with this profile’s experimental compatibility option.', flush=True)
            env['BOM_GDK_PREVIEW_SERVICES'] = str(services)
            code, mismatch = run_attempt()
        if mismatch:
            if gdk != GDK_INTERFACE:
                raise RuntimeError('This build requires a newer GDK interface (' + str(gdk) + '). Update the compatibility runtime before launching it.')
            raise RuntimeError('This build requests Gaming Services ' + str(services) +
                ', newer than the tested runtime (' + str(maximum) + '). For Preview testing, enable the experimental compatibility retry in Settings.')
    if code:
        raise subprocess.CalledProcessError(code, command)
