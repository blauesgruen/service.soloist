"""A resolver may open replacement media only after real Soloist confirmation."""

import json
from unittest.mock import patch

import test_native_queue as fixtures
from test_native_queue import entry, queue_event, track
from queue_bridge import REQUEST_PROPERTY, result_key, SKIP_SETTLE_SECONDS


class TransitionOrderTests(fixtures.NativeQueueFixture):
    def submit(self, position):
        self.playlist.position = position
        path = self.playlist[position].getPath()
        token = self.bridge._slot_token(path)
        self.operation += 1
        request = {'operation': format(self.operation, '032x'), 'entry': token,
                   'session': self.bridge.session, 'revision': self.bridge.entries[token]['revision']}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        self.bridge.poll_request()
        return request

    def checks(self, snapshot=None):
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(snapshot or queue_event())

    def confirm(self, letter):
        self.event({'type': 'track_changed', 'item': track(letter)})
        self.event({'type': 'playback_changed', 'status': 'playing'})

    def response(self, request):
        raw = self.bridge.window.getProperty(result_key(request['operation']))
        return json.loads(raw) if raw else None

    def test_fresh_checks_start_before_resolver_release_or_gui_read(self):
        self.install_neighbors()
        with patch.object(self.bridge, '_rpc', side_effect=AssertionError('GUI while resolver waits')), \
                patch('queue_bridge.xbmc.PlayList', side_effect=AssertionError('GUI while resolver waits')):
            request = self.submit(2)
            self.assertIsNone(self.response(request))
            self.assertEqual([('get_state', {}), ('get_queue', {'limit': 10})], self.commands)
            self.checks()
            self.assertEqual(1, self.commands.count(('skip_next', {})))
            self.assertIsNone(self.response(request))
            self.event({'type': 'track_changed', 'item': track('C')})
            self.assertIsNone(self.response(request))
            self.event({'type': 'playback_changed', 'status': 'buffering'})
            self.assertIsNone(self.response(request))
            self.event({'type': 'playback_changed', 'status': 'playing'})
            self.assertEqual(track('C'), self.response(request)['item'])
            self.assertEqual(self.source, self.response(request)['url'])
        self.assertFalse(any(method == 'Player.Open' for method, _ in self.rpcs))

    def test_old_av_cannot_release_media_while_target_is_pending(self):
        self.install_neighbors()
        request = self.submit(2)
        self.checks()
        self.state['av_ready'] = True
        self.bridge.callback('av_started', self.source)
        self.bridge.poll_request(accept=False)
        self.assertIsNone(self.response(request))
        self.assertEqual('waiting', self.bridge.pending['phase'])
        self.confirm('C')
        self.assertEqual(track('C'), self.response(request)['item'])

    def test_confirmed_previous_restart_continues_to_previous_title(self):
        self.install_neighbors()
        request = self.submit(0)
        self.checks()
        self.assertIsNone(self.response(request))
        self.event({'type': 'position_sync', 'position': {
            'position_ms': 0, 'speed': 1.0, 'timestamp_ms': 1000000 + (self.now - 100) * 1000}})
        self.assertIsNone(self.response(request))
        self.assertEqual(2, self.commands.count(('skip_prev', {})))
        self.confirm('A')
        self.assertEqual(track('A'), self.response(request)['item'])

    def test_one_followup_and_short_settle_are_enforced(self):
        self.event({'type': 'queue_changed', 'previous': [entry('A')],
                    'upcoming': [entry(x) for x in 'CDEF']})
        for _ in range(15):
            self.apply_posted()
            self.sync()
        busy = []
        self.bridge.notify_busy = lambda: busy.append(True)
        self.cached_start(2)
        self.cached_start(3)
        self.cached_start(4)
        self.assertEqual(['next'], list(self.bridge.actions))
        self.assertEqual([True], busy)
        self.checks()
        self.confirm('C')
        self.assertIsNone(self.bridge.pending)
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)
        self.now += SKIP_SETTLE_SECONDS
        self.bridge.poll_request()
        self.assertEqual('checking', self.bridge.pending['phase'])
        self.checks(queue_event(previous='B', upcoming='D'))
        self.confirm('D')
        self.assertEqual(2, self.commands.count(('skip_next', {})))
        self.assertFalse(self.bridge.actions)

    def test_missing_status_blocks_additional_skips_until_fresh_snapshot(self):
        self.install_neighbors()
        request = self.submit(2)
        self.now += 7.1
        self.bridge.poll_request()
        self.assertIsNotNone(self.bridge.controls_blocked_at)
        self.assertTrue(self.notifications)
        self.assertEqual(track('B'), self.response(request)['item'])
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.cached_start(1)
        self.assertFalse(any(name.startswith('skip_') for name, _ in self.commands))
        self.event(dict(self.state['playback'], type='playback_state'))
        self.assertIsNone(self.bridge.controls_blocked_at)

    def test_cancelled_resolver_cannot_send_late_skip(self):
        self.install_neighbors()
        self.submit(2)
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.bridge.poll_request()
        self.checks()
        self.assertIsNone(self.bridge.pending)
        self.assertNotIn(('skip_next', {}), self.commands)

    def test_unexpected_unconfirmed_track_is_not_advertised_as_success(self):
        self.install_neighbors()
        request = self.submit(2)
        self.checks()
        self.event({'type': 'track_changed', 'item': track('D')})
        result = self.response(request)
        self.assertEqual(track('B'), result['item'])
        self.assertNotEqual(track('C'), result['item'])
        self.assertNotEqual(track('D'), result['item'])
        self.assertTrue(self.notifications)
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(self.bridge.actions)
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_blocked_user_retries_probe_status_bounded_without_skip(self):
        self.install_neighbors()
        self.submit(2)
        self.now += 7.1
        self.bridge.poll_request()
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        initial = self.commands.count(('get_state', {}))
        for _ in range(6):
            self.now += 5.0
            self.bridge._select(self.bridge.current_path)
        self.assertEqual(initial + 2, self.commands.count(('get_state', {})))
        self.assertFalse(any(name.startswith('skip_') for name, _ in self.commands))
