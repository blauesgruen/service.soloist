"""A forward playlist jump: verify once, pause, skip row by row, resume."""

import json

import test_native_queue as fixtures
from test_native_queue import entry, track
from queue_bridge import (FAST_LOOP_SECONDS, JUMP_STEP_SECONDS, MAX_RESOLVE_WAIT,
                          REQUEST_PROPERTY, RESOLVE_TIMEOUT, SLOW_LOOP_SECONDS, result_key)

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

    def checked(self, event=None):
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(event or snapshot('A', UPCOMING))

    def status(self, value):
        self.event({'type': 'playback_changed', 'status': value})

    def moved_to(self, letter):
        self.event({'type': 'track_changed', 'item': track(letter)})

    def skips(self):
        return self.commands.count(('skip_next', {}))

    def poll(self):
        # The service polls between every event batch (0.3.64 device failure:
        # a poll while Soloist was paused rejected the waiting resolver).
        self.now += 0.05
        self.bridge.poll_request()

    def test_three_row_jump_pauses_skips_resumes_and_releases_target(self):
        request = self.submit(4)  # B -> C, M, N
        self.assertEqual([('get_state', {}), ('get_queue', {'limit': 10})], self.commands)
        self.checked()
        self.poll()
        self.assertIn(('pause', {}), self.commands)
        self.assertEqual(0, self.skips())
        self.status('paused')
        self.poll()
        self.assertIsNone(self.response(request))
        self.assertEqual(1, self.skips())
        self.moved_to('C')
        self.poll()
        self.assertIsNone(self.response(request))
        self.assertEqual(2, self.skips())
        self.moved_to('M')
        self.poll()
        self.assertEqual(3, self.skips())
        self.assertNotIn(('play', {}), self.commands)
        self.moved_to('N')
        self.assertEqual(3, self.skips())
        self.assertIn(('play', {}), self.commands)
        self.poll()
        self.assertIsNone(self.response(request))
        self.status('playing')
        self.assertEqual(track('N'), self.response(request)['item'])
        self.assertIsNone(self.bridge.jump)
        self.assertFalse(self.notifications)
        self.assertFalse(any(name == 'skip_prev' for name, _ in self.commands))

    def test_no_pause_handling_reaches_the_service_during_a_jump(self):
        self.submit(4)
        self.checked()
        self.assertTrue(self.event({'type': 'playback_changed', 'status': 'paused'}))
        self.assertTrue(self.event({'type': 'track_changed', 'item': track('C')}))

    def test_jump_aborts_before_pause_when_target_moved(self):
        request = self.submit(4)
        self.checked(snapshot('A', 'CMXNOPQRST'))  # N is now four ahead, not three.
        self.assertNotIn(('pause', {}), self.commands)
        self.assertEqual(0, self.skips())
        self.assertTrue(self.notifications)
        self.assertEqual(track('B'), self.response(request)['item'])
        self.assertIsNone(self.bridge.jump)

    def test_unexpected_title_mid_jump_resumes_and_answers_actual_title(self):
        request = self.submit(5)  # B -> C, M, N, O
        self.checked()
        self.status('paused')
        self.moved_to('C')
        self.moved_to('Q')  # Phone changed the queue: not the expected M.
        self.assertEqual(2, self.skips())
        self.assertEqual(1, self.commands.count(('play', {})))
        self.assertTrue(self.notifications)
        self.assertEqual(track('Q'), self.response(request)['item'])
        self.assertIsNone(self.bridge.jump)

    def test_pause_timeout_resumes_and_does_not_skip(self):
        request = self.submit(4)
        self.checked()
        self.now += 7.1
        self.bridge.poll_request(accept=False)
        self.assertEqual(0, self.skips())
        self.assertEqual(1, self.commands.count(('play', {})))
        self.assertIsNotNone(self.response(request))
        self.assertIsNone(self.bridge.jump)

    def test_soloist_resuming_by_itself_after_last_skip_needs_no_play(self):
        request = self.submit(3)
        self.checked()
        self.status('paused')
        self.moved_to('C')
        self.status('playing')  # Soloist resumed on its own after a skip.
        self.moved_to('M')
        self.assertNotIn(('play', {}), self.commands)
        self.assertEqual(track('M'), self.response(request)['item'])

    def test_resolver_wait_grows_per_jump_row_within_bound(self):
        self.submit(11)  # Ten rows ahead: the longest possible jump.
        self.assertEqual(10, self.bridge.jump['steps'])
        expected = self.now + RESOLVE_TIMEOUT - 1.0 + 9 * JUMP_STEP_SECONDS
        self.assertAlmostEqual(expected, self.bridge.resolver_waiter['deadline'])
        self.assertLess(self.bridge.resolver_waiter['deadline'] - self.now, MAX_RESOLVE_WAIT)

    def test_loop_polls_fast_only_during_a_jump(self):
        self.assertEqual(SLOW_LOOP_SECONDS, self.bridge.loop_interval())
        self.submit(4)
        self.assertEqual(FAST_LOOP_SECONDS, self.bridge.loop_interval())

    def test_single_next_selection_is_not_a_jump(self):
        self.submit(2)
        self.assertIsNone(self.bridge.jump)
        self.assertNotIn(('pause', {}), self.commands)

    def test_rapid_presses_still_keep_one_followup(self):
        self.cached_start(2)
        self.cached_start(3)
        self.cached_start(4)
        self.assertIsNone(self.bridge.jump)
        self.assertEqual(['next'], list(self.bridge.actions))
        self.assertEqual([True], self.busy_notifications)

    def test_playlist_after_jump_drops_skipped_rows_like_spotify(self):
        request = self.submit(4)
        self.checked()
        self.status('paused')
        for letter in 'CMN':
            self.moved_to(letter)
        self.status('playing')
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

    def test_kodi_stop_during_jump_does_not_resume_spotify(self):
        self.submit(4)
        self.checked()
        self.status('paused')
        self.bridge.callback('cancel', 'Kodi-Stopp')
        self.bridge.poll_request(accept=False)
        self.assertNotIn(('play', {}), self.commands)
        self.assertIsNone(self.bridge.jump)
