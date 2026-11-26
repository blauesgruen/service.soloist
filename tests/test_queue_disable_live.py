"""Disabling the native queue keeps a valid live stream playing (0.3.92)."""

import json
import os
import sys
import unittest

import test_native_queue as fixtures
from queue_bridge import REQUEST_PROPERTY, result_key

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))
import service  # noqa: E402
import audio  # noqa: E402


class DisableKeepsStreamTests(fixtures.NativeQueueFixture):
    def open_request(self):
        token = "e" * 32
        self.bridge.entries[token] = {"path": "plugin://service.soloist.native/?queue=" + token,
                                      "revision": 1}
        request = {"operation": "f" * 32, "entry": token,
                   "session": self.bridge.session, "revision": 1}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))
        return request

    def result(self, request):
        raw = self.bridge.window.getProperty(result_key(request["operation"]))
        return json.loads(raw) if raw else None

    def test_open_request_is_served_with_the_live_stream(self):
        request = self.open_request()
        self.bridge.disable("Kodi-Playlistfehler RuntimeError")
        result = self.result(request)
        self.assertTrue(result["ok"])
        self.assertEqual(self.state["playback_url"], result["url"])
        self.assertTrue(self.bridge.disabled)
        self.assertTrue(any("mit dem laufenden Stream beantwortet" in m for m in self.messages))

    def test_without_live_playback_the_request_still_fails(self):
        self.state["playback"] = dict(self.state["playback"], status="paused")
        request = self.open_request()
        self.bridge.disable("Kodi-Playlistfehler RuntimeError")
        self.assertFalse(self.result(request)["ok"])




class SummaryTests(unittest.TestCase):
    def test_summary_has_type_message_and_location(self):
        def fail():
            raise RuntimeError("Playlist ownership changed")
        try:
            fail()
        except RuntimeError as error:
            text = service._error_summary(error)
        self.assertIn("RuntimeError (Playlist ownership changed)", text)
        self.assertIn("test_queue_disable_live.py:", text)
        self.assertIn("fail()", text)

    def test_silence_only_after_a_real_stall(self):
        self.assertGreaterEqual(audio.TCP_SILENCE_INTERVAL, 0.2)


if __name__ == "__main__":
    unittest.main()


class NextOnSlowDeviceTests(fixtures.NativeQueueFixture):
    """Kodi moves to the next row before its resolver request arrives (C2)."""

    def test_sync_waits_while_kodi_sits_on_another_row(self):
        from unittest import mock
        self.install_neighbors()
        self.playlist.position = 2  # Next pressed, request not posted yet (guarded by _context)
        self.bridge.dirty = True
        edits = []
        with mock.patch.object(self.bridge, "_remove", side_effect=lambda *a: edits.append(a)), \
                mock.patch.object(self.bridge, "_insert", side_effect=lambda *a: edits.append(a)), \
                mock.patch.object(self.bridge, "_insert_rows", side_effect=lambda *a: edits.append(a)):
            for _ in range(3):
                self.sync()
        self.assertEqual([], edits)
        self.assertFalse(self.bridge.disabled)

    def test_ownership_race_is_transient_not_fatal(self):
        from queue_bridge import PlaylistMoved
        self.install_neighbors()
        self.state["owned"] = False  # Kodi is switching players
        with self.assertRaises(PlaylistMoved):
            self.bridge._remove(0, self.bridge.paths[0])
        self.assertTrue(issubclass(PlaylistMoved, RuntimeError))
        self.assertFalse(self.bridge.disabled)


class RejectedEditTests(fixtures.NativeQueueFixture):
    def test_rejected_playlist_edit_is_transient(self):
        from unittest import mock
        from queue_bridge import PlaylistMoved, SoloistQueueBridge
        real_rpc = SoloistQueueBridge._rpc.__get__(self.bridge)  # fixture replaces _rpc
        with mock.patch("queue_bridge.xbmc.executeJSONRPC",
                        return_value=json.dumps({"error": {"code": -32602}})):
            with self.assertRaises(PlaylistMoved):
                real_rpc("Playlist.Remove", playlistid=0, position=0)
            with self.assertRaises(RuntimeError) as other:
                real_rpc("Player.GetActivePlayers")
        self.assertNotIsInstance(other.exception, PlaylistMoved)


class LeftoverRowsTests(fixtures.NativeQueueFixture):
    """Kodi keeps old own rows after an update; the new session fills anyway."""

    def add_leftover(self, path):
        import xbmcgui
        self.playlist.items.insert(0, xbmcgui.ListItem(path=path))
        self.playlist.position = 1

    def test_leftover_own_row_is_adopted_and_queue_filled(self):
        from test_native_queue import queue_event
        self.add_leftover("plugin://service.soloist.native/?queue=" + "b" * 32 + "&session=old")
        self.bridge.paths = []
        self.event(queue_event())
        for _ in range(6):
            self.apply_posted()
            self.sync()
        self.assertTrue(any("verbliebene eigene Playlist-Zeile" in m for m in self.messages))
        self.assertEqual(3, self.playlist.size())  # previous, current, next
        self.assertEqual(self.path, self.playlist.items[self.playlist.position].getPath())

    def test_foreign_rows_are_left_alone(self):
        from test_native_queue import queue_event
        self.add_leftover("/storage/music/song.flac")
        self.bridge.paths = []
        self.event(queue_event())
        for _ in range(4):
            self.apply_posted()
            self.sync()
        self.assertEqual(2, self.playlist.size())
        self.assertFalse(any("verbliebene eigene" in m for m in self.messages))
