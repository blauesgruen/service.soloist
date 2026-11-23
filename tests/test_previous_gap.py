"""Diagnose why Kodi's playlist has no past row, without leaking titles or URIs."""

import test_native_queue as fixtures
from test_native_queue import entry, track
from queue_bridge import previous_gap_reason

CURRENT = track('B')['uri']


def queue(previous, upcoming='CD'):
    return {'type': 'queue_changed', 'previous': [entry(x) for x in previous],
            'upcoming': [entry(x) for x in upcoming]}


class PreviousGapReasonTests(fixtures.NativeQueueFixture):
    def test_reasons_name_the_failing_check(self):
        self.assertIn('erlaubt skip_prev nicht',
                      previous_gap_reason(queue('A'), CURRENT, {'skip_prev': False}))
        self.assertIn('keine vorherigen', previous_gap_reason(queue(''), CURRENT, {}))
        self.assertIn('keine Queue-Antwort', previous_gap_reason(None, CURRENT, None))
        self.assertIn('aktuelle Titel', previous_gap_reason(queue('B'), CURRENT, None))
        self.assertIn('mehrdeutig', previous_gap_reason(queue('A', 'CA'), CURRENT, None))
        untitled = queue('A')
        untitled['previous'][0]['item'] = {'uri': track('A')['uri']}
        self.assertIn('ohne Titel', previous_gap_reason(untitled, CURRENT, None))
        no_uri = queue('A')
        no_uri['previous'][0] = {'uid': 'x', 'source': 'context', 'item': {}}
        self.assertIn('ohne Track', previous_gap_reason(no_uri, CURRENT, None))

    def test_reason_contains_no_title_or_uri(self):
        reason = previous_gap_reason(queue('A', 'CA'), CURRENT, None)
        self.assertNotIn('Track', reason)
        self.assertNotIn('spotify:', reason)
        self.assertNotIn('entry-', reason)

    def test_sync_logs_the_gap_once_per_snapshot(self):
        self.event(queue(''))
        for _ in range(6):
            self.apply_posted()
            self.sync()
        gaps = [m for m in self.messages if 'kein vorheriger Eintrag' in m]
        self.assertEqual(1, len(gaps))
        self.assertIn('keine vorherigen', gaps[0])
