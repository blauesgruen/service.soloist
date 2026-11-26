"""Leftover own rows are cleared before Player.Open (LibreELEC/Odroid C2, 0.3.94)."""

import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import xbmc  # noqa: E402
import service  # noqa: E402


def row(path):
    return SimpleNamespace(getPath=lambda: path)


class LeftoverPlaylistTests(unittest.TestCase):
    def setUp(self):
        xbmc.PlayList.items = []
        self.addCleanup(lambda: setattr(xbmc.PlayList, "items", []))

    def state(self, playing=False):
        player = SimpleNamespace(isPlaying=lambda: playing)
        return {"player": player, "debug_logging_enabled": lambda: False}

    def test_only_own_rows_are_cleared(self):
        xbmc.PlayList.items = [row("plugin://service.soloist.native/?queue=" + "b" * 32),
                               row("plugin://service.soloist.native/?request=" + "c" * 32)]
        self.assertTrue(service._clear_own_leftover_playlist(self.state()))
        self.assertEqual([], xbmc.PlayList.items)

    def test_foreign_rows_stay(self):
        xbmc.PlayList.items = [row("plugin://service.soloist.native/?queue=" + "b" * 32),
                               row("/storage/music/song.flac")]
        self.assertFalse(service._clear_own_leftover_playlist(self.state()))
        self.assertEqual(2, len(xbmc.PlayList.items))

    def test_nothing_while_kodi_plays(self):
        xbmc.PlayList.items = [row("plugin://service.soloist.native/?queue=" + "b" * 32)]
        self.assertFalse(service._clear_own_leftover_playlist(self.state(playing=True)))
        self.assertEqual(1, len(xbmc.PlayList.items))

    def test_empty_playlist_untouched(self):
        self.assertFalse(service._clear_own_leftover_playlist(self.state()))


if __name__ == "__main__":
    unittest.main()
