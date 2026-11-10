"""Recognize the observed Arke teardown failure only after bounded prefix cleanup."""
from pathlib import Path
import re
import subprocess
import time

import launcher_diagnostics as diagnostics

ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
KNOWN_SIGNATURES = ('dxcompiler-teardown', 'taskqueue-failfast-teardown')


class ShutdownEvidence:
    """Current child output only; no stale log scanning or arbitrary exit-code masking."""
    def __init__(self):
        self.enabled = False
        self.mods_stopping = False
        self.stopped_at = None
        self.prior_fault = False
        self.other_fault = False
        self.taskqueue = False
        self.access_violation = False
        self.signature = None

    def observe(self, line):
        line = ANSI.sub('', line)
        if '[arke] enabled' in line:
            # Re-enabling a hot-disabled mod starts a fresh lifecycle.
            self.__init__()
            self.enabled = True
        if '[LeviLamina] Disabling mods...' in line:
            self.mods_stopping = self.enabled
        if re.search(r'\[LeviLamina\] Disabling arke v\d', line) and self.mods_stopping:
            self.stopped_at = time.monotonic()
        fault = ('Unhandled exception' in line or 'flight record of exception' in line or
                 'failed assertion' in line or 'EXCEPTION_ACCESS_VIOLATION' in line)
        if self.stopped_at is None:
            if fault:
                self.prior_fault = True
            return
        if 'Handle: handle leak detected (' in line and ':TaskQueue)' in line:
            self.taskqueue = True
        if 'EXCEPTION_ACCESS_VIOLATION' in line:
            self.access_violation = True
        if re.search(r'^mullion: flight record of exception in dxcompiler\.dll\+0x3ca320\b', line):
            self.signature = 'dxcompiler-teardown'
        elif 'Unhandled exception code c0000409' in line and self.taskqueue and self.access_violation:
            self.signature = 'taskqueue-failfast-teardown'
        elif fault and 'EXCEPTION_ACCESS_VIOLATION' not in line:
            self.other_fault = True

    def matches(self, code):
        return (type(code) is int and code in (9, -9) and self.enabled and self.mods_stopping and
                self.stopped_at is not None and time.monotonic() - self.stopped_at <= 15 and
                not self.prior_fault and not self.other_fault and self.signature in KNOWN_SIGNATURES)


def stop_prefix(wine, env):
    """Stop and wait for this launch's Wine server after its main child has exited."""
    prefix = env.get('WINEPREFIX')
    if not prefix or not Path(prefix).is_absolute() or Path(prefix).resolve() == Path('/'):
        return False
    server = Path(wine).parent / 'wineserver'
    if not server.is_file():
        return False
    cleanup_env = dict(env)
    # The Metal/game hook belongs in the game, never in wineserver.
    cleanup_env.pop('DYLD_INSERT_LIBRARIES', None)
    try:
        stop = subprocess.run([str(server), '-k'], env=cleanup_env, capture_output=True, timeout=5)
        if stop.returncode not in (0, 1):
            return False
        waited = subprocess.run([str(server), '-w'], env=cleanup_env, capture_output=True, timeout=5)
        return waited.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def finish(wine, env, evidence, raw):
    # Decide eligibility before cleanup so stopping services cannot create the
    # evidence that makes an earlier gameplay failure look like a normal quit.
    known_teardown = evidence.matches(raw)
    cleaned = stop_prefix(wine, env)
    suppressed = known_teardown and cleaned
    diagnostics.record({'type': 'arke-shutdown', 'attempt': env.get('BOM_LAUNCH_ATTEMPT'),
                        'rawReturncode': raw, 'knownTeardown': known_teardown,
                        'signature': evidence.signature, 'cleanupComplete': cleaned,
                        'suppressed': suppressed}, env)
    if suppressed:
        print('Minecraft closed. Known Arke teardown error retained in the launch log; Wine session stopped.', flush=True)
        return 0
    if not cleaned:
        print('Arke session cleanup could not be verified; shutdown errors remain visible.', flush=True)
        return raw or 1
    return raw


def suppressed_event(event, raw):
    return (raw in (9, -9) and event.get('rawReturncode') == raw and
            event.get('knownTeardown') is True and event.get('cleanupComplete') is True and
            event.get('suppressed') is True and event.get('signature') in KNOWN_SIGNATURES)
