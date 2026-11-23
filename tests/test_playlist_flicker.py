"""Unchanged Kodi playlist rows must not be rewritten (skin flicker, 0.3.68)."""

from unittest.mock import patch

import test_native_queue as fixtures
from test_native_queue import entry, track


class PlaylistFlickerTests(fixtures.NativeQueueFixture):
    def fill(self):
        self.event({'type': 'queue_changed', 'previous': [entry('A')],
                    'upcoming': [entry(x) for x in 'CDE']})
        for _ in range(20):
            self.apply_posted()
            self.sync()

    def test_repeated_syncs_and_queue_echoes_do_not_retag_rows(self):
        self.fill()
        with patch.object(self.bridge, '_tag_slot') as tag:
            for _ in range(10):
                self.event({'type': 'queue_changed', 'previous': [entry('A')],
                            'upcoming': [entry(x) for x in 'CDE']})
                self.apply_posted()
                self.sync()
            tag.assert_not_called()

    def test_changed_title_retags_only_that_row(self):
        self.fill()
        with patch.object(self.bridge, '_tag_slot') as tag:
            self.event({'type': 'queue_changed', 'previous': [entry('A')],
                        'upcoming': [entry(x) for x in 'CDF']})
            for _ in range(10):
                self.apply_posted()
                self.sync()
            tagged = [call.args[2]['uri'] for call in tag.call_args_list]
        self.assertEqual([track('F')['uri']], tagged)

    def test_row_tag_never_blanks_art_before_setting_it(self):
        self.fill()
        slot = self.playlist[0]
        writes = []
        original = slot.setArt
        slot.setArt = lambda art: (writes.append(dict(art)), original(art))
        self.bridge._tag_slot(0, slot.getPath(), track('A'))
        self.assertEqual(1, len(writes))
