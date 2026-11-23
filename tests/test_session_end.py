"""Unservable selections and ended Spotify sessions (0.3.71, device log 14:32)."""

from types import SimpleNamespace

import test_forward_jump as forward
from queue_bridge import PREFIX


class SessionEndTests(forward.ForwardJumpTests):
    def setUp(self):
        super().setUp()
        self.unavailable = []
        self.bridge.notify_unavailable = lambda: self.unavailable.append(True)
        # Device log: Soloist logged out, went idle and inactive; Kodi stopped.
        self.state['owned'] = False
        self.state['av_ready'] = False
        self.state['playback'].update(status='idle', is_active=False)
        self.state['player'] = SimpleNamespace(isPlaying=lambda: False,
                                               getPlayingFile=lambda: '')
        self.bridge.cancel('Kodi-Stopp')

    def grants(self):
        return [self.bridge.window.getProperty(PREFIX + token) for token in self.bridge.entries]

    def test_selection_without_session_revokes_rows_and_notifies_once(self):
        self.bridge.playlist_released = True  # Keep rows to test the rejection.
        first = self.submit(4)
        self.assertFalse(self.response(first)['ok'])
        self.assertTrue(all(not grant for grant in self.grants()))
        self.assertEqual([True], self.unavailable)
        self.assertFalse(any(name.startswith('skip_') for name, _ in self.commands))

    def test_ended_session_removes_only_our_rows(self):
        self.assertEqual(12, self.playlist.size())
        self.bridge.poll_request()
        self.assertEqual(0, self.playlist.size())
        self.assertFalse(self.bridge.entries)
        self.assertTrue(any('eigene Playlist-Einträge entfernt' in m for m in self.messages))

    def test_foreign_rows_are_never_cleared(self):
        self.playlist.items.append(forward.fixtures.xbmcgui.ListItem(path='/music/song.flac'))
        self.bridge.poll_request()
        self.assertEqual(13, self.playlist.size())

    def test_paused_session_keeps_rows_for_stopped_selection(self):
        self.state['playback'].update(status='paused', is_active=True)
        self.bridge.poll_request()
        self.assertEqual(12, self.playlist.size())

    def test_playing_kodi_is_never_touched(self):
        self.state['player'] = SimpleNamespace(isPlaying=lambda: True,
                                               getPlayingFile=lambda: 'pvr://radio')
        self.bridge.poll_request()
        self.assertEqual(12, self.playlist.size())


for _name in [n for n in dir(forward.ForwardJumpTests) if n.startswith('test_')]:
    if _name not in SessionEndTests.__dict__:
        setattr(SessionEndTests, _name, None)


class SessionEndWindowTests(SessionEndTests):
    def test_open_window_is_refreshed_after_clearing(self):
        import xbmc
        xbmc.builtins_executed.clear()
        xbmc.visible_conditions.add('Window.IsActive(musicplaylist)')
        self.addCleanup(xbmc.visible_conditions.clear)
        self.bridge.poll_request()
        self.assertEqual(0, self.playlist.size())
        self.assertIn('Container.Refresh', xbmc.builtins_executed)


for _name in [n for n in dir(SessionEndTests) if n.startswith('test_')]:
    if _name not in SessionEndWindowTests.__dict__:
        setattr(SessionEndWindowTests, _name, None)
