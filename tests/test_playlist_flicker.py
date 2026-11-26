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


def artist_track(letter, artist):
    item = track(letter)
    item['decorations']['creators'] = [{'entity': {
        'uri': 'spotify:artist:' + letter * 22,
        'decorations': {'identity': {'name': artist}}}}]
    return item


class InsertedRowTests(fixtures.NativeQueueFixture):
    def test_upcoming_rows_are_inserted_tagged_previous_via_json(self):
        self.event({'type': 'queue_changed', 'previous': [entry('A')], 'upcoming': [entry('C')]})
        for _ in range(6):
            self.apply_posted()
            self.sync()
        inserts = [params for method, params in self.rpcs if method == 'Playlist.Insert']
        self.assertTrue(any(params['position'] == 0 for params in inserts))  # previous row
        tagged = [item for item in self.playlist.items
                  if item.music_info_tag.values.get('title') == 'Track C']
        self.assertTrue(tagged and tagged[0].label)
        self.assertEqual(self.path, self.playlist.items[self.playlist.position].getPath())

    def test_upcoming_row_is_not_retagged_and_previous_tagged_once(self):
        self.event({'type': 'queue_changed', 'previous': [entry('A')], 'upcoming': [entry('C')]})
        with patch.object(self.bridge, '_tag_slot', wraps=self.bridge._tag_slot) as tag:
            for _ in range(20):
                self.apply_posted()
                self.sync()
            retagged = [call.args[2]['uri'] for call in tag.call_args_list]
        self.assertEqual(1, retagged.count(track('A')['uri']))
        self.assertNotIn(track('C')['uri'], retagged)

    def test_label_matches_kodi_artist_title_format(self):
        slot = fixtures.xbmcgui.ListItem(path='plugin://x')
        self.bridge._apply_slot_tag(slot, 'plugin://x', artist_track('A', 'Band'))
        self.assertEqual('Band - Track A', slot.label)


class PlaylistWindowRefreshTests(fixtures.NativeQueueFixture):
    def insert_once(self):
        """Fill the playlist until stable; one refresh is due at the end."""
        import xbmc
        xbmc.builtins_executed.clear()
        self.event({'type': 'queue_changed', 'previous': [entry('A')], 'upcoming': [entry('C')]})
        for _ in range(20):
            self.apply_posted()
            self.sync()
        return xbmc

    def test_ten_inserts_refresh_the_open_window_only_once(self):
        import xbmc
        xbmc.visible_conditions.add('Window.IsActive(musicplaylist)')
        self.addCleanup(xbmc.visible_conditions.clear)
        xbmc.builtins_executed.clear()
        self.event({'type': 'queue_changed', 'previous': [entry('A')],
                    'upcoming': [entry(x) for x in 'CDEFGHIJKL']})
        for _ in range(40):
            self.apply_posted()
            self.sync()
        self.assertEqual(12, self.playlist.size())
        self.assertEqual(1, xbmc.builtins_executed.count('Container.Refresh'))

    def test_open_playlist_window_is_refreshed_after_insert(self):
        import xbmc
        xbmc.visible_conditions.add('Window.IsActive(musicplaylist)')
        self.addCleanup(xbmc.visible_conditions.clear)
        self.assertIn('Container.Refresh', self.insert_once().builtins_executed)

    def test_no_refresh_when_playlist_window_is_closed(self):
        self.assertNotIn('Container.Refresh', self.insert_once().builtins_executed)

    def test_refresh_also_when_window_is_reported_by_id(self):
        import xbmc
        xbmc.visible_conditions.add('Window.IsActive(10500)')
        self.addCleanup(xbmc.visible_conditions.clear)
        self.assertIn('Container.Refresh', self.insert_once().builtins_executed)
        self.assertTrue(any('Playlist-Fenster offen=True' in m for m in self.messages))

    def test_retagged_rows_after_track_change_refresh_open_window(self):
        import xbmc
        self.insert_once()
        for _ in range(20):
            self.apply_posted()
            self.sync()
        xbmc.visible_conditions.add('Window.IsActive(musicplaylist)')
        self.addCleanup(xbmc.visible_conditions.clear)
        xbmc.builtins_executed.clear()
        # Natural track change: same Kodi rows, new targets.
        self.event({'type': 'track_changed', 'item': track('C')})
        self.event({'type': 'queue_changed', 'previous': [entry('B')], 'upcoming': [entry('D')]})
        for _ in range(20):
            self.apply_posted()
            self.sync()
        self.assertIn('Container.Refresh', xbmc.builtins_executed)
        self.assertTrue(any('neu beschriftet' in m for m in self.messages))

    def test_unchanged_sync_does_not_refresh_window(self):
        import xbmc
        self.insert_once()
        for _ in range(20):
            self.apply_posted()
            self.sync()
        xbmc.visible_conditions.add('Window.IsActive(musicplaylist)')
        self.addCleanup(xbmc.visible_conditions.clear)
        xbmc.builtins_executed.clear()
        for _ in range(10):
            self.event({'type': 'queue_changed', 'previous': [entry('A')], 'upcoming': [entry('C')]})
            self.sync()
        self.assertNotIn('Container.Refresh', xbmc.builtins_executed)

    def test_refresh_when_playlist_is_the_current_window(self):
        import xbmcgui
        xbmcgui.current_window_id = 10500
        self.addCleanup(setattr, xbmcgui, 'current_window_id', 10000)
        self.assertIn('Container.Refresh', self.insert_once().builtins_executed)
        self.assertTrue(any('aktives Fenster=10500' in m for m in self.messages))


class BatchInsertTests(fixtures.NativeQueueFixture):
    def test_all_upcoming_rows_are_inserted_in_one_pass(self):
        self.event({'type': 'queue_changed', 'previous': [],
                    'upcoming': [entry(x) for x in 'CDEFGHIJKL']})
        passes = 0
        while not self.posted and passes < 5:
            self.sync()
            passes += 1
        inserts = [p for m, p in self.posted if m == 'Playlist.Insert']
        self.assertEqual(10, len(inserts))
        self.assertEqual(list(range(1, 11)), [p['position'] for p in inserts])
        self.apply_posted()
        self.sync()  # One settle for the whole batch.
        self.assertIsNone(self.bridge.mutation)
        self.assertEqual(11, len(self.bridge.paths))
        titles = [self.playlist[i].music_info_tag.values['title'] for i in range(11)]
        self.assertEqual(['Track ' + x for x in 'BCDEFGHIJKL'], titles)
