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
import xbmcplugin
from audio import playback_snapshot
from queue_bridge import PREFIX, REQUEST_PROPERTY, SoloistQueueBridge, neighbor, registry_data, result_key
from soloist_websocket import SoloistWebSocket
from stream import _queue_data, resolve
from service import SoloistKodiPlayer, _flush_pending_info_tag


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
                                   'position': {'position_ms': 12000, 'speed': 1.0, 'timestamp_ms': 1000000}},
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
        self.state['queue_bridge'] = self.bridge
        self.bridge.current_path = self.path
        self.playlist = FakePlaylist(self.path)
        self.now = 100.0
        self.clock = patch('queue_bridge.time.monotonic', side_effect=lambda: self.now)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.wall_clock = patch('queue_bridge.time.time', side_effect=lambda: 1000 + self.now - 100)
        self.wall_clock.start()
        self.addCleanup(self.wall_clock.stop)
        self.operation = 0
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
        if method in ('Playlist.Insert', 'Playlist.Remove', 'Playlist.Swap'):
            self.posted.append((method, params))
            return 'ACK'  # Crucially, this does not mutate the playlist yet.
        self.fail('Unexpected Kodi operation: ' + method)

    def apply_posted(self):
        for method, params in self.posted:
            if method == 'Playlist.Swap':
                first, second = params['position1'], params['position2']
                self.playlist.items[first], self.playlist.items[second] = self.playlist.items[second], self.playlist.items[first]
                if self.playlist.position == first:
                    self.playlist.position = second
                elif self.playlist.position == second:
                    self.playlist.position = first
                continue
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
        self.operation += 1
        request = {'operation': format(self.operation, '032x'), 'entry': token,
                   'session': self.bridge.session, 'revision': target['revision']}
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
        self.assertEqual(self.path, self.playlist[self.playlist.position].getPath())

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
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertTrue(result['ok'])
        self.assertEqual(track('B'), result['item'])
        self.assertTrue(self.bridge.pending['passthrough'])
        self.assertEqual([True], self.notifications)

    def test_previous_restart_resolves_actual_current_title(self):
        request, _ = self.request_neighbor('previous')
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.assertEqual(1, self.commands.count(('skip_prev', {})))
        self.event({'type': 'position_sync', 'position': {'position_ms': 100, 'speed': 1.0,
                                                                     'timestamp_ms': (1000 + self.now - 100) * 1000}})
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertEqual(track('B'), result['item'])
        self.assertEqual('opening', self.bridge.pending['phase'])

    def finish_open(self):
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.state['av_ready'] = True
        self.bridge.callback('av_started', self.source)
        self.bridge.poll_request()
        for _ in range(6):
            self.apply_posted()
            self.sync()

    def restart_current(self):
        request, _ = self.request_neighbor('previous')
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.event({'type': 'position_sync', 'position': {
            'position_ms': 6, 'speed': 1.0,
            'timestamp_ms': (1000 + self.now - 100) * 1000}})
        return request

    def test_actual_log_stale_five_ms_anchor_confirms_restart(self):
        self.state['playback']['position'] = {
            'position_ms': 5, 'speed': 1.0, 'timestamp_ms': 1000000 - 113000}
        request = self.restart_current()
        self.assertGreater(self.bridge.pending['before_position'], 113000)
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertTrue(result['ok'])
        self.assertEqual(track('B'), result['item'])

    def test_anchor_from_before_dispatch_does_not_confirm_restart(self):
        self.request_neighbor('previous')
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.event({'type': 'position_sync', 'position': {
            'position_ms': 0, 'speed': 1.0,
            'timestamp_ms': self.bridge.pending['sent_at_ms'] - 10}})
        self.assertEqual('waiting', self.bridge.pending['phase'])

    def test_restart_recenters_without_duplicate_next_or_new_slots(self):
        request = self.restart_current()
        paths = set(self.bridge.paths)
        count = len(self.rpcs)
        self.finish_open()
        self.assertEqual(paths, set(self.bridge.paths))
        self.assertEqual(1, self.playlist.position)
        self.assertEqual(['Track A', 'Track B', 'Track C'],
                         [item.music_info_tag.values['title'] for item in self.playlist.items])
        writes = [method for method, _ in self.rpcs[count:] if method.startswith('Playlist.')]
        self.assertEqual(['Playlist.Swap'], writes)
        root_token = 'a' * 32
        self.assertEqual('previous', self.bridge.entries[root_token]['direction'])
        self.assertEqual(track('A')['uri'], self.bridge.entries[root_token]['uri'])
        self.assertEqual(self.bridge.session, registry_data(
            self.bridge.window.getProperty(PREFIX + root_token))['session'])

    def test_original_root_slot_remains_resolvable_as_real_previous_track(self):
        self.restart_current()
        self.finish_open()
        xbmcplugin.resolved.clear()
        original_set = self.bridge.window.setProperty

        def respond(key, raw):
            original_set(key, raw)
            if key == REQUEST_PROPERTY:
                request = json.loads(raw)
                self.assertIn('revision', request)
                original_set(result_key(request['operation']), json.dumps({
                    'ok': True, 'url': self.source, 'item': track('A'), 'artist_mbids': {}}))

        with patch('stream.xbmcgui.Window', return_value=self.bridge.window), \
                patch.object(self.bridge.window, 'setProperty', side_effect=respond):
            resolve(7, '?request=' + 'a' * 32)
        self.assertTrue(xbmcplugin.resolved[-1][1])
        self.assertEqual('Track A', xbmcplugin.resolved[-1][2].music_info_tag.values['title'])
        self.assertEqual('', self.bridge.window.getProperty(REQUEST_PROPERTY))
        self.assertTrue(self.bridge.window.getProperty(PREFIX + 'a' * 32))

    def test_natural_change_only_retags_live_slots(self):
        self.install_neighbors()
        paths = list(self.bridge.paths)
        count = len(self.rpcs)
        self.event({'type': 'track_changed', 'item': track('C')})
        self.event(queue_event(previous='B', upcoming='D'))
        self.sync()
        self.assertEqual(paths, self.bridge.paths)
        self.assertFalse(any(method.startswith('Playlist.') for method, _ in self.rpcs[count:]))
        self.assertEqual(['Track B', 'Track C', 'Track D'],
                         [item.music_info_tag.values['title'] for item in self.playlist.items])

    def test_queue_update_during_restart_open_is_not_lost(self):
        self.restart_current()
        self.event(queue_event(upcoming='D'))
        self.finish_open()
        self.assertEqual('Track D', self.playlist[2].music_info_tag.values['title'])

    def test_cancelled_resolver_leaves_current_slot_playable(self):
        self.request_neighbor('previous')
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.bridge.poll_request()
        token = 'a' * 32
        root_entry = self.bridge.entries[token]
        self.assertTrue(self.bridge.window.getProperty(PREFIX + token))
        self.operation += 1
        request = {'operation': format(self.operation, '032x'), 'entry': token,
                   'session': self.bridge.session, 'revision': root_entry['revision']}
        self.playlist.position = self.bridge.paths.index(self.path)
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        self.bridge.poll_request()
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertTrue(result['ok'])
        self.assertEqual(track('B'), result['item'])
        self.assertNotIn(('skip_prev', {}), self.commands)
        self.assertNotIn(('skip_next', {}), self.commands)

    def test_unobserved_swap_cannot_send_a_skip_in_the_opposite_direction(self):
        self.restart_current()
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.state['av_ready'] = True
        self.bridge.callback('av_started', self.source)
        self.bridge.poll_request()
        self.sync()  # Swap requested, bridge paths are still the old ordering.
        self.assertIsNotNone(self.bridge.mutation)
        self.apply_posted()  # Kodi has applied it; bridge has not observed it yet.
        current_index = self.playlist.position
        self.assertEqual(1, current_index)
        selected_path = self.playlist[0].getPath()  # User now chooses Previous.
        token = self.bridge._slot_token(selected_path)
        self.operation += 1
        request = {'operation': format(self.operation, '032x'), 'entry': token,
                   'session': self.bridge.session, 'revision': self.bridge.entries[token]['revision']}
        self.playlist.position = 0
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        before_commands = list(self.commands)
        self.bridge.poll_request()
        self.assertEqual(before_commands, self.commands)
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertTrue(result['ok'])
        self.assertEqual(track('B'), result['item'])
        self.assertTrue(self.bridge.pending['passthrough'])
        self.finish_open()
        self.assertEqual(['Track A', 'Track B', 'Track C'],
                         [item.music_info_tag.values['title'] for item in self.playlist.items])
        self.assertEqual(1, self.playlist.position)

    def test_replayed_completed_operation_is_rejected_without_another_skip(self):
        request, _ = self.check_and_skip()
        self.event({'type': 'track_changed', 'item': track('C')})
        self.finish_open()
        self.bridge.window.clearProperty(result_key(request['operation']))
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        before = list(self.commands)
        self.bridge.poll_request()
        self.assertEqual(before, self.commands)
        self.assertFalse(json.loads(self.bridge.window.getProperty(
            result_key(request['operation'])))['ok'])

    def test_new_slot_revision_does_not_retarget_an_open_selection(self):
        request, target = self.request_next()
        self.bridge.entries[request['entry']]['uri'] = track('D')['uri']
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.assertEqual(track('C')['uri'], self.bridge.pending['entry']['uri'])
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_native_ack_uses_target_confirmation_instead_of_generic_timeout(self):
        self.check_and_skip()
        self.assertTrue(self.bridge.accept_result('skip_next'))
        self.assertFalse(self.bridge.accept_result('skip_next'))
        self.assertEqual('waiting', self.bridge.pending['phase'])

    def test_rejected_request_is_not_accepted_again_before_resolver_cleanup(self):
        self.request_next()
        self.bridge.callback('cancel', 'Kodi-Stopp')
        self.bridge.poll_request()
        count = len(self.commands)
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(count, len(self.commands))

    def test_no_spotify_history_does_not_fabricate_a_previous_track(self):
        self.install_neighbors()
        self.event({'type': 'queue_changed', 'previous': [], 'upcoming': [entry('C')]})
        for _ in range(6):
            self.apply_posted()
            self.sync()
        self.assertEqual(2, self.playlist.size())
        self.assertEqual(0, self.playlist.position)
        self.assertEqual(['Track B', 'Track C'],
                         [item.music_info_tag.values['title'] for item in self.playlist.items])

    def cached_start(self, position):
        # Kodi reuses a resolved TCP item. No plugin/window request is made.
        self.playlist.position = position
        generation = self.state.get('source_generation', 0) + 1
        self.state['source_generation'] = generation
        self.state['av_ready'] = False
        self.bridge.callback('started', generation)
        self.bridge.poll_request(accept=False)
        return generation

    def cached_av(self, apply_swap=True):
        if apply_swap:
            self.apply_posted()
        self.state['av_ready'] = True
        self.bridge.callback('av_started', self.source)
        self.bridge.poll_request(accept=False)

    def test_cached_next_without_plugin_sends_once_and_preserves_player(self):
        self.install_neighbors()
        self.cached_start(2)
        self.assertEqual('', self.bridge.window.getProperty(REQUEST_PROPERTY))
        self.assertEqual('cached', self.bridge.pending['route'])
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.event({'type': 'track_changed', 'item': track('C')})
        self.assertIsNotNone(self.bridge.pending)  # target alone is not AV-ready
        self.event(queue_event(previous='B', upcoming='D'))
        self.cached_av()
        self.assertIsNone(self.bridge.pending)
        self.assertEqual('Track C', self.state['pending_info_tag'].music_info_tag.values['title'])
        self.sync()
        self.assertEqual(1, self.playlist.position)
        self.assertEqual(['Track B', 'Track C', 'Track D'],
                         [item.music_info_tag.values['title'] for item in self.playlist.items])
        self.assertFalse(any(method in ('Player.Open', 'Player.Stop') for method, _ in self.rpcs))

    def test_cached_av_before_control_confirmation_shows_actual_current_title(self):
        self.install_neighbors()
        self.cached_start(2)
        self.cached_av()
        self.assertFalse(self.bridge.metadata_busy())
        self.assertEqual('Track B', self.state['pending_info_tag'].music_info_tag.values['title'])
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.event({'type': 'track_changed', 'item': track('C')})
        self.assertIsNone(self.bridge.pending)
        self.assertEqual('Track C', self.state['pending_info_tag'].music_info_tag.values['title'])
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_cached_previous_restart_and_second_previous_use_real_soloist_targets(self):
        self.install_neighbors()
        self.cached_start(0)
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.event({'type': 'position_sync', 'position': {
            'position_ms': 0, 'speed': 1.0, 'timestamp_ms': (1000 + self.now - 100) * 1000}})
        self.cached_av()
        self.sync()
        self.assertEqual(['Track A', 'Track B', 'Track C'],
                         [item.music_info_tag.values['title'] for item in self.playlist.items])
        self.cached_start(0)
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.event({'type': 'track_changed', 'item': track('A')})
        self.event(queue_event(previous='D', upcoming='B'))
        self.cached_av()
        self.sync()
        self.assertEqual(2, self.commands.count(('skip_prev', {})))
        self.assertEqual(['Track D', 'Track A', 'Track B'],
                         [item.music_info_tag.values['title'] for item in self.playlist.items])
        self.assertEqual('Track A', self.state['pending_info_tag'].music_info_tag.values['title'])
        self.assertEqual(1, self.playlist.position)

    def test_started_callback_after_resolver_does_not_send_a_second_skip(self):
        self.check_and_skip()
        self.event({'type': 'track_changed', 'item': track('C')})
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.cached_start(2)
        self.assertNotEqual('cached', self.bridge.pending.get('route'))
        self.cached_av()
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_cached_selection_during_unobserved_swap_reads_fresh_direction(self):
        self.install_neighbors()
        self.cached_start(2)
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.event({'type': 'track_changed', 'item': track('C')})
        self.cached_av(apply_swap=False)  # AV before the posted Swap takes effect
        self.assertIsNone(self.bridge.pending)
        self.assertIsNotNone(self.bridge.mutation)
        self.apply_posted()  # changed native order; old bridge order still stored
        self.cached_start(0)
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event(previous='B', upcoming='D'))
        self.assertEqual('previous', self.bridge.pending['entry']['direction'])
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.assertEqual(1, self.commands.count(('skip_prev', {})))

    def test_further_cached_selection_keeps_one_inflight_command(self):
        self.install_neighbors()
        self.cached_start(2)
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.apply_posted()
        self.cached_start(0)
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.assertNotIn(('skip_prev', {}), self.commands)
        self.event({'type': 'track_changed', 'item': track('C')})
        self.cached_av()
        self.assertIsNone(self.bridge.pending)
        self.assertEqual('Track C', self.state['pending_info_tag'].music_info_tag.values['title'])
        self.assertTrue(self.notifications)

    def test_new_reader_generation_cannot_finish_with_old_av_confirmation(self):
        self.install_neighbors()
        self.cached_start(2)
        self.cached_av()
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.state['source_generation'] += 1
        self.state['av_ready'] = False  # another Started is queued, not yet processed
        self.event({'type': 'track_changed', 'item': track('C')})
        self.assertIsNotNone(self.bridge.pending)
        self.assertEqual('cached_av', self.bridge.pending['phase'])

    def test_cached_foreign_or_mixed_source_never_sends_a_skip(self):
        self.install_neighbors()
        self.state['player'].getPlayingFile = lambda: 'pvr://radio/channel'
        self.cached_start(2)
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(any(command.startswith('skip_') for command, _ in self.commands))

    def test_old_av_during_resolver_wait_does_not_read_gui_or_confirm_new_reader(self):
        self.request_next()
        with patch('queue_bridge.xbmc.PlayList', side_effect=AssertionError('GUI during resolver wait')):
            self.bridge.callback('av_started', self.source)
            self.bridge.poll_request(accept=False)
        self.assertEqual('checking', self.bridge.pending['phase'])
        self.assertNotIn(('skip_next', {}), self.commands)

    def test_old_reader_end_before_cached_av_does_not_cancel_selection(self):
        self.install_neighbors()
        self.cached_start(2)
        ended = []
        self.bridge.callback('ended', lambda: ended.append(True))
        self.bridge.poll_request(accept=False)
        self.assertFalse(ended)
        self.assertEqual('cached', self.bridge.pending['route'])

    def test_current_reader_end_after_cached_av_is_not_suppressed(self):
        self.install_neighbors()
        self.cached_start(2)
        self.cached_av()
        ended = []
        self.bridge.callback('ended', lambda: ended.append(True))
        self.bridge.poll_request(accept=False)
        self.assertEqual([True], ended)
        self.assertIsNone(self.bridge.pending)

    def test_kodi_auto_selection_after_unexpected_eof_does_not_skip_spotify(self):
        self.install_neighbors()
        self.bridge.callback('ended', lambda: None)
        self.bridge.poll_request(accept=False)
        self.cached_start(2)  # Kodi advances its playlist after an unexpected EOF.
        self.assertFalse(any(command.startswith('skip_') for command, _ in self.commands))
        self.cached_av()
        self.assertIsNone(self.bridge.pending)
        self.assertEqual('Track B', self.state['pending_info_tag'].music_info_tag.values['title'])

    def test_cached_av_timeout_is_bounded(self):
        self.install_neighbors()
        self.cached_start(2)
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.event({'type': 'track_changed', 'item': track('C')})
        self.now += 11
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)
        self.assertIsNotNone(self.state.get('kodi_error_reconnect_requested_at'))
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_real_player_callbacks_adopt_cached_slot_and_update_actual_tag(self):
        self.install_neighbors()
        player = SoloistKodiPlayer(self.bridge.websocket, self.state)
        player.playing = True
        player.getPlayingFile = lambda: self.source
        self.state['player'] = player
        self.playlist.position = 2
        selected_path = self.playlist[2].getPath()
        player.onPlayBackStarted()
        self.assertFalse(self.state['av_ready'])
        self.bridge.poll_request(accept=False)
        self.assertEqual('cached', self.bridge.pending['route'])
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event())
        self.event({'type': 'track_changed', 'item': track('C')})
        self.apply_posted()
        player.onAVStarted()
        self.bridge.poll_request(accept=False)
        _flush_pending_info_tag(self.state)
        self.assertEqual('Track C', player.updated[-1].music_info_tag.values['title'])
        self.assertEqual(selected_path, player.updated[-1].getPath())
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.assertFalse(player.played)  # bridge never opens a second player

    def test_real_stop_during_cached_transition_still_pauses_soloist(self):
        self.install_neighbors()
        player = SoloistKodiPlayer(self.bridge.websocket, self.state)
        player.playing = True
        player.getPlayingFile = lambda: self.source
        self.state['player'] = player
        self.playlist.position = 2
        player.onPlayBackStarted()
        self.bridge.poll_request(accept=False)
        player.playing = False
        player.onPlayBackStopped()
        self.bridge.poll_request(accept=False)
        self.assertFalse(self.state['owned'])
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(1, self.commands.count(('pause', {})))
        self.assertNotIn(('skip_next', {}), self.commands)

    def test_inserted_slot_is_resolvable_before_service_observes_insert(self):
        self.event(queue_event())
        self.sync()  # Insert posted; paths still contain the original current item.
        self.assertIsNotNone(self.bridge.mutation)
        self.apply_posted()  # Kodi shows the new row before the next service poll.
        self.playlist.position = self.playlist.size() - 1
        path = self.playlist[self.playlist.position].getPath()
        token = self.bridge._slot_token(path)
        grant = registry_data(self.bridge.window.getProperty(PREFIX + token))
        self.operation += 1
        request = {'operation': format(self.operation, '032x'), 'entry': token,
                   'session': grant['session'], 'revision': grant['revision']}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        before = list(self.commands)
        self.bridge.poll_request()
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertTrue(result['ok'])
        self.assertEqual(track('B'), result['item'])
        self.assertTrue(self.bridge.pending['passthrough'])
        self.assertEqual(before, self.commands)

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
        result = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertTrue(result['ok'])
        self.assertEqual(track('D'), result['item'])
        self.assertTrue(self.bridge.pending['passthrough'])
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
