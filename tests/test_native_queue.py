"""Native neighbour navigation, with deliberately deferred Kodi playlist writes."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests' / 'stubs'))
sys.path.insert(0, str(ROOT / 'service.soloist.native'))

import xbmcgui
from audio import playback_snapshot
from queue_bridge import PREFIX, REQUEST_PROPERTY, SoloistQueueBridge, neighbor, result_key
from soloist_websocket import SoloistWebSocket
from stream import _queue_data


def track(letter):
    return {'uri': 'spotify:track:' + letter * 22, 'decorations': {
        'identity': {'name': 'Track ' + letter},
    }}


def entry(letter):
    return {'uid': 'entry-' + letter, 'source': 'context', 'item': track(letter)}


def queue_event(previous='A', upcoming='C'):
    return {'type': 'queue_changed', 'previous': [entry(previous)], 'upcoming': [entry(upcoming)]}


class FakePlaylist:
    def __init__(self, path):
        self.items = [xbmcgui.ListItem(path=path)]
        self.position = 0

    def __getitem__(self, index):
        return self.items[index]

    def size(self):
        return len(self.items)

    def getposition(self):
        return self.position


class NativeQueueTests(unittest.TestCase):
    def setUp(self):
        xbmcgui.window_properties.clear()
        self.source = 'tcp://127.0.0.1:40000?timeout=5000000'
        self.path = 'plugin://service.soloist.native/?request=' + 'a' * 32
        self.state = {'owned': True, 'av_ready': True, 'playback_url': self.source,
                      'metadata_item_path': self.path,
                      'playback': {'status': 'playing', 'is_active': True, 'item': track('B'),
                                   'position': {'position_ms': 12000, 'speed': 1.0}},
                      'player': SimpleNamespace(isPlaying=lambda: True,
                                                getPlayingFile=lambda: self.source)}
        self.commands = []
        self.connected = True
        self.generation = (1, 0)
        websocket = SimpleNamespace(
            send_command=self.send_command, is_connected=lambda: self.connected,
            control_generation=lambda: self.generation)
        self.messages, self.notifications, self.rpcs, self.posted = [], [], [], []
        self.bridge = SoloistQueueBridge(websocket, self.state, self.messages.append,
                                        lambda: self.notifications.append(True), lambda item: {})
        self.bridge.current_path = self.path
        self.playlist = FakePlaylist(self.path)
        self.now = 100.0
        self.clock = patch('queue_bridge.time.monotonic', side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.native_playlist = patch('queue_bridge.xbmc.PlayList', create=True,
                                     return_value=self.playlist)
        self.native_playlist.start()
        self.addCleanup(self.native_playlist.stop)
        self.native_id = patch('queue_bridge.xbmc.PLAYLIST_MUSIC', 0, create=True)
        self.native_id.start()
        self.addCleanup(self.native_id.stop)
        self.bridge._rpc = self.rpc

    def send_command(self, command, **fields):
        self.commands.append((command, fields))
        return self.connected

    def rpc(self, method, **params):
        self.rpcs.append((method, params))
        if method == 'Player.GetActivePlayers':
            return [{'playerid': 0, 'type': 'audio'}]
        if method == 'Player.GetProperties':
            return {'playlistid': 0, 'position': self.playlist.position,
                    'shuffled': False, 'repeat': 'off'}
        if method in ('Playlist.Insert', 'Playlist.Remove'):
            self.posted.append((method, params))
            return 'ACK'  # Crucially, this does not mutate the playlist yet.
        self.fail('Unexpected Kodi operation: ' + method)

    def apply_posted(self):
        for method, params in self.posted:
            position = params['position']
            if method == 'Playlist.Insert':
                self.playlist.items.insert(position, xbmcgui.ListItem(path=params['item']['file']))
                if self.playlist.position >= position:
                    self.playlist.position += 1
            else:
                self.assertNotEqual(position, self.playlist.position)
                self.playlist.items.pop(position)
                if self.playlist.position >= position:
                    self.playlist.position -= 1
        self.posted.clear()

    def sync(self):
        self.now += 0.6
        self.bridge.sync()

    def event(self, event):
        self.state['playback'] = playback_snapshot(event, self.state['playback'])
        return self.bridge.handle_event(event)

    def install_neighbors(self):
        self.event(queue_event())
        for _ in range(5):
            self.apply_posted()
            self.sync()
        self.assertEqual(3, self.playlist.size())
        self.assertEqual(1, self.playlist.position)
        self.assertTrue(all(item.properties.get('inputstream-player') == 'videodefaultplayer'
                            for item in self.playlist.items))

    def request_neighbor(self, direction='next'):
        self.install_neighbors()
        token, target = next((key, value) for key, value in self.bridge.entries.items()
                             if value['direction'] == direction)
        self.playlist.position = 2 if direction == 'next' else 0
        request = {'operation': 'd' * 32, 'entry': token, 'session': self.bridge.session}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        self.bridge.poll_request()
        return request, target

    def request_next(self):
        return self.request_neighbor()

    def check_and_skip(self):
        request, target = self.request_next()
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        return request, target

    def test_playlist_ack_must_be_observed_before_following_write(self):
        self.event(queue_event())
        self.sync()
        self.assertEqual(1, self.playlist.size())
        self.assertEqual([self.path], self.bridge.paths)
        self.assertIsNotNone(self.bridge.mutation)
        self.sync()
        self.assertEqual(1, len(self.posted))
        self.apply_posted()
        self.sync()
        self.assertEqual(2, self.playlist.size())
        self.assertEqual(1, self.playlist.position)

    def test_native_skip_waits_for_actual_target_and_preserves_audio_source(self):
        request, target = self.check_and_skip()
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.assertEqual('', self.bridge.window.getProperty(result_key(request['operation'])))
        rpc_count = len(self.rpcs)
        self.event({'type': 'track_changed', 'item': track('C')})
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertTrue(result['ok'])
        self.assertEqual(track('C'), result['item'])
        self.assertEqual(self.source, result['url'])
        self.assertEqual(target['path'], self.state['metadata_item_path'])
        self.assertEqual(rpc_count, len(self.rpcs))
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.bridge.poll_request()
        self.assertEqual('opening', self.bridge.pending['phase'])
        self.state['av_ready'] = True
        self.bridge.callback('av_started', self.source)
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)

    def test_changed_queue_is_rejected_without_a_skip(self):
        request, _ = self.request_next()
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event(upcoming='D'))
        self.assertNotIn(('skip_next', {}), self.commands)
        self.assertFalse(json.loads(self.bridge.window.getProperty(
            result_key(request['operation'])))['ok'])

    def test_previous_restart_resolves_actual_current_title(self):
        request, _ = self.request_neighbor('previous')
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.assertEqual(1, self.commands.count(('skip_prev', {})))
        self.event({'type': 'position_sync', 'position': {'position_ms': 100, 'speed': 1.0}})
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertEqual(track('B'), result['item'])
        self.assertEqual('opening', self.bridge.pending['phase'])

    def test_pending_resolver_never_reads_gui_playlist_or_calls_rpc(self):
        self.request_next()
        count = len(self.rpcs)
        with patch('queue_bridge.xbmc.PlayList', side_effect=AssertionError('GUI read during resolver')):
            self.event(dict(self.state['playback'], type='playback_state'))
            self.event(queue_event())
            self.event({'type': 'track_changed', 'item': track('C')})
        self.assertEqual(count, len(self.rpcs))

    def test_resolver_cancellation_is_rechecked_at_dispatch(self):
        self.request_next()
        self.event(dict(self.state['playback'], type='playback_state'))
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.event(queue_event())
        self.assertNotIn(('skip_next', {}), self.commands)

    def test_opening_timeout_keeps_bounded_fresh_state_recovery_available(self):
        self.check_and_skip()
        self.event({'type': 'track_changed', 'item': track('C')})
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.now += 11
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)
        self.assertIsNotNone(self.state.get('kodi_error_reconnect_requested_at'))
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_stream_end_is_classified_only_by_service_owner(self):
        self.check_and_skip()
        self.event({'type': 'track_changed', 'item': track('C')})
        ended = []
        self.bridge.callback('ended', lambda: ended.append(True))
        self.assertFalse(ended)
        self.bridge.poll_request()
        self.assertFalse(ended)  # old-reader end during the confirmed open
        self.bridge.cancel('test cancellation')
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.bridge.callback('ended', lambda: ended.append(True))
        self.bridge.poll_request()
        self.assertEqual([True], ended)

    def test_pause_is_not_swallowed_before_request_acceptance(self):
        self.request_next()
        self.bridge.pending = None
        self.assertFalse(self.event({'type': 'playback_changed', 'status': 'paused'}))
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)
        self.assertNotIn(('skip_next', {}), self.commands)

    def test_unexpected_track_after_skip_never_confirms_or_retries(self):
        request, _ = self.check_and_skip()
        self.event({'type': 'track_changed', 'item': track('D')})
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(json.loads(self.bridge.window.getProperty(
            result_key(request['operation'])))['ok'])
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_cancelled_resolver_cannot_send_a_late_skip(self):
        self.request_next()
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.bridge.poll_request()
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.assertNotIn(('skip_next', {}), self.commands)

    def test_reconnect_or_event_loss_invalidates_selection(self):
        self.request_next()
        self.generation = (1, 1)
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)
        self.assertNotIn(('skip_next', {}), self.commands)

    def test_user_stop_cancels_pending_handoff(self):
        self.check_and_skip()
        self.bridge.callback('cancel', 'Kodi-Stopp')
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_natural_change_keeps_current_plugin_path_and_never_opens_player(self):
        self.install_neighbors()
        self.event({'type': 'track_changed', 'item': track('C')})
        self.event(queue_event(previous='B', upcoming='D'))
        for _ in range(8):
            self.apply_posted()
            self.sync()
        self.assertEqual(self.path, self.state['metadata_item_path'])
        self.assertEqual(self.path, self.playlist[self.playlist.position].getPath())
        self.assertEqual('Track C', self.playlist[self.playlist.position].music_info_tag.values['title'])
        self.assertTrue(all(method not in ('Player.Open', 'Player.Stop') for method, _ in self.rpcs))

    def test_foreign_playlist_is_never_modified(self):
        self.event(queue_event())
        self.playlist.items.append(xbmcgui.ListItem(path='pvr://radio/channel'))
        self.sync()
        self.assertFalse(self.posted)
        self.assertFalse(self.bridge.entries)

    def test_silent_queue_query_stops_after_three_attempts(self):
        for _ in range(6):
            self.now += 6
            self.bridge.sync()
        self.assertEqual(3, self.commands.count(('get_queue', {'limit': 10})))


class QueueContractTests(unittest.TestCase):
    def test_duplicate_uri_is_not_an_unambiguous_queue_target(self):
        event = queue_event()
        event['upcoming'].append(dict(entry('C'), uid='another-occurrence'))
        self.assertIsNone(neighbor(event, 'next', track('B')['uri']))

    def test_invalid_or_undecorated_queue_entry_is_not_published(self):
        for value in ({'item': {'uri': 'http://external/audio'}},
                      {'item': {'uri': track('C')['uri']}}):
            event = queue_event()
            event['upcoming'] = [value]
            self.assertIsNone(neighbor(event, 'next', track('B')['uri']))

    def test_websocket_generation_changes_when_an_event_is_lost(self):
        websocket = SoloistWebSocket('/unused', lambda message: None)
        initial = websocket.control_generation()
        for _ in range(websocket.events.maxsize + 1):
            websocket._queue_event({'type': 'position_sync'})
        self.assertEqual((initial[0], initial[1] + 1), websocket.control_generation())

    def test_revoked_or_duplicate_resolver_tokens_do_not_send_a_request(self):
        window = xbmcgui.Window(10000)
        window.clearProperty(REQUEST_PROPERTY)
        with self.assertRaises(ValueError):
            _queue_data({'queue': ['a' * 32], 'session': ['b' * 32]}, window)
        self.assertEqual('', window.getProperty(REQUEST_PROPERTY))
        with self.assertRaises(ValueError):
            _queue_data({'queue': ['a' * 32, 'c' * 32], 'session': ['b' * 32]}, window)
        self.assertEqual('', window.getProperty(REQUEST_PROPERTY))


if __name__ == '__main__':
    unittest.main()
