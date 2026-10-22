"""Relationships established by IDs/handles; inactivity is never a dependency."""
from collections import Counter


def relationships(sync, gpu, gdk, history=()):
    waits = sync.get('waits', [])
    threads = {row['native_thread_id']: row for row in sync.get('threads', []) if row.get('native_thread_id')}
    for wait in waits:
        if wait.get('native_thread_id') is not None:
            threads.setdefault(wait['native_thread_id'], wait)
    mains = [row for row in gpu.get('threads', []) if 'MINECRAFT MAIN' in row.get('name', '').upper()]
    operations = gdk.get('operations', [])
    events = {event['seq']: event for event in [*history, *sync.get('events', [])] if 'seq' in event}
    main_rows, edges, wait_details = [], [], []
    main_ids = {row['native_thread_id'] for row in mains if row.get('native_thread_id') is not None}
    last_gpu_completion = (gpu['monotonic'] - gpu['last_complete_age_ms'] / 1000
                           if 'monotonic' in gpu and 'last_complete_age_ms' in gpu else None)
    for main in mains:
        native = main.get('native_thread_id')
        thread = threads.get(native, {})
        observed = [wait for wait in waits if native is not None and wait.get('native_thread_id') == native]
        main_rows.append({'native_thread_id': native, 'wine_thread_id': thread.get('thread_id'),
                          'mapping': 'observed' if thread else 'unavailable in this capture',
                          'wait_ids': [wait.get('id') for wait in observed],
                          'last_observed_api': thread.get('last_observed_api'),
                          'wait_coverage': 'tracked' if observed else 'no tracked wait; do not infer the syscall'})
    for wait in waits:
        start = wait.get('start_monotonic', wait.get('wait_started_monotonic'))
        wait_details.append({'wait_id': wait.get('id'), 'wine_thread_id': wait.get('thread_id'),
            'native_thread_id': wait.get('native_thread_id'), 'is_minecraft_main': wait.get('native_thread_id') in main_ids,
            'api': wait.get('api'), 'syscall_name': wait.get('syscall_name'), 'syscall_id': wait.get('syscall_id'),
            'timeout_100ns': wait.get('timeout_100ns'), 'infinite': wait.get('infinite'),
            'caller_modules': sorted({caller['module'] for caller in wait.get('stack_callers', []) if 'module' in caller}),
            'begin_after_last_gpu_completion_ms': round((start-last_gpu_completion)*1000, 3) if start is not None and last_gpu_completion is not None else None})
        for handle in wait.get('handles', []):
            # Address waits use pointer-shaped values, not Windows object handles.
            if wait.get('api') == 'NtWaitForAlertByThreadId':
                continue
            value = handle.get('handle', '').lower()
            if value in ('', '0x0'):
                continue
            for operation in operations:
                if operation.get('phase') == 4 and operation.get('wait_handle', '').lower() == value:
                    edges.append({'wait_id': wait.get('id'), 'wine_thread_id': wait.get('thread_id'),
                                  'handle': value, 'gdk_request_id': operation.get('request_id'),
                                  'queue': operation.get('queue'), 'relationship': 'same process-local handle value',
                                  'limitation': 'registration liveness, aliases and handle reuse remain unproven'})
            generation = handle.get('generation')
            matching = [event for event in events.values() if event.get('op') in (2, 4) and
                        event.get('handle', '').lower() == value and
                        (not generation or not event.get('generation') or event['generation'] == generation)]
            if matching:
                last = max(matching, key=lambda event: event.get('monotonic', 0))
                edges.append({'wait_id': wait.get('id'), 'handle': value,
                              'signal_thread_id': last.get('thread_id'), 'signal_event_seq': last.get('seq'),
                              'signal_monotonic': last.get('monotonic'),
                              'relationship': 'observed signal/release of matching handle',
                              'generation_verified': bool(generation and last.get('generation') == generation)})
    delivery = Counter()
    lifecycle = []
    for history_row in sync.get('object_histories', []):
        object_id = history_row.get('object_id')
        # Distinct numeric handles may be aliases; only explicit object identity
        # joins from observed duplication establish that relationship here.
        pinned = {e['seq']: e for e in history_row.get('pre_wait_anchors_and_recent_events', []) + history_row.get('events', [])
                  if 'seq' in e and object_id and e.get('object_id') == object_id}
        io = [e for e in pinned.values() if e.get('op') == 11 and e.get('monotonic', 0) <= history_row.get('wait_started_monotonic', 0)]
        latest_io = max(io, key=lambda e: e['seq']) if io else None
        lifecycle.append({'wait_id': history_row.get('wait_id'), 'object_id': object_id,
            'handle_at_wait': history_row.get('handle'), 'generation_at_wait': history_row.get('generation_at_wait'),
            'observed_client_signals': [e for e in pinned.values() if e.get('op') in (2, 4)],
            'io_association': latest_io,
            'expected_completion_path': ('Wine AFD send completion; server async_set_result -> set_event (source-derived expectation, not an observed signal)'
                if latest_io and latest_io.get('detail') == 0x120338 and latest_io.get('ntstatus') == 0x103 else 'unresolved'),
            'middle_events_overwritten': history_row.get('middle_events_overwritten'),
            'pre_wait_recent_overwritten': history_row.get('pre_wait_recent_overwritten'),
            'coverage': history_row.get('coverage')})
    for operation in operations:
        if operation.get('callback_returned'):
            delivery['callback_returned'] += 1
        elif operation.get('callback_entered'):
            delivery['callback_entered_not_returned'] += 1
        elif operation.get('callback_expected') == 0:
            delivery['no_callback_requested'] += 1
        elif operation.get('callback_instrumented') and operation.get('callback_expected') == 1:
            delivery['callback_not_yet_observed'] += 1
        else:
            delivery['callback_delivery_unverified'] += 1
    return {'main_threads': main_rows, 'waits': wait_details, 'edges': edges, 'event_lifecycle': lifecycle, 'gdk_callback_delivery': dict(delivery),
            'limitations': ['Matching inactivity is not a dependency.',
                           'An async operation initiated by a waiting thread need not be what it is waiting for.',
                           'Private GameInput/GDK dependencies are unknown unless captured handles or calls establish them.']}
