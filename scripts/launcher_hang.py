"""Opt-in, bounded capture for the existing Wine handoff; never stops the game."""
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import threading
import time
import zipfile

from launcher_paths import DATA, ROOT
from launcher_wait_graph import relationships
from launcher_wait_symbols import resolve as resolve_wait_symbol

FLAGS = ('BOM_HANG_TRACE', 'BOM_SYNC_TRACE', 'BOM_METAL_FENCE_TRACE', 'BOM_GDK_ASYNC_TRACE')
MAX_FILE = 16 * 1024 * 1024
MAX_CAPTURES = 3
RETENTION = 10
SYNC_HISTORY_EVENTS = 32768
SYNC_HISTORY_SECONDS = 90


def atomic_json(path, value):
    path = Path(path)
    temporary = path.with_suffix('.tmp')
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600), 'w') as out:
        json.dump(value, out, ensure_ascii=True)
    temporary.replace(path)


def read_json(path):
    try:
        path = Path(path)
        if path.is_symlink() or path.stat().st_size > MAX_FILE:
            return {}
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def prepare(env):
    result = dict(env)
    if result.get('BOM_HANG_TRACE') != '1':
        return result
    log = Path(result['BOM_LAUNCH_LOG'])
    directory = log.parent.parent / 'diagnostics' / log.stem
    directory.mkdir(parents=True, mode=0o700, exist_ok=False)
    result.update({key: '1' for key in FLAGS})
    result['BOM_SYNC_THRESHOLD_MS'] = str(threshold(result))
    result.update(BOM_DIAGNOSTICS_DIR=str(directory), BOM_DIAGNOSTICS_SESSION=str(directory), BOM_METAL_PERFORMANCE_TRACE='1')
    # Export only these public configuration fields, never the full environment.
    release = read_json(ROOT / 'release.json')
    lock = read_json(ROOT / 'sources.lock.json')
    try:
        chip = subprocess.check_output(['/usr/sbin/sysctl', '-n', 'machdep.cpu.brand_string'], text=True, timeout=2).strip()
    except (OSError, subprocess.SubprocessError):
        chip = platform.processor()
    atomic_json(directory / 'session.json', {
        'launch_id': log.stem, 'runtime_build': release,
        'runtime': lock.get('runtime_downloads', {}).get('mcsoda_diagnostic', {}).get('sha256'),
        'macOS': platform.mac_ver()[0], 'architecture': platform.machine(), 'chip': chip,
        'instrumentation': {key: result.get(key) for key in FLAGS},
        'wait_threshold_ms': threshold(result),
        'limitations': ['Handle identities are process-local; aliases and external signalers can be unknown.',
                       'A stall candidate is not proof of a deadlock or out-of-memory.',
                       'Rosetta stack unwinding can repeat dispatcher frames; retain raw syscall registers.']})
    # Bound old session retention. Never remove the current or active sessions.
    for old in sorted(directory.parent.glob('launch-*'), key=lambda p: p.stat().st_mtime, reverse=True)[RETENTION:]:
        if old != directory and not (old / 'active.json').exists() and not old.is_symlink():
            import shutil
            shutil.rmtree(old)
    return result


def attempt_environment(env):
    if env.get('BOM_HANG_TRACE') != '1':
        return dict(env)
    root = Path(env.get('BOM_DIAGNOSTICS_SESSION', env['BOM_DIAGNOSTICS_DIR']))
    attempt = env.get('BOM_LAUNCH_ATTEMPT') or 'manual'
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', attempt):
        raise RuntimeError('Invalid diagnostic attempt ID.')
    directory = root / ('attempt-' + attempt)
    directory.mkdir(mode=0o700, exist_ok=True)
    return dict(env, BOM_DIAGNOSTICS_DIR=str(directory), BOM_DIAGNOSTICS_SESSION=str(root))


def threshold(env):
    try:
        return min(60000, max(1000, int(env.get('BOM_SYNC_THRESHOLD_MS', '5000'))))
    except ValueError:
        return 5000


def sanitize(text):
    # Export a small allowlisted evidence set; raw preauth/caches never enter it.
    text = re.sub(r'(?i)(bearer\s+)[\w.\-+/=]+', r'\1<redacted>', text)
    text = re.sub(r'(?i)((?:access[_-]?token|refresh[_-]?token|xsts|authorization|private[_-]?key)\s*[=:]\s*)[^\s,}]+', r'\1<redacted>', text)
    text = re.sub(r'\b\d{12,20}\b', '<account-id>', text)
    text = text.replace(str(ROOT), '<APP>')
    text = text.replace(str(Path.home()), '<HOME>')
    text = re.sub(r'/Users/[^/\s]+', '/Users/<user>', text)
    text = re.sub(r'/Volumes/Xodus-[^/\s]+', '<RAMDISK>', text)
    return text


def sanitize_document(text, name):
    if not name.endswith('.json'):
        return sanitize(text)
    try:
        value = json.loads(text)
    except ValueError:
        return json.dumps({'unavailable': 'Incomplete JSON snapshot omitted from export.'})
    def clean(item):
        if isinstance(item, dict):
            return {key: '<redacted>' if key.lower() in ('account', 'account_id', 'accountname', 'effectiveaccount', 'storescope', 'user_id') or any(secret in key.lower().replace('-', '_')
                    for secret in ('access_token', 'refresh_token', 'authorization', 'private_key', 'credential', 'xsts', 'xuid', 'gamertag'))
                    else clean(child) for key, child in item.items()}
        if isinstance(item, list):
            return [clean(child) for child in item]
        return sanitize(item) if isinstance(item, str) else item
    return json.dumps(clean(value), ensure_ascii=True)


def session_directory(data=DATA):
    root = Path(data) / 'logs/diagnostics'
    sessions = [p for p in root.glob('launch-*') if p.is_dir() and not p.is_symlink()]
    if not sessions:
        raise RuntimeError('No advanced diagnostic session exists. Enable Advanced Freeze Diagnostics, then launch Minecraft.')
    return max(sessions, key=lambda p: p.stat().st_mtime)


def control(action, *, test_id='', distance=None, data=DATA):
    directory = session_directory(data)
    if action not in ('observe', 'recovered', 'capture', 'frozen'):
        raise ValueError('Unsupported diagnostic action')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', test_id or 'test'):
        raise ValueError('Use a nonpersonal test ID containing letters, numbers, underscores or hyphens.')
    if distance is not None and not 2 <= distance <= 128:
        raise ValueError('Render distance must be 2–128 chunks; this records your setting without changing Minecraft.')
    atomic_json(directory / 'control.json', {'action': action, 'id': time.time_ns(),
        'world_test_id': test_id or 'test', 'render_distance': distance})
    return {'message': 'World-loading observation armed for five minutes.' if action == 'observe' else
          'Recovery/load completion recorded.' if action == 'recovered' else 'Freeze confirmation recorded.' if action == 'frozen' else 'Manual capture requested.'}


def export(destination, data=DATA):
    directory = session_directory(data)
    destination = Path(destination).expanduser()
    if destination.exists():
        raise RuntimeError('Choose a new diagnostic ZIP filename.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Only generated evidence, never full session logs, credential stores or worlds.
    allowed = {'session.json', 'test-runs.json', 'summary.json', 'wine-sync.json', 'gpu-events.json',
               'gdk-async.json', 'memory-timeline.json', 'process-sample.txt', 'recent-runtime.log',
               'sync-history.json', 'wait-relationships.json', 'observation-timeline.json', 'event-lifecycle.json'}
    items = []
    for path in sorted(directory.rglob('*')):
        if path.name in allowed and path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_FILE:
            items.append((path.relative_to(directory).as_posix(), path))
    active = read_json(directory / 'active.json')
    attempt = directory / str(active.get('attempt', ''))
    if attempt.is_dir() and not attempt.is_symlink() and attempt.parent == directory and type(active.get('pid')) is int:
        for suffix, label in (('sync', 'wine-sync'), ('gpu', 'gpu-events'), ('gdk', 'gdk-async')):
            path = attempt / f"{active['pid']}.{suffix}.json"
            value = read_json(path)
            if value:
                items.append(('current/' + label + '.json', sanitize_document(json.dumps(value), label + '.json')))
    if not items:
        raise RuntimeError('There are no diagnostics to export yet.')
    with destination.open('xb') as stream:
        os.chmod(destination, 0o600)
        with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in items:
                if isinstance(content, Path):
                    content = sanitize_document(content.read_text(errors='replace'), content.name)
                archive.writestr(name, content)
            archive.writestr('README.txt', 'Local beta diagnostics. Review before sharing. No automatic upload occurred.\n'
                             'Unknown associations remain unknown. Repeated Wine dispatcher frames do not prove recursion.\n')
    with zipfile.ZipFile(destination) as archive:
        if archive.testzip():
            raise RuntimeError('Diagnostic ZIP verification failed.')
    return destination


class Monitor:
    def __init__(self, child, env):
        self.child, self.env = child, env
        self.directory = Path(env['BOM_DIAGNOSTICS_DIR'])
        self.session = Path(env.get('BOM_DIAGNOSTICS_SESSION', env['BOM_DIAGNOSTICS_DIR']))
        self.pid = child.pid
        self.stop = threading.Event()
        self.last_control = None
        self.observed = None
        self.captures = 0
        self.last_capture = -1e9
        self.runs = []
        self.memory = deque(maxlen=90)
        self.sync_history = deque()
        self.sync_seen = set()
        self.history_evicted = 0
        self.context_history = deque(maxlen=90)
        self.last_history_write = -1e9
        self.started = time.monotonic()

    def snapshots(self):
        result = []
        for name in ('sync', 'gpu', 'gdk'):
            path = self.directory / f'{self.pid}.{name}.json'
            value = read_json(path)
            if value and name == 'sync':
                # Darwin CLOCK_MONOTONIC includes sleep; Python/Metal use mach
                # absolute time. Preserve native timestamps and map their epoch
                # explicitly before comparing snapshots or placing wait events.
                if value.get('clock') == 'macOS CLOCK_MONOTONIC':
                    offset = time.monotonic() - time.clock_gettime(time.CLOCK_MONOTONIC)
                    value['native_clock'] = value['clock']
                    value['clock'] = 'Python monotonic / mach absolute time seconds'
                    value['clock_offset_seconds'] = offset
                    value['clock_mapping'] = 'local paired clock reads; historical placement approximate if a wait spans system sleep'
                    def mapped(item, key):
                        if key in item and item[key] != 0:
                            item[key + '_native'] = item[key]
                            item[key] += offset
                    mapped(value, 'monotonic')
                    for event in value.get('events', []):
                        mapped(event, 'monotonic')
                    for history in value.get('object_histories', []):
                        mapped(history, 'wait_started_monotonic')
                        for event in history.get('pre_wait_anchors_and_recent_events', []) + history.get('events', []):
                            mapped(event, 'monotonic')
                    for wait in value.get('waits', []):
                        mapped(wait, 'wait_started_monotonic')
                        for obj in wait.get('handles', []):
                            mapped(obj, 'last_signal_monotonic')
                value['graph_begin'] = 'BOM_WAIT_GRAPH_BEGIN'
                value['graph_end'] = 'BOM_WAIT_GRAPH_END'
                for event in value.get('events', []):
                    event['marker'] = {1: 'BOM_SYNC_OBJECT_CREATE', 2: 'BOM_SYNC_SIGNAL', 3: 'BOM_SYNC_RESET',
                        4: 'BOM_SYNC_RELEASE', 5: 'BOM_SYNC_ACQUIRED', 6: 'BOM_SYNC_CLOSE', 7: 'BOM_SYNC_WAIT_END', 8: 'BOM_SYNC_ADDRESS_WAKE'}.get(event.get('op'), 'unknown')
                try:
                    size = int(self.env.get('BOM_GAME_IMAGE_SIZE', 0))
                    for wait in value.get('waits', []):
                        base = int(wait.get('main_image_base', '0'), 16)
                        wait['start_monotonic'] = wait.get('wait_started_monotonic', value['monotonic'] - wait['elapsed_ms'] / 1000)
                        wait['stack_callers'] = [dict(address=word, module=module['name'], rva=hex(int(word,16)-int(module['base'],16)), source='mapped stack word; not an unwound frame') for word in wait.get('stack_words',[]) for module in value.get('modules',[]) if int(module['base'],16)<=int(word,16)<int(module['base'],16)+module['size']]
                        wait['main_image_stack_rvas'] = [hex(int(word, 16) - base) for word in wait.get('stack_words', []) if base <= int(word, 16) < base + size]
                        for candidate in wait['stack_callers']:
                            module = next(m for m in value.get('modules', []) if m['name'] == candidate['module'])
                            resolve_wait_symbol(candidate, module)
                    for history in value.get('object_histories', []):
                        for event in history.get('pre_wait_anchors_and_recent_events', []) + history.get('events', []):
                            for candidate in event.get('caller_candidates', []):
                                module = next((m for m in value.get('modules', []) if m['name'] == candidate['module']), None)
                                if module:
                                    resolve_wait_symbol(candidate, module)
                except (ValueError, KeyError):
                    pass
                self.remember_sync(value)
            if value and name == 'gpu':
                for event in value.get('events', []):
                    if event.get('kind') == 14:
                        event['marker'] = 'BOM_APP_FOREGROUND_CHANGED'
                        continue
                    event['marker'] = {1: 'BOM_GPU_COMMAND_CREATE', 2: 'BOM_GPU_COMMAND_SUBMIT', 3: 'BOM_GPU_COMMAND_COMPLETE', 4: 'BOM_GPU_CPU_WAIT_BEGIN', 5: 'BOM_GPU_CPU_WAIT_END', 6: 'BOM_GPU_EVENT_WAIT', 7: 'BOM_GPU_EVENT_SIGNAL', 8: 'BOM_GPU_PRESENT_REQUEST', 10: 'BOM_GPU_FENCE_WAIT', 11: 'BOM_GPU_FENCE_UPDATE', 12: 'BOM_GPU_SHARED_EVENT_SIGNAL', 13: 'BOM_GPU_ENCODER'}.get(event.get('kind'), 'unknown')
            if value and name == 'gdk':
                # QPC and macOS uptime need not have the same epoch after sleep.
                # File write time provides an explicitly approximate correlation.
                try:
                    value['monotonic_estimate'] = time.monotonic() - max(0, time.time() - path.stat().st_mtime)
                    if value.get('published_qpc_seconds') and value.get('qpc_seconds'):
                        value['monotonic_estimate'] -= value['published_qpc_seconds'] - value['qpc_seconds']
                    value['clock_mapping'] = 'file-write-time estimate adjusted for measured QPC publication delay; sensitive to wall-clock changes and write latency'
                    for op in value.get('operations', []):
                        op['begin_monotonic_estimate'] = value['monotonic_estimate'] - op.get('age_ms', 0) / 1000
                        for field in ('callback_begin_qpc', 'callback_end_qpc'):
                            if op.get(field) and value.get('qpc_seconds'):
                                op[field.replace('_qpc', '_monotonic_estimate')] = value['monotonic_estimate'] - (value['qpc_seconds'] - op[field])
                except OSError:
                    pass
            result.append(value)
        return tuple(result)

    def remember_sync(self, value):
        now = value.get('monotonic', time.monotonic())
        for event in sorted(value.get('events', []), key=lambda row: row.get('seq', 0)):
            if event.get('monotonic', now) < now - SYNC_HISTORY_SECONDS:
                continue
            sequence = event.get('seq')
            if sequence is not None and sequence not in self.sync_seen:
                self.sync_history.append(event)
                self.sync_seen.add(sequence)
        while self.sync_history and (len(self.sync_history) > SYNC_HISTORY_EVENTS or
                self.sync_history[0].get('monotonic', now) < now - SYNC_HISTORY_SECONDS):
            self.sync_seen.discard(self.sync_history.popleft().get('seq'))
            self.history_evicted += 1

    def history_document(self):
        return {'events': list(self.sync_history), 'capacity': SYNC_HISTORY_EVENTS,
                'retention_seconds': SYNC_HISTORY_SECONDS, 'evicted': self.history_evicted,
                'interpretation': 'Deduplicated one-second snapshots; events dropped before observation remain unavailable.'}

    def tick(self, now=None):
        now = time.monotonic() if now is None else now
        sync, gpu, gdk = self.snapshots()
        command = read_json(self.session / 'control.json')
        if command.get('id') != self.last_control:
            self.last_control = command.get('id')
            if command.get('action') == 'observe':
                if self.observed:
                    self.finish_observation(now, None)
                self.observed = {**command, 'started': now, 'captures': 0}
            elif command.get('action') == 'frozen' and self.observed:
                self.observed['confirmed_at'] = now
                self.capture(sync, gpu, gdk, now, manual=True)
            elif command.get('action') == 'recovered' and self.observed:
                self.finish_observation(now, True)
            elif command.get('action') == 'capture':
                self.capture(sync, gpu, gdk, now, manual=True)
        if gpu.get('memory'):
            self.memory.append({'monotonic': now, **gpu['memory']})
            atomic_json(self.directory / 'memory-timeline.json', list(self.memory))
        # Require a user-armed loading interval AND a visible, foreground game
        # with live AppKit heartbeat, plus a stalled wait or pending GPU work.
        # An unchanged image, pause or a minimized/occluded window alone cannot trigger.
        fresh = 0 <= now - gpu.get('monotonic', -1e9) < 4
        pending = gpu.get('pending_count', 0) > 0
        main_threads = {row.get('native_thread_id') for row in gpu.get('threads', [])
                        if 'MINECRAFT MAIN' in row.get('name', '').upper()}
        waits = any(w.get('elapsed_ms', 0) >= threshold(self.env) and
                    (w.get('native_thread_id') in main_threads or 'MINECRAFT MAIN' in w.get('thread_name', '').upper())
                    for w in sync.get('waits', []))
        states = gpu.get('threads', [])
        quiet = (gpu.get('cpu_accounting_available') is True and gpu.get('cpu_busy_cores', 1) < 0.05 and
                 len(states) > 1 and sum(t.get('state_name') in ('waiting', 'uninterruptible') for t in states) / len(states) >= 0.95)
        age = gpu.get('last_present_age_ms', 0)
        candidate = (self.observed and fresh and gpu.get('foreground') is True and
                     gpu.get('visible') is True and gpu.get('appkit_age_ms', 1e9) < 3000 and
                     gpu.get('foreground_age_ms', threshold(self.env)) >= threshold(self.env) and
                     age >= threshold(self.env) and gpu.get('last_drawable_age_ms', age) >= threshold(self.env) and (pending or waits or quiet))
        self.context_history.append({'monotonic': now, 'foreground': gpu.get('foreground'),
            'visible': gpu.get('visible'), 'foreground_age_ms': gpu.get('foreground_age_ms'),
            'last_present_age_ms': age, 'pending_gpu': pending, 'main_wait_stalled': waits,
            'cpu_quiet': quiet, 'automatic_capture_eligible': bool(candidate),
            'observation_armed': self.observed is not None})
        if now - self.last_history_write >= 5:
            atomic_json(self.directory / 'sync-history.json', self.history_document())
            atomic_json(self.directory / 'observation-timeline.json', list(self.context_history))
            self.last_history_write = now
        if candidate and self.captures < MAX_CAPTURES and now - self.last_capture >= 60:
            self.capture(sync, gpu, gdk, now)
        if self.observed and now - self.observed['started'] >= 300:
            self.finish_observation(now, None)

    def finish_observation(self, now, recovered):
        item = self.observed
        self.runs.append({'world_test_id': item['world_test_id'], 'render_distance': item.get('render_distance'),
            'graphics_backend': self.env.get('BOM_GRAPHICS_BACKEND'), 'metal3_fallback': self.env.get('BOM_METAL3_FALLBACK'),
            'world_load_duration_ms': round((now - item['started']) * 1000),
            'freeze_detected': True if item.get('confirmed_at') is not None else (False if recovered else None), 'stall_candidates': item['captures'],
            'freeze_duration_ms': round((now-item['confirmed_at'])*1000) if recovered and item.get('confirmed_at') is not None else None, 'recovered': recovered,
            'outcome': ('recovered_after_reported_freeze' if item.get('confirmed_at') is not None else 'loaded_without_reported_freeze') if recovered else ('reported_frozen' if item.get('confirmed_at') is not None else 'incomplete'),
            'interpretation': 'Load/recovery and freeze confirmation are user-reported. Freeze duration starts at manual confirmation, not at an inferred onset.'})
        self.runs = self.runs[-32:]
        atomic_json(self.directory / 'test-runs.json', self.runs)
        self.observed = None

    def capture(self, sync, gpu, gdk, now, manual=False):
        if self.captures >= MAX_CAPTURES or now - self.last_capture < (10 if manual else 60) or self.child.poll() is not None:
            return
        self.captures += 1
        self.last_capture = now
        if self.observed:
            self.observed['captures'] += 1
        target = self.directory / f'freeze-{self.captures:02d}'
        target.mkdir(mode=0o700)
        print('World-loading stall candidate detected.' if not manual else 'Manual diagnostic capture started.', flush=True)
        print('Collecting Wine synchronization state…\nCapturing GPU command status…', flush=True)
        atomic_json(target / 'wine-sync.json', sync or {'unsupported': 'No Wine synchronization snapshot received.'})
        atomic_json(target / 'event-lifecycle.json', {
            'clock': sync.get('clock'), 'object_histories': sync.get('object_histories', []),
            'dropped': sync.get('object_history_dropped'),
            'interpretation': 'Pinned main-thread wait objects; creation/latest transition anchors plus bounded first/tail history. Client-observed operations only; server-internal signaling remains unobserved.'})
        atomic_json(target / 'gpu-events.json', gpu or {'unsupported': 'No Metal snapshot received.'})
        atomic_json(target / 'gdk-async.json', gdk or {'unsupported': 'No GDK async snapshot received.'})
        atomic_json(target / 'memory-timeline.json', list(self.memory))
        atomic_json(target / 'sync-history.json', self.history_document())
        atomic_json(target / 'wait-relationships.json', relationships(sync, gpu, gdk, self.sync_history))
        atomic_json(target / 'observation-timeline.json', list(self.context_history))
        atomic_json(target / 'summary.json', {'launch_id': self.session.name, 'attempt': self.env.get('BOM_LAUNCH_ATTEMPT'),
            'pid': self.pid, 'monotonic': now, 'manual': manual, 'classification': self.classify(gpu),
            'graphics_backend': self.env.get('BOM_GRAPHICS_BACKEND'), 'metal3_fallback': self.env.get('BOM_METAL3_FALLBACK'),
            'observation': self.observed, 'freeze_confirmed': True if self.observed and self.observed.get('confirmed_at') is not None else None, 'out_of_memory': 'not established',
            'memory_history_seconds': round(self.memory[-1]['monotonic'] - self.memory[0]['monotonic'], 3) if len(self.memory) > 1 else 0,
            'snapshot_age_ms': {key: round((now - value.get('monotonic', value.get('monotonic_estimate', now))) * 1000)
                                for key, value in (('wine', sync), ('gpu', gpu), ('gdk', gdk))}})
        try:
            log = Path(self.env['BOM_LAUNCH_LOG'])
            with log.open('rb') as stream:
                stream.seek(max(0, log.stat().st_size - 256 * 1024))
                lines = stream.read(256 * 1024).decode('utf-8', errors='replace').splitlines()
            recent = [line for line in lines if any(key in line for key in ('BOM_', ':err:', ':warn:seh:'))]
            (target / 'recent-runtime.log').write_text(sanitize('\n'.join(recent[-512:])))
        except OSError:
            pass
        print('Saving process stack sample…', flush=True)
        try:
            subprocess.run(['/usr/bin/sample', str(self.pid), '10' if manual else '5', '10', '-file', str(target / 'process-sample.txt')],
                           timeout=25 if manual else 20, capture_output=True, check=True)
            sample = target / 'process-sample.txt'
            sample.write_text(sanitize(sample.read_text(errors='replace')[:MAX_FILE]))
        except (OSError, subprocess.SubprocessError) as error:
            (target / 'process-sample.txt').write_text('Sampling unavailable: ' + type(error).__name__ + '\n')
        print('Diagnostic capture complete. Minecraft is still running.', flush=True)

    @staticmethod
    def classify(gpu):
        if not gpu:
            return 'GPU state unavailable'
        if gpu.get('cpu_gpu_waits', 0):
            return 'CPU waiting inside an observed Metal waitUntilCompleted call'
        if gpu.get('pending_count', 0) and gpu.get('last_complete_age_ms', 0) > 5000:
            return 'Observed GPU commands submitted without recent completion'
        if gpu.get('last_complete_age_ms', 1e9) < 3000:
            return 'GPU completing commands without recent presentation'
        return 'No recent observed GPU submissions/completions; inspect CPU waits'

    def run(self):
        atomic_json(self.session / 'active.json', {'pid': self.pid, 'attempt': self.directory.name})
        try:
            while not self.stop.wait(1) and self.child.poll() is None:
                try:
                    self.tick()
                except Exception as error:
                    print('Advanced diagnostic capture unavailable: ' + type(error).__name__, flush=True)
            if self.observed:
                self.finish_observation(time.monotonic(), None)
        finally:
            active = self.session / 'active.json'
            if read_json(active).get('pid') == self.pid:
                active.unlink(missing_ok=True)


@contextmanager
def supervise(child, env):
    if env.get('BOM_HANG_TRACE') != '1' or not env.get('BOM_DIAGNOSTICS_DIR'):
        yield
        return
    monitor = Monitor(child, env)
    thread = threading.Thread(target=monitor.run, name='Blockintosh hang capture', daemon=True)
    try:
        thread.start()
    except RuntimeError:
        print('Advanced diagnostic worker unavailable; Minecraft supervision continues normally.', flush=True)
        yield
        return
    try:
        yield
    finally:
        monitor.stop.set()
        # Sampling is bounded but does not hold up Xodus cleanup or exit status.
        thread.join(timeout=0.2)
