"""Slow Kodi Window polls are summarised once a minute, not logged per poll."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import queue_bridge  # noqa: E402


class SlowPollTests(unittest.TestCase):
    def make(self):
        bridge = queue_bridge.SoloistQueueBridge.__new__(queue_bridge.SoloistQueueBridge)
        bridge.lines = []
        bridge.log = bridge.lines.append
        return bridge

    def test_first_slow_poll_is_logged_then_bundled(self):
        bridge = self.make()
        bridge._note_slow_request_poll(10.0, 101.6)
        self.assertEqual(1, len(bridge.lines))
        self.assertIn("1 langsame", bridge.lines[0])
        for second, ms in ((11.0, 120.0), (30.0, 180.4), (69.0, 105.0)):
            bridge._note_slow_request_poll(second, ms)
        self.assertEqual(1, len(bridge.lines))
        bridge._note_slow_request_poll(70.5, 110.0)
        self.assertEqual(2, len(bridge.lines))
        self.assertIn("4 langsame", bridge.lines[1])
        self.assertIn("längste 180.4ms", bridge.lines[1])

    def test_fast_polls_are_not_counted(self):
        bridge = self.make()
        bridge.window = mock.Mock(**{"getProperty.return_value": ""})
        bridge._request_value()
        self.assertEqual([], bridge.lines)


if __name__ == "__main__":
    unittest.main()
