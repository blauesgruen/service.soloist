"""A native reader opening must not put GUI reads between Soloist replies."""

from types import SimpleNamespace
from unittest.mock import patch

import test_native_queue as fixtures
from test_native_queue import queue_event, track
from service import _handle_playback_event


class ControlEventPriorityTests(fixtures.NativeQueueFixture):
    def test_cached_control_dispatches_before_any_gui_read_or_metadata_build(self):
        self.install_neighbors()
        self.cached_start(2)
        with patch.object(self.bridge.window, 'getProperty',
                          side_effect=AssertionError('GUI lock while opening')), \
                patch('service.kodi_music_item',
                      side_effect=AssertionError('metadata before control')):
            _handle_playback_event(dict(self.state['playback'], type='playback_state'),
                                   SimpleNamespace(), self.state, SimpleNamespace())
            _handle_playback_event(queue_event(), SimpleNamespace(), self.state, SimpleNamespace())
        self.assertEqual(1, self.commands.count(('skip_next', {})))
        self.assertEqual('waiting', self.bridge.pending['phase'])

    def test_confirmation_keeps_latest_snapshot_until_reader_av_is_verified(self):
        self.install_neighbors()
        self.cached_start(2)
        with patch.object(self.bridge.window, 'getProperty',
                          side_effect=AssertionError('GUI lock while opening')):
            self.event(dict(self.state['playback'], type='playback_state'))
            self.event(queue_event())
            self.event({'type': 'track_changed', 'item': track('C')})
            self.assertIsNotNone(self.bridge.pending)
            self.event({'type': 'playback_changed', 'status': 'playing'})
        self.assertIsNone(self.bridge.pending)
        self.assertEqual(track('C'), self.state['playback']['item'])
        self.assertIsNotNone(self.bridge.reader_deadline)
        self.assertIsNone(self.state.get('pending_info_tag'))
        self.state['av_ready'] = True
        self.bridge.av_started(self.source)
        self.assertIsNone(self.bridge.reader_deadline)
        self.assertEqual('Track C', self.state['pending_info_tag'].music_info_tag.values['title'])
