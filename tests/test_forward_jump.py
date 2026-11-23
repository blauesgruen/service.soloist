"""A forward playlist selection is one jump of serial, confirmed skip_next steps."""

import json

import test_native_queue as fixtures
from test_native_queue import entry, track
from queue_bridge import (JUMP_STEP_SECONDS, MAX_RESOLVE_WAIT, REQUEST_PROPERTY,
                          RESOLVE_TIMEOUT, SKIP_SETTLE_SECONDS, result_key)

UPCOMING = 'CMNOPQRSTU'


def snapshot(previous, upcoming):
    return {'type': 'queue_changed', 'previous': [entry(letter) for letter in previous],
            'upcoming': [entry(letter) for letter in upcoming]}


class ForwardJumpTests(fixtures.NativeQueueFixture):
    def setUp(self):
        super().setUp()
        self.event(snapshot('AJIHGFEDKL', UPCOMING))
        for _ in range(30):
            self.apply_posted()
            self.sync()
        self.assertEqual(12, self.playlist.size())
        self.assertEqual(1, self.playlist.position)

    def submit(self, position):
        self.playlist.position = position
        token = self.bridge._slot_token(self.playlist[position].getPath())
        self.operation += 1
        request = {'operation': format(self.operation, '032x'), 'entry': token,
                   'session': self.bridge.session,
                   'revision': self.bridge.entries[token]['revision']}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        self.bridge.poll_request()
        return request

    def response(self, request):
        raw = self.bridge.window.getProperty(result_key(request['operation']))
        return json.loads(raw) if raw else None

    def checked(self, event):
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(event)

    def step(self, current, previous, remaining):
        """Answer one fresh check, then confirm the next real Spotify title."""
        self.checked(snapshot(previous, remaining))
        self.confirm_track(remaining[0])
        self.now += SKIP_SETTLE_SECONDS
        self.bridge.poll_request(accept=False)

    def test_three_row_jump_sends_three_confirmed_skips_and_releases_target(self):
        request = self.submit(4)  # B -> C, M, N
        self.assertIsNotNone(self.bridge.jump)
        self.assertEqual(track('N')['uri'], self.bridge.jump['target'])
        self.assertFalse(self.busy_notifications)
        self.step('B', 'A', UPCOMING)
        self.assertIsNone(self.response(request))
        self.step('C', 'B', UPCOMING[1:])
        self.assertIsNone(self.response(request))
        self.checked(snapshot('C', UPCOMING[2:]))
        self.confirm_track('N')
        self.assertEqual(3, self.commands.count(('skip_next', {})))
        self.assertFalse(any(name == 'skip_prev' for name, _ in self.commands))
        self.assertEqual(track('N'), self.response(request)['item'])
        self.assertIsNone(self.bridge.jump)
        self.assertFalse(self.bridge.actions)
        self.assertFalse(self.notifications)

    def test_jump_aborts_before_any_skip_when_target_moved(self):
        request = self.submit(4)
        self.checked(snapshot('A', 'CMXNOPQRST'))  # N is now four ahead, not three.
        self.assertNotIn(('skip_next', {}), self.commands)
        self.assertTrue(self.notifications)
        self.assertEqual(track('B'), self.response(request)['item'])
        self.assertIsNone(self.bridge.jump)
        self.assertFalse(self.bridge.actions)

    def test_jump_aborts_mid_way_without_further_skips(self):
        request = self.submit(5)  # B -> C, M, N, O
        self.step('B', 'A', UPCOMING)
        self.checked(snapshot('B', 'MXNOP'))  # Phone inserted X: O moved.
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.assertTrue(self.notifications)
        self.assertIsNotNone(self.response(request))
        self.assertIsNone(self.bridge.jump)

    def test_unexpected_title_during_jump_stops_without_retry(self):
        self.submit(4)
        self.checked(snapshot('A', UPCOMING))
        self.confirm_track('Q')
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.assertTrue(self.notifications)
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(self.bridge.actions)
        self.assertIsNone(self.bridge.jump)

    def test_resolver_wait_grows_per_jump_step_within_bound(self):
        self.submit(11)  # Ten rows ahead: the longest possible jump.
        self.assertEqual(10, self.bridge.jump['steps'])
        expected = self.now + RESOLVE_TIMEOUT - 1.0 + 9 * JUMP_STEP_SECONDS
        self.assertAlmostEqual(expected, self.bridge.resolver_waiter['deadline'])
        self.assertLess(self.bridge.resolver_waiter['deadline'] - self.now, MAX_RESOLVE_WAIT)

    def test_single_next_selection_is_not_a_jump(self):
        self.submit(2)
        self.assertIsNone(self.bridge.jump)

    def test_rapid_presses_still_keep_one_followup(self):
        self.cached_start(2)
        self.cached_start(3)
        self.cached_start(4)
        self.assertIsNone(self.bridge.jump)
        self.assertEqual(['next'], list(self.bridge.actions))
        self.assertEqual([True], self.busy_notifications)

    def test_playlist_after_jump_drops_skipped_rows_like_spotify(self):
        request = self.submit(4)
        self.step('B', 'A', UPCOMING)
        self.step('C', 'B', UPCOMING[1:])
        self.checked(snapshot('C', UPCOMING[2:]))
        self.confirm_track('N')
        self.assertEqual(track('N'), self.response(request)['item'])
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.cached_start(4)
        self.cached_av()
        # Spotify history now starts with the last skipped title M.
        self.event(snapshot('MCBA', 'OPQRSTUVWX'))
        for _ in range(30):
            self.apply_posted()
            self.sync()
        titles = [self.playlist[index].music_info_tag.values['title']
                  for index in range(self.playlist.size())]
        self.assertEqual(1, self.playlist.position)
        self.assertEqual(['Track M', 'Track N'], titles[:2])
        self.assertEqual(['Track ' + letter for letter in 'OPQRSTUVWX'], titles[2:])
        for skipped in ('Track A', 'Track B', 'Track C'):
            self.assertNotIn(skipped, titles)
        self.assertFalse(any(method == 'Player.Open' for method, _ in self.rpcs))
