"""Skin song clock: Soloist's own position anchor, never Kodi's stream clock."""

import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "stubs"))
sys.path.insert(0, str(ROOT / "service.soloist.native"))

import service  # noqa: E402


def playback(status="playing", position_ms=65000, speed=1.0, duration_ms=200000, age_ms=0):
    item = {"decorations": {"playback": {"duration_ms": duration_ms}}}
    return {"status": status, "item": item, "position": {
        "position_ms": position_ms, "speed": speed,
        "timestamp_ms": time.time() * 1000 - age_ms}}


class TimePropertyTests(unittest.TestCase):
    def test_playing_song_exposes_kodi_style_values(self):
        values = service.soloist_time_properties(playback(), True)
        self.assertEqual("true", values["Active"])
        self.assertEqual("playing", values["Status"])
        self.assertEqual("01:05", values["Time"])
        self.assertEqual("65", values["TimeSeconds"])
        self.assertEqual("03:20", values["Duration"])
        self.assertEqual("200", values["DurationSeconds"])
        self.assertEqual("02:15", values["Remaining"])
        self.assertEqual("135", values["RemainingSeconds"])
        self.assertEqual("32", values["Progress"])

    def test_position_advances_from_anchor_and_stops_when_paused(self):
        running = service.soloist_time_properties(playback(age_ms=3000), True)
        self.assertEqual("68", running["TimeSeconds"])
        paused = service.soloist_time_properties(
            playback(status="paused", speed=0.0, age_ms=3000), True)
        self.assertEqual("65", paused["TimeSeconds"])

    def test_position_never_exceeds_duration_and_long_tracks_use_hours(self):
        values = service.soloist_time_properties(
            playback(position_ms=4000000, duration_ms=3700000), True)
        self.assertEqual("1:01:40", values["Time"])
        self.assertEqual("100", values["Progress"])
        self.assertEqual("00:00", values["Remaining"])

    def test_unknown_duration_leaves_dependent_values_empty(self):
        values = service.soloist_time_properties(playback(duration_ms=None), True)
        self.assertEqual("01:05", values["Time"])
        for name in ("Duration", "Remaining", "Progress"):
            self.assertNotIn(name, values)

    def test_inactive_source_clears_everything(self):
        self.assertEqual({}, service.soloist_time_properties(playback(), False))
        self.assertEqual({}, service.soloist_time_properties(playback(status="idle"), True))

    def test_publish_sets_only_changes_and_clears_on_stop(self):
        class Window:
            def __init__(self):
                self.values, self.calls = {}, 0
            def setProperty(self, key, value):
                self.values[key] = value; self.calls += 1
            def clearProperty(self, key):
                self.values.pop(key, None); self.calls += 1
        window, state = Window(), {"owned": True, "playback": playback(speed=0.0)}
        service._publish_time_properties(window, state)
        self.assertEqual("01:05", window.values["Soloist.Time"])
        # Metis reads Window(Home).Property(soloist.elapsed).
        self.assertEqual("01:05", window.values["Soloist.Elapsed"])
        calls = window.calls
        service._publish_time_properties(window, state)
        self.assertEqual(calls, window.calls)
        state["owned"] = False
        service._publish_time_properties(window, state)
        self.assertEqual({}, window.values)


if __name__ == "__main__":
    unittest.main()
