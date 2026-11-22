"""Native library fanart follows the current track through all handoffs."""

import json
from types import SimpleNamespace
from unittest.mock import patch

import test_native_queue as fixtures
from test_native_queue import track
from audio import kodi_music_item, music_item_revision
from service import (_artist_fanart_for_item, _refresh_library_artwork,
                     _open_soloist_stream, _apply_musicbrainz_result, _recover_stalled_kodi_stream)
from stream import resolve
import xbmcgui
import xbmcplugin


def artist_track(letter, artist):
    item = track(letter)
    item['decorations']['creators'] = [{'entity': {
        'uri': 'spotify:artist:' + artist * 22,
        'decorations': {'identity': {'name': 'Artist ' + artist}},
    }}]
    return item


class ArtistArtworkIntegrationTests(fixtures.NativeQueueFixture):
    def configure_cache(self):
        self.cache = {}
        self.state['library_artwork'] = SimpleNamespace(
            lookup_or_queue=lambda uri, name, mbid=None: self.cache.get(uri))
        self.bridge.artist_fanart = lambda item, mbids: _artist_fanart_for_item(
            self.state, item, mbids)
        self.updates = []
        self.state['player'].updateInfoTag = self.updates.append
        self.audio = SimpleNamespace(playback_url=self.source)

    def test_mapper_keeps_cover_and_clears_previous_fanart(self):
        item = artist_track('B', 'A')
        item['decorations']['visual_identity'] = {'cover': [
            {'url': 'https://i.scdn.co/image/cover', 'size': 'large'}]}
        tag = kodi_music_item({'item': item}, self.source, xbmcgui.ListItem,
                              artist_fanart='/library/artist-a.jpg')
        self.assertEqual('https://i.scdn.co/image/cover', tag.art['thumb'])
        self.assertEqual('/library/artist-a.jpg', tag.art['fanart'])
        kodi_music_item({'item': artist_track('C', 'B')}, self.source,
                        lambda **kwargs: tag)
        self.assertEqual('', tag.art['fanart'])
        self.assertEqual('', tag.art['thumb'])

    def test_initial_payload_and_resolver_use_same_fanart_revision(self):
        item = artist_track('B', 'A')
        self.state['playback']['item'] = item
        tag = kodi_music_item({'item': item}, self.source, xbmcgui.ListItem,
                              artist_fanart='/library/a.jpg')
        _open_soloist_stream(self.state, self.source, tag, {}, '/library/a.jpg')
        key = self.state['stream_request_key']
        payload = json.loads(self.bridge.window.getProperty(key))
        self.assertEqual('/library/a.jpg', payload['artist_fanart'])
        xbmcplugin.resolved.clear()
        resolve(7, '?request=' + key.rsplit('.', 1)[1])
        self.assertTrue(xbmcplugin.resolved[-1][1])
        self.assertEqual('/library/a.jpg', xbmcplugin.resolved[-1][2].art['fanart'])
        self.assertEqual(music_item_revision(item, {}, '/library/a.jpg'),
                         self.bridge.window.getProperty(key + '.ready'))
        self.assertEqual(self.state['info_tag_revision'],
                         self.bridge.window.getProperty(key + '.ready'))

    def test_late_old_artist_result_never_replaces_current_artist(self):
        self.configure_cache()
        self.state['playback']['item'] = artist_track('C', 'B')
        self.cache['spotify:artist:' + 'A' * 22] = '/old-artist.jpg'
        _refresh_library_artwork(self.audio, self.state, None)
        self.assertEqual('', self.updates[-1].art['fanart'])
        self.cache['spotify:artist:' + 'B' * 22] = '/current-artist.jpg'
        _refresh_library_artwork(self.audio, self.state, None)
        self.assertEqual('/current-artist.jpg', self.updates[-1].art['fanart'])
        count = len(self.updates)
        _refresh_library_artwork(self.audio, self.state, None)
        self.assertEqual(count, len(self.updates))

    def test_unknown_next_artist_clears_previous_background(self):
        self.configure_cache()
        self.state['playback']['item'] = artist_track('B', 'A')
        self.cache['spotify:artist:' + 'A' * 22] = '/artist-a.jpg'
        _refresh_library_artwork(self.audio, self.state, None)
        self.assertEqual('/artist-a.jpg', self.updates[-1].art['fanart'])
        self.state['playback']['item'] = artist_track('C', 'B')
        _refresh_library_artwork(self.audio, self.state, None)
        self.assertEqual('', self.updates[-1].art['fanart'])

    def test_refresh_does_not_change_a_foreign_player(self):
        self.configure_cache()
        self.state['playback']['item'] = artist_track('B', 'A')
        self.cache['spotify:artist:' + 'A' * 22] = '/artist-a.jpg'
        self.state['player'].getPlayingFile = lambda: 'pvr://radio/other'
        _refresh_library_artwork(self.audio, self.state, None)
        self.assertEqual([], self.updates)
        self.assertIsNotNone(self.state['pending_info_tag'])

    def test_art_refresh_waits_for_resolver_and_av(self):
        self.configure_cache()
        self.state['playback']['item'] = artist_track('B', 'A')
        self.cache['spotify:artist:' + 'A' * 22] = '/artist-a.jpg'
        self.bridge.reader_deadline = self.now + 10
        _refresh_library_artwork(self.audio, self.state, None)
        self.assertEqual([], self.updates)
        self.bridge.reader_deadline = None
        self.state['av_ready'] = False
        _refresh_library_artwork(self.audio, self.state, None)
        self.assertEqual([], self.updates)

    def test_musicbrainz_completion_preserves_current_library_fanart(self):
        self.configure_cache()
        item = artist_track('B', 'A')
        self.state['playback']['item'] = item
        uri = 'spotify:artist:' + 'A' * 22
        self.cache[uri] = '/artist-a.jpg'
        mbid = '11111111-1111-1111-1111-111111111111'
        resolver = SimpleNamespace(lookup_or_queue=lambda artist_uri, name: mbid)
        _apply_musicbrainz_result((uri, mbid), resolver, self.audio, self.state)
        self.assertEqual('/artist-a.jpg', self.updates[-1].art['fanart'])
        self.assertEqual([mbid], self.updates[-1].music_info_tag.values['musicbrainzartistid'])

    def test_queue_slot_retag_clears_old_fanart_and_payload_preserves_it(self):
        self.install_neighbors()
        path = self.bridge.paths[-1]
        self.bridge.artist_fanart = lambda item, mbids: (
            '/artist-c.jpg' if item == track('C') else '')
        self.bridge._tag_slot(2, path, track('C'))
        self.assertEqual('/artist-c.jpg', self.playlist[2].art['fanart'])
        self.bridge._tag_slot(2, path, track('D'))
        self.assertEqual('', self.playlist[2].art['fanart'])
        self.state['playback']['item'] = track('C')
        self.assertEqual('/artist-c.jpg', self.bridge._actual_payload()['artist_fanart'])

    def test_stall_recovery_keeps_current_fanart_and_ids_in_initial_payload(self):
        self.configure_cache()
        item = artist_track('B', 'A')
        self.state['playback']['item'] = item
        self.cache['spotify:artist:' + 'A' * 22] = '/artist-a.jpg'
        mbid = '11111111-1111-1111-1111-111111111111'
        self.state['musicbrainz_resolver'] = SimpleNamespace(
            lookup_or_queue=lambda uri, name: mbid)
        self.state['player'].suppress_next = lambda name: None
        self.state['player'].stop = lambda: None
        self.state['player'].isPlaying = lambda: False
        self.audio.close_tcp_clients = lambda reason: None
        with patch('service._open_soloist_stream') as reopen:
            _recover_stalled_kodi_stream(self.audio, self.state, self.state['playback'])
        args = reopen.call_args.args
        self.assertEqual({'spotify:artist:' + 'A' * 22: mbid}, args[3])
        self.assertEqual('/artist-a.jpg', args[4])
        self.assertEqual('/artist-a.jpg', args[2].art['fanart'])

    def test_control_characters_do_not_enter_artwork_handoff(self):
        for value in ('bad\nart', 'bad\x7fart', 'bad\x85art'):
            tag = kodi_music_item({'item': track('B')}, self.source, xbmcgui.ListItem,
                                  artist_fanart=value)
            self.assertEqual('', tag.art['fanart'])
            key = 'service.soloist.native.stream.' + 'c' * 32
            self.bridge.window.setProperty(key, json.dumps({
                'item': track('B'), 'url': self.source, 'artist_fanart': value}))
            xbmcplugin.resolved.clear()
            resolve(7, '?request=' + 'c' * 32)
            self.assertFalse(xbmcplugin.resolved[-1][1])

    def test_fanart_change_alone_changes_metadata_revision(self):
        self.assertNotEqual(music_item_revision(track('B'), {}, ''),
                            music_item_revision(track('B'), {}, '/artist.jpg'))
