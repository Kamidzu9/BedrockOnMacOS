import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from launcher_wait_graph import relationships


class RelationshipTests(unittest.TestCase):
    def test_pinned_alias_signal_and_pending_afd_are_distinct_from_reused_handle(self):
        row = {'wait_id': 30, 'object_id': 9, 'handle': '0x47c', 'generation_at_wait': 10,
               'wait_started_monotonic': 5, 'pre_wait_anchors_and_recent_events': [
                   {'seq': 1, 'op': 11, 'object_id': 9, 'monotonic': 4, 'detail': 0x120338, 'ntstatus': 0x103}],
               'events': [{'seq': 2, 'op': 2, 'object_id': 9, 'handle': '0x480', 'generation': 11, 'thread_id': 548},
                          {'seq': 3, 'op': 2, 'object_id': 12, 'handle': '0x47c', 'generation': 12}]}
        result = relationships({'object_histories': [row]}, {}, {})['event_lifecycle'][0]
        self.assertEqual(len(result['observed_client_signals']), 1)
        self.assertEqual(result['observed_client_signals'][0]['handle'], '0x480')
        self.assertIn('not an observed signal', result['expected_completion_path'])
        self.assertEqual(result['generation_at_wait'], 10)

    def test_unavailable_native_ids_do_not_join_unrelated_threads(self):
        graph = relationships({'waits': [{'id': 9, 'thread_id': 44}]},
                              {'threads': [{'name': 'MINECRAFT MAIN THREAD'}]}, {})
        self.assertIsNone(graph['main_threads'][0]['wine_thread_id'])
        self.assertEqual(graph['main_threads'][0]['wait_ids'], [])

    def test_thread_registry_maps_main_even_without_tracked_wait(self):
        graph = relationships({'threads': [{'native_thread_id': 735392, 'thread_id': 36,
                                           'last_observed_api': 'NtDelayExecution'}]},
                              {'threads': [{'native_thread_id': 735392, 'name': 'MINECRAFT MAIN THREAD'}]}, {})
        self.assertEqual(graph['main_threads'][0]['wine_thread_id'], 36)
        self.assertEqual(graph['main_threads'][0]['wait_ids'], [])
        self.assertIn('do not infer', graph['main_threads'][0]['wait_coverage'])

    def test_inactivity_and_common_initiating_thread_do_not_create_dependencies(self):
        graph = relationships({'waits': [{'id': 1, 'thread_id': 36, 'handles': [{'handle': '0x34'}]}]}, {},
                              {'operations': [{'request_id': 1, 'thread_id': 36, 'phase': 2, 'wait_handle': '0x38'}]})
        self.assertEqual(graph['edges'], [])
        self.assertEqual(graph['gdk_callback_delivery'], {'callback_delivery_unverified': 1})

    def test_handle_reuse_and_address_wait_are_not_mistaken_for_signals(self):
        sync = {'waits': [{'id': 1, 'api': 'NtWaitForSingleObject', 'handles': [{'handle': '0x34', 'generation': 2}]},
                          {'id': 2, 'api': 'NtWaitForAlertByThreadId', 'handles': [{'handle': '0x38'}]}],
                'events': [{'seq': 1, 'op': 2, 'handle': '0x34', 'generation': 1}]}
        graph = relationships(sync, {}, {'operations': [{'request_id': 9, 'phase': 4, 'wait_handle': '0x38'}]})
        self.assertEqual(graph['edges'], [])

    def test_callback_status_delivery_and_absence_are_distinct(self):
        ops = [{'phase': 2, 'callback_expected': 0},
               {'phase': 2, 'callback_expected': 1, 'callback_instrumented': True},
               {'phase': 1, 'callback_entered': True},
               {'phase': 3, 'callback_returned': True}]
        counts = relationships({}, {}, {'operations': ops})['gdk_callback_delivery']
        self.assertEqual(counts, {'no_callback_requested': 1, 'callback_not_yet_observed': 1,
                                  'callback_entered_not_returned': 1, 'callback_returned': 1})
