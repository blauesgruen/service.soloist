"""Playlist selection while Kodi is stopped and Soloist is paused (0.3.68)."""

import test_forward_jump as forward
from test_forward_jump import UPCOMING, snapshot
from test_native_queue import track
from queue_bridge import PREFIX


class StoppedSelectionTests(forward.ForwardJumpTests):
    # Reuse the 12-row fixture and helpers, but not the forward-jump tests.
    def setUp(self):
        super().setUp()
        self.adopted = []
        self.bridge.adopt_stream = lambda: self.adopted.append(True)
        self.state['owned'] = False
        self.state['av_ready'] = False
        self.state['playback']['status'] = 'paused'
        self.bridge.cancel('Kodi-Stopp')

    def stopped_checked(self, queue=None):
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue or snapshot('A', UPCOMING))
        self.poll()

    def test_forward_row_skips_while_paused_then_plays_and_adopts(self):
        request = self.submit(4)  # B -> C, M, N
        self.assertEqual([('get_state', {}), ('get_queue', {'limit': 10})],
                         [c for c in self.commands if c[0].startswith('get_')][:2])
        self.stopped_checked()
        self.assertNotIn(('pause', {}), self.commands)
        for letter in 'CM':
            self.moved_to(letter)
            self.poll()
        self.assertIsNone(self.response(request))
        self.moved_to('N')
        self.assertIn(('play', {}), self.commands)
        self.assertFalse(self.adopted)
        self.status('playing')
        self.assertEqual([True], self.adopted)
        self.assertEqual(track('N'), self.response(request)['item'])
        self.assertEqual(3, self.skips())
        self.assertFalse(any(method == 'Player.Open' for method, _ in self.rpcs))

    def test_current_row_only_resumes(self):
        request = self.submit(1)
        self.stopped_checked()
        self.assertEqual(0, self.skips())
        self.assertIn(('play', {}), self.commands)
        self.status('playing')
        self.assertEqual(track('B'), self.response(request)['item'])
        self.assertEqual([True], self.adopted)

    def test_previous_row_rewinds_then_skips_back(self):
        request = self.submit(0)
        self.stopped_checked()
        self.assertIn(('seek', {'position_ms': 0}), self.commands)
        self.assertNotIn(('skip_prev', {}), self.commands)
        self.event({'type': 'position_sync', 'position': {
            'position_ms': 0, 'speed': 0, 'timestamp_ms': (1000 + self.now - 100) * 1000}})
        self.assertEqual(1, self.commands.count(('skip_prev', {})))
        self.moved_to('A')
        self.assertIn(('play', {}), self.commands)
        self.status('playing')
        self.assertEqual(track('A'), self.response(request)['item'])

    def test_failure_revokes_rows_to_stop_kodi_cascade(self):
        request = self.submit(4)
        self.stopped_checked(snapshot('A', 'CMXNOPQRST'))  # Target moved.
        self.assertEqual(0, self.skips())
        self.assertFalse(self.response(request)['ok'])
        self.assertTrue(self.notifications)
        self.assertFalse(self.adopted)
        self.assertTrue(all(not self.bridge.window.getProperty(PREFIX + token)
                            for token in self.bridge.entries))
        self.assertNotIn(('play', {}), self.commands)

    def test_soloist_playing_elsewhere_is_rejected(self):
        self.state['playback']['is_active'] = False
        request = self.submit(4)
        self.assertFalse(self.response(request)['ok'])
        self.assertIsNone(self.bridge.jump)


# The inherited forward-jump tests assume a playing, owned source.
for _name in [n for n in dir(forward.ForwardJumpTests) if n.startswith('test_')]:
    if _name not in StoppedSelectionTests.__dict__:
        setattr(StoppedSelectionTests, _name, None)


class ServiceAdoptionTests(forward.ForwardJumpTests):
    def test_adoption_enables_audio_and_owns_without_player_open(self):
        import service
        calls = []
        audio = type('A', (), {'set_playback_enabled': lambda self, v: calls.append(v)})()
        state = {'paused_stream_detached': True, 'pause_stop_expected': True,
                 'manual_stop': True, 'owned': False, 'debug_log': lambda m: None}
        with fixtures_patch('service._open_soloist_stream') as opened:
            service._adopt_playlist_stream(audio, state)
            opened.assert_not_called()
        self.assertEqual([True], calls)
        self.assertTrue(state['owned'])
        self.assertFalse(state['manual_stop'])
        self.assertFalse(state['paused_stream_detached'])

    def test_detached_resume_waits_while_bridge_is_busy(self):
        import service
        self.state.update(paused_stream_detached=True, pause_stop_confirmed=True,
                          manual_stop=False, owned=False)
        self.state['playback'] = {'status': 'playing', 'is_active': True, 'item': track('B')}
        self.state['player'] = type('P', (), {'isPlaying': lambda self: False})()
        self.bridge.jump = {'stopped': True, 'phase': 'resuming'}
        with fixtures_patch('service._open_soloist_stream') as opened:
            service._resume_detached_stream(object(), self.state)
            opened.assert_not_called()


def fixtures_patch(target):
    from unittest.mock import patch
    return patch(target)


for _name in [n for n in dir(forward.ForwardJumpTests) if n.startswith('test_')]:
    if _name not in ServiceAdoptionTests.__dict__:
        setattr(ServiceAdoptionTests, _name, None)
