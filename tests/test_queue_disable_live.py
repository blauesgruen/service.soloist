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
