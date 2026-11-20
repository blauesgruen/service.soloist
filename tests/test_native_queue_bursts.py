"""Native rapid-selection regressions: delayed Kodi readers and serial controls."""

import json
from unittest.mock import patch

import test_native_queue as fixtures
from test_native_queue import entry, track, queue_event
from queue_bridge import REQUEST_PROPERTY, result_key, SoloistQueueBridge
from soloist_websocket import SoloistWebSocket


class NativeBurstTests(fixtures.NativeQueueFixture):
    def multi_queue(self):
        return {'type': 'queue_changed',
                'previous': [entry(letter) for letter in 'AJIHGFEDKL'],
                'upcoming': [entry(letter) for letter in 'CMNOPQRSTU']}

    def install_window(self):
        self.event(self.multi_queue())
        for _ in range(45):
            self.apply_posted()
            self.sync()
        self.assertEqual(21, self.playlist.size())
        self.assertEqual(10, self.playlist.position)
        self.assertFalse(self.bridge.mutation)
        self.assertEqual(21, len(set(self.bridge.paths)))

    def checked(self, event=None):
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(event or self.multi_queue())

    def test_twenty_real_neighbours_and_no_swap_or_player_open(self):
        self.install_window()
        self.assertEqual('Track A', self.playlist[9].music_info_tag.values['title'])
        self.assertEqual('Track C', self.playlist[11].music_info_tag.values['title'])
        self.assertFalse(any(method in ('Playlist.Swap', 'Player.Open', 'Player.Stop')
                             for method, _ in self.rpcs))

    def test_three_fast_nexts_accept_one_followup_and_report_the_limit(self):
        self.install_window()
        for position in (11, 12, 13):
            self.cached_start(position)
        self.assertFalse(self.state['av_ready'])
        self.assertEqual(['next'], list(self.bridge.actions))
        self.assertEqual([True], self.busy_notifications)
        self.checked()
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.event({'type': 'track_changed', 'item': track('C')})
        self.assertEqual('waiting', self.bridge.pending['phase'])
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.confirm_track('C')
        self.now += 0.5
        self.bridge.poll_request()
        self.checked(queue_event(previous='B', upcoming='M'))
        self.assertEqual(2, self.commands.count(('skip_next', {})))
        self.confirm_track('M')
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(self.state['av_ready'])
        self.assertFalse(self.bridge.actions)
        self.cached_av()
        self.assertEqual('Track M', self.state['pending_info_tag'].music_info_tag.values['title'])
        self.assertNotEqual('Track N', self.state['pending_info_tag'].music_info_tag.values['title'])

    def test_rapid_opposite_selections_keep_order(self):
        self.install_window()
        for position in (11, 10, 11):
            self.cached_start(position)
        self.assertEqual(['previous'], list(self.bridge.actions))
        self.checked()
        self.event({'type': 'track_changed', 'item': track('C')})
        self.confirm_track('C')
        self.now += 0.5
        self.bridge.poll_request()
        self.checked(queue_event(previous='B', upcoming='M'))
        self.event({'type': 'track_changed', 'item': track('B')})
        self.confirm_track('B')
        self.assertEqual(['skip_next', 'skip_prev'],
                         [name for name, _ in self.commands if name.startswith('skip_')])
        self.assertEqual([True], self.busy_notifications)

    def test_second_previous_after_reset_does_not_wait_for_reader(self):
        self.install_window()
        self.cached_start(9)
        self.cached_start(8)
        self.checked()
        self.event({'type': 'position_sync', 'position': {
            'position_ms': 0, 'speed': 1.0, 'timestamp_ms': 1000000 + (self.now - 100) * 1000}})
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(['previous'], list(self.bridge.actions))
        self.assertEqual(1, self.commands.count(('skip_prev', {})))
        self.now += 0.5
        self.bridge.poll_request()
        self.checked()
        self.assertEqual(2, self.commands.count(('skip_prev', {})))
        self.confirm_track('A')
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(self.state['av_ready'])

    def test_selection_never_reads_or_mutates_playlist_before_stable_av(self):
        self.install_window()
        self.cached_start(11)
        self.assertIsNone(self.bridge.mutation)
        count = len(self.rpcs)
        self.sync()
        self.assertEqual(count, len(self.rpcs))
        self.checked()
        self.event({'type': 'track_changed', 'item': track('C')})
        self.sync()
        self.assertEqual(count, len(self.rpcs))

    def test_transient_started_rpc_error_is_retried_without_cancel(self):
        self.install_window()
        original = self.bridge._rpc
        with patch.object(self.bridge, '_rpc', side_effect=RuntimeError('temporary player properties')):
            self.cached_start(11)
        self.assertIsNotNone(self.bridge.cached_candidate)
        self.assertFalse(self.notifications)
        self.assertIsNone(self.bridge.pending)
        self.bridge._rpc = original
        self.bridge.poll_request()
        self.checked()
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_stopped_clears_whole_burst_and_does_not_skip_later(self):
        self.install_window()
        self.cached_start(11)
        self.cached_start(12)
        self.checked()
        self.bridge.callback('cancel', 'Kodi-Stopp')
        self.state['owned'] = False
        self.bridge.poll_request()
        self.event({'type': 'track_changed', 'item': track('C')})
        self.assertFalse(self.bridge.actions)
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(1, self.commands.count(('skip_next', {})))

    def test_followup_resolver_waits_for_its_target_but_not_previous_reader_av(self):
        self.install_window()
        for position, current, target, snapshot in (
                (11, 'B', 'C', self.multi_queue()),
                (12, 'C', 'M', queue_event(previous='B', upcoming='M'))):
            self.now += 0.5
            self.playlist.position = position
            path = self.playlist[position].getPath()
            token = self.bridge._slot_token(path)
            self.operation += 1
            request = {'operation': format(self.operation, '032x'), 'entry': token,
                       'session': self.bridge.session, 'revision': self.bridge.entries[token]['revision']}
            self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
            with patch('queue_bridge.xbmc.PlayList', side_effect=AssertionError('GUI in resolver')):
                self.bridge.poll_request()
                self.assertEqual('', self.bridge.window.getProperty(result_key(request['operation'])))
                self.assertEqual(track(current), self.state['playback']['item'])
                self.checked(snapshot)
                self.assertEqual('', self.bridge.window.getProperty(result_key(request['operation'])))
                self.confirm_track(target)
            response = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
            self.assertTrue(response['ok'])
            self.assertEqual(track(target), response['item'])
            self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.assertEqual(2, self.commands.count(('skip_next', {})))
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(self.bridge.actions)
        self.assertFalse(self.state['av_ready'])

    def test_received_before_action_cannot_confirm_fresh_checks(self):
        self.install_window()
        cursor = [50]
        self.bridge.websocket.event_cursor = lambda: cursor[0]
        self.cached_start(11)
        self.event(dict(self.state['playback'], type='playback_state', _soloist_event_sequence=49))
        self.event(dict(self.multi_queue(), _soloist_event_sequence=50))
        self.assertNotIn(('skip_next', {}), self.commands)
        cursor[0] = 52
        self.event(dict(self.state['playback'], type='playback_state', _soloist_event_sequence=51))
        self.event(dict(self.multi_queue(), _soloist_event_sequence=52))
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.event({'type': 'track_changed', 'item': track('C'), '_soloist_event_sequence': 52})
        self.assertIsNotNone(self.bridge.pending)
        cursor[0] = 53
        self.event({'type': 'track_changed', 'item': track('C'), '_soloist_event_sequence': 53})
        self.assertEqual('waiting', self.bridge.pending['phase'])
        cursor[0] = 54
        self.event({'type': 'playback_changed', 'status': 'playing', '_soloist_event_sequence': 54})
        self.assertIsNone(self.bridge.pending)

    def test_local_receive_cursor_does_not_modify_wire_event(self):
        client = SoloistWebSocket('/unused', lambda message: None)
        event = {'type': 'position_sync'}
        client._queue_event(event)
        first = client.get_event()
        client._queue_event(event)
        second = client.get_event()
        self.assertNotIn('_soloist_event_sequence', event)
        self.assertEqual(1, first['_soloist_event_sequence'])
        self.assertEqual(2, second['_soloist_event_sequence'])
        self.assertEqual(2, client.event_cursor())

    def test_stale_slot_revision_still_binds_successful_actual_media(self):
        self.install_window()
        self.playlist.position = 11
        path = self.playlist[11].getPath()
        token = self.bridge._slot_token(path)
        request = {'operation': 'e' * 32, 'entry': token, 'session': self.bridge.session,
                   'revision': self.bridge.entries[token]['revision'] - 1}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        self.bridge.poll_request()
        response = json.loads(self.bridge.window.getProperty(result_key(request['operation'])))
        self.assertTrue(response['ok'])
        self.assertEqual(track('B'), response['item'])
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.cached_start(11)
        self.cached_av()
        self.assertEqual(path, self.state['metadata_item_path'])
        self.assertIsNone(self.bridge.reader_deadline)
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(any(name.startswith('skip_') for name, _ in self.commands))

    def test_coalesced_started_positions_are_not_guessed(self):
        self.install_window()
        self.state['source_generation'] = 2
        self.state['av_ready'] = False
        self.playlist.position = 11
        self.bridge.callback('started', 1)
        self.bridge.callback('started', 2)
        self.bridge.poll_request()
        self.assertTrue(self.notifications)
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(self.bridge.actions)
        self.assertFalse(any(name.startswith('skip_') for name, _ in self.commands))
        self.cached_av()
        self.assertIsNone(self.bridge.reader_deadline)

    def test_mixed_state_queue_snapshots_are_rechecked_not_skipped(self):
        self.install_window()
        self.cached_start(11)
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event({'type': 'track_changed', 'item': track('M')})
        self.event(queue_event(previous='C', upcoming='N'))
        self.assertNotIn(('skip_next', {}), self.commands)
        self.event(dict(self.state['playback'], type='playback_state'))
        self.event(queue_event(previous='C', upcoming='N'))
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.assertEqual(track('N')['uri'], self.bridge.pending['target'])

    def test_previous_crossing_three_second_boundary_confirms_real_reset(self):
        self.install_window()
        self.state['playback']['position'] = {
            'position_ms': 2800, 'speed': 1.0, 'timestamp_ms': 1000000 + (self.now - 100) * 1000}
        self.cached_start(9)
        self.checked()
        self.assertLess(self.bridge.pending['before_position'], 3000)
        self.now += 0.5
        self.event({'type': 'position_sync', 'position': {
            'position_ms': 30, 'speed': 1.0, 'timestamp_ms': 1000000 + (self.now - 100) * 1000}})
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(1, self.commands.count(('skip_prev', {})))

    def test_failure_log_has_code_location_without_exception_payload(self):
        from service import _log_queue_failure
        logs = []
        self.state['debug_logging_enabled'] = lambda: True
        self.state['debug_log'] = logs.append
        try:
            raise RuntimeError('private-credential-do-not-log')
        except RuntimeError as error:
            _log_queue_failure(self.state, error, 'Anfragefehler')
        self.assertTrue(logs)
        self.assertIn('Stelle=test_native_queue_bursts.py:', logs[0])
        self.assertNotIn('private-credential', logs[0])

    def test_removed_selected_slot_does_not_restart_valid_audio(self):
        self.install_neighbors()
        removed_path = self.playlist[2].getPath()
        token = self.bridge._slot_token(removed_path)
        self.event({'type': 'queue_changed', 'previous': [entry('A')], 'upcoming': []})
        self.sync()  # Remove posted while the reader is stable.
        self.assertIsNotNone(self.bridge.mutation)
        self.apply_posted()  # Copied resolver item can still carry its grant.
        request = {'operation': 'e' * 32, 'entry': token, 'session': self.bridge.session,
                   'revision': self.bridge.entries[token]['revision']}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        self.bridge.poll_request()
        self.bridge.window.clearProperty(REQUEST_PROPERTY)
        self.state['source_generation'] = 1
        self.bridge.callback('started', 1)
        self.bridge.poll_request()
        self.assertTrue(self.bridge.orphaned_reader)
        self.assertTrue(self.bridge.disabled)
        self.assertIsNone(self.bridge.reader_deadline)
        self.now += 11
        self.bridge.poll_request()
        self.assertIsNone(self.state.get('kodi_error_reconnect_requested_at'))
        self.cached_av()
        self.assertEqual('Track B', self.state['pending_info_tag'].music_info_tag.values['title'])
        self.assertFalse(any(method == 'Player.Open' for method, _ in self.rpcs))
        self.assertFalse(any(name.startswith('skip_') for name, _ in self.commands))

    def test_foreign_film_start_cannot_create_soloist_timeout_or_notice(self):
        from service import SoloistKodiPlayer
        self.state['owned'] = False
        self.state['av_ready'] = False
        player = SoloistKodiPlayer(self.bridge.websocket, self.state)
        player.playing = True
        player.getPlayingFile = lambda: 'https://video.example/film.mpd'
        self.state['player'] = player
        player.onPlayBackStarted()
        self.bridge.poll_request()
        player.onAVStarted()
        self.bridge.poll_request()
        self.now += 11
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.reader_deadline)
        self.assertFalse(self.bridge.busy())
        self.assertIsNone(self.state.get('kodi_error_reconnect_requested_at'))
        self.assertFalse(self.notifications)
        self.assertFalse(self.commands)

    def test_foreign_av_clears_outstanding_own_reader_without_timeout(self):
        self.install_neighbors()
        self.cached_start(2)
        self.state['owned'] = False
        self.state['av_ready'] = False
        self.state['player'].getPlayingFile = lambda: 'pvr://radio/channel'
        self.bridge.callback('av_started', 'pvr://radio/channel')
        self.bridge.poll_request()
        self.now += 11
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.pending)
        self.assertIsNone(self.bridge.reader_deadline)
        self.assertFalse(self.notifications)
        self.assertIsNone(self.state.get('kodi_error_reconnect_requested_at'))

    def test_av_callback_cannot_flush_metadata_before_owner_adopts_new_slot(self):
        from service import SoloistKodiPlayer
        self.install_neighbors()
        player = SoloistKodiPlayer(self.bridge.websocket, self.state)
        player.playing = True
        player.getPlayingFile = lambda: self.source
        self.state['player'] = player
        self.bridge._prepare_actual_tag()
        self.playlist.position = 2
        selected = self.playlist[2].getPath()
        player.onPlayBackStarted()
        player.onAVStarted()  # Callback thread runs before owner polls either event.
        self.assertFalse(player.updated)
        self.bridge.poll_request()
        from service import _flush_pending_info_tag
        _flush_pending_info_tag(self.state)
        self.assertEqual(selected, player.updated[-1].getPath())
        self.assertEqual('Track B', player.updated[-1].music_info_tag.values['title'])

    def test_reader_change_during_info_tag_call_is_not_marked_applied(self):
        from service import _flush_pending_info_tag
        self.install_neighbors()
        self.bridge._prepare_actual_tag()
        item = self.state['pending_info_tag']
        def changed_reader(tag):
            self.state['source_generation'] = self.state.get('source_generation', 0) + 1
            self.state['av_ready'] = False
        self.state['player'].updateInfoTag = changed_reader
        _flush_pending_info_tag(self.state)
        self.assertIsNone(self.state.get('applied_info_tag_revision'))
        self.assertIs(item, self.state['pending_info_tag'])

    def test_foreign_source_before_av_releases_stale_owned_flag_quietly(self):
        self.install_neighbors()
        self.cached_start(2)
        self.state['player'].getPlayingFile = lambda: 'https://video.example/film.mpd'
        self.now += 11
        self.bridge.poll_request()
        self.assertIsNone(self.bridge.reader_deadline)
        self.assertIsNone(self.bridge.pending)
        self.assertFalse(self.notifications)
        self.assertIsNone(self.state.get('kodi_error_reconnect_requested_at'))

    def test_av_callback_never_runs_a_second_metadata_writer(self):
        from service import SoloistKodiPlayer
        player = SoloistKodiPlayer(self.bridge.websocket, self.state)
        player.playing = True
        player.getPlayingFile = lambda: self.source
        self.state['player'] = player
        with patch('service._flush_pending_info_tag') as flush:
            player.onAVStarted()
        flush.assert_not_called()

    def test_changed_metadata_revision_is_not_overwritten_by_old_completion(self):
        from service import _flush_pending_info_tag
        self.install_neighbors()
        self.bridge._prepare_actual_tag()
        latest = self.playlist[0]
        def newer_tag_queued(tag):
            self.state['info_tag_revision'] = 'newer-revision'
            self.state['pending_info_tag'] = latest
        self.state['player'].updateInfoTag = newer_tag_queued
        _flush_pending_info_tag(self.state)
        self.assertIsNone(self.state.get('applied_info_tag_revision'))
        self.assertIs(latest, self.state['pending_info_tag'])

    def test_fresh_one_shot_after_pause_revokes_old_session_before_av(self):
        import xbmcgui
        from queue_bridge import PREFIX
        self.install_neighbors()
        old_tokens = list(self.bridge.entries)
        old_session = self.bridge.session
        new_path = 'plugin://service.soloist.native/?request=' + 'f' * 32
        self.state['metadata_item_path'] = new_path
        self.playlist.items = [xbmcgui.ListItem(path=new_path)]
        self.playlist.position = 0
        self.state['source_generation'] = 1
        self.state['av_ready'] = False
        self.bridge.callback('started', 1)
        self.bridge.poll_request()
        self.assertNotEqual(old_session, self.bridge.session)
        self.assertEqual(new_path, self.bridge.current_path)
        self.assertTrue(all(not self.bridge.window.getProperty(PREFIX + token) for token in old_tokens))
        self.cached_av()
        self.assertIsNone(self.bridge.reader_deadline)
        self.assertFalse(self.notifications)
        self.assertFalse(any(name.startswith('skip_') for name, _ in self.commands))
        self.assertIsNone(self.state.get('kodi_error_reconnect_requested_at'))
