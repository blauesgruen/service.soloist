"""Spotify volume slider drives Kodi's volume; Soloist's stream stays at 100 %."""

import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

from volume_sync import VolumeSync  # noqa: E402
from audio import PulseRtpAudio  # noqa: E402


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Harness:
    def __init__(self, kodi=100, enabled=True):
        self.kodi = kodi
        self.kodi_sets = []
        self.sent = []
        self.resets = 0
        self.clock = Clock()
        self.enabled = enabled
        self.sync = VolumeSync(lambda: self.kodi, self.set_kodi, self.sent.append,
                               self.reset, enabled=lambda: self.enabled, clock=self.clock)

    def set_kodi(self, value):
        self.kodi = value
        self.kodi_sets.append(value)

    def reset(self):
        self.resets += 1


class VolumeSyncTests(unittest.TestCase):
    def test_app_slider_sets_kodi_and_keeps_stream_full(self):
        h = Harness(kodi=100)
        h.sync.on_soloist_volume(41, active=True)
        self.assertEqual([41], h.kodi_sets)
        self.assertEqual(1, h.resets)
        self.assertEqual([], h.sent)  # no echo back to Spotify

    def test_kodi_change_is_reported_to_spotify(self):
        h = Harness(kodi=100)
        h.sync.on_soloist_volume(41, active=True)
        h.kodi = 60  # remote control in Kodi
        h.clock.now += 1
        h.sync.tick(active=True)
        self.assertEqual([60], h.sent)
        h.sync.on_soloist_volume(60, active=True)  # Soloist echoes our set_volume
        self.assertEqual([41], h.kodi_sets)
        h.clock.now += 1
        h.sync.tick(active=True)
        self.assertEqual([60], h.sent)

    def test_previous_kodi_volume_restored_when_spotify_leaves(self):
        h = Harness(kodi=100)
        h.sync.on_soloist_volume(30, active=True)
        h.sync.tick(active=False)
        self.assertEqual([30, 100], h.kodi_sets)
        h.sync.tick(active=False)
        self.assertEqual([30, 100], h.kodi_sets)

    def test_inactive_or_disabled_does_nothing(self):
        h = Harness(kodi=100)
        h.sync.on_soloist_volume(30, active=False)
        self.assertEqual([], h.kodi_sets)
        h2 = Harness(kodi=100, enabled=False)
        h2.sync.on_soloist_volume(30, active=True)
        h2.sync.tick(active=True)
        self.assertEqual(([], 0), (h2.kodi_sets, h2.resets))

    def test_becoming_active_applies_known_spotify_volume(self):
        h = Harness(kodi=80)
        h.sync.on_soloist_volume(50, active=False)
        h.sync.tick(active=True)
        self.assertEqual([50], h.kodi_sets)
        h.sync.tick(active=False)
        self.assertEqual([50, 80], h.kodi_sets)

    def test_stream_reset_is_rate_limited(self):
        h = Harness()
        h.sync.on_soloist_volume(50, active=True)
        for _ in range(5):
            h.sync.tick(active=True)
        self.assertEqual(1, h.resets)
        h.clock.now += 2.5
        h.sync.tick(active=True)
        self.assertEqual(2, h.resets)

    def test_invalid_values_are_ignored(self):
        h = Harness()
        for value in (None, "40", True, -1, 101, float("nan")):
            h.sync.on_soloist_volume(value, active=True)
        self.assertEqual([], h.kodi_sets)


class StreamResetTests(unittest.TestCase):
    def test_only_streams_on_our_sink_below_full_are_reset(self):
        calls = []
        sinks = [{"index": 0, "name": "alsa_output"}, {"index": 7, "name": None}]
        inputs = [
            {"index": 1, "sink": 7, "volume": {"front-left": {"value_percent": "41%"},
                                               "front-right": {"value_percent": "41%"}}},
            {"index": 2, "sink": 7, "volume": {"front-left": {"value_percent": "100%"}}},
            {"index": 3, "sink": 0, "volume": {"front-left": {"value_percent": "20%"}}},
        ]

        def runner(arguments, **kwargs):
            calls.append(arguments[1:])
            if arguments[-1] == "sinks":
                return SimpleNamespace(returncode=0, stdout=json.dumps(sinks))
            if arguments[-1] == "sink-inputs":
                return SimpleNamespace(returncode=0, stdout=json.dumps(inputs))
            return SimpleNamespace(returncode=0, stdout="")
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None, runner=runner)
        sinks[1]["name"] = audio.sink_name
        audio.module_ids = ["5"]
        self.assertEqual(1, audio.reset_stream_volume())
        self.assertIn(["set-sink-input-volume", "1", "100%"], calls)
        self.assertNotIn(["set-sink-input-volume", "3", "100%"], calls)

    def test_nothing_before_setup(self):
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None,
                              runner=lambda *a, **k: self.fail("pactl called"))
        self.assertEqual(0, audio.reset_stream_volume())


if __name__ == "__main__":
    unittest.main()
