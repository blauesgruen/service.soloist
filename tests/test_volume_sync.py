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
        self.neutral_resets = 0
        self.clock = Clock()
        self.enabled = enabled
        self.sync = VolumeSync(lambda: self.kodi, self.set_kodi, self.sent.append,
                               self.reset, enabled=lambda: self.enabled, clock=self.clock)

    def set_kodi(self, value):
        self.kodi = value
        self.kodi_sets.append(value)

    def reset(self, neutral=False):
        if neutral:
            self.neutral_resets += 1
        else:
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


class StreamCompensationTests(unittest.TestCase):
    def make(self, stream_value, rtp_value=65536):
        self.calls = []
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None, runner=self.runner)
        audio.module_ids = ["21", "22"]  # null sink, rtp sender
        self.sinks = [{"index": 0, "name": "alsa_output"},
                      {"index": 7, "name": audio.sink_name}]
        self.inputs = [
            {"index": 1, "sink": 7, "volume": {"front-left": {"value": stream_value},
                                               "front-right": {"value": stream_value}}},
            {"index": 3, "sink": 0, "volume": {"front-left": {"value": 1000}}},
        ]
        self.outputs = [
            {"index": 4, "owner_module": "22", "volume": {"front-left": {"value": rtp_value},
                                                          "front-right": {"value": rtp_value}}},
            {"index": 5, "owner_module": "9", "volume": {"mono": {"value": 65536}}},
        ]
        return audio

    def runner(self, arguments, **kwargs):
        self.calls.append(arguments[1:])
        data = {"sinks": self.sinks, "sink-inputs": self.inputs,
                "source-outputs": self.outputs}.get(arguments[-1])
        return SimpleNamespace(returncode=0, stdout=json.dumps(data) if data is not None else "")

    def test_inverse_gain_on_rtp_stream_soloist_stream_untouched(self):
        audio = self.make(26629)  # app ~41 %, -23.47 dB
        gain = audio.compensate_stream_volume()
        self.assertEqual(65536 * 65536 // 26629, gain)
        self.assertIn(["set-source-output-volume", "4", str(gain)], self.calls)
        self.assertFalse(any(c[0] == "set-sink-input-volume" for c in self.calls))
        self.assertFalse(any(c[:2] == ["set-source-output-volume", "5"] for c in self.calls))

    def test_full_volume_needs_no_change(self):
        audio = self.make(65536, rtp_value=65536)
        self.assertEqual(65536, audio.compensate_stream_volume())
        self.assertFalse(any(c[0].startswith("set-") for c in self.calls))

    def test_muted_or_missing_stream_leaves_gain(self):
        audio = self.make(0)
        self.assertIsNone(audio.compensate_stream_volume())
        self.assertFalse(any(c[0].startswith("set-") for c in self.calls))

    def test_nothing_before_setup(self):
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None,
                              runner=lambda *a, **k: self.fail("pactl called"))
        self.assertIsNone(audio.compensate_stream_volume())


if __name__ == "__main__":
    unittest.main()


class FollowUpTests(unittest.TestCase):
    def test_compensation_rechecked_shortly_after_app_change(self):
        h = Harness()
        h.sync.on_soloist_volume(45, active=True)
        self.assertEqual(1, h.resets)
        h.clock.now += 0.35
        h.sync.tick(active=True)
        self.assertEqual(2, h.resets)

    def test_kodi_rounding_does_not_echo(self):
        h = Harness()
        h.sync.on_soloist_volume(45, active=True)
        h.kodi = 44
        h.clock.now += 1
        h.sync.tick(active=True)
        self.assertEqual([], h.sent)


class SafetyTests(unittest.TestCase):
    def test_gain_follows_soloist_even_when_kodi_does_not_play_it(self):
        h = Harness()
        h.sync.tick(active=False, running=True)
        self.assertEqual(1, h.resets)
        self.assertEqual([], h.kodi_sets)

    def test_disabled_holds_gain_neutral_once(self):
        h = Harness(enabled=False)
        for _ in range(3):
            h.sync.tick(active=True, running=True)
        self.assertEqual((0, 1), (h.resets, h.neutral_resets))
        h.enabled = True
        h.sync.tick(active=True, running=True)
        h.enabled = False
        h.sync.tick(active=True, running=True)
        self.assertEqual(2, h.neutral_resets)

    def test_nothing_while_soloist_stopped(self):
        h = Harness()
        h.sync.tick(active=False, running=False)
        self.assertEqual((0, 0), (h.resets, h.neutral_resets))


class NeutralGainTests(unittest.TestCase):
    def test_neutral_sets_rtp_stream_to_unity(self):
        calls = []
        outputs = [{"index": 4, "owner_module": "22",
                    "volume": {"front-left": {"value": 1500000}}}]

        def runner(arguments, **kwargs):
            calls.append(arguments[1:])
            if arguments[-1] == "source-outputs":
                return SimpleNamespace(returncode=0, stdout=json.dumps(outputs))
            return SimpleNamespace(returncode=0, stdout="")
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None, runner=runner)
        audio.module_ids = ["21", "22"]
        self.assertEqual(65536, audio.compensate_stream_volume(neutral=True))
        self.assertIn(["set-source-output-volume", "4", "65536"], calls)
        self.assertFalse(any(c[-1] in ("sinks", "sink-inputs") for c in calls))
