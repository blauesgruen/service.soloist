"""Source quality labels from Soloist's own output (lines as seen on the N2+)."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

from source_quality import SourceQuality, quality_properties  # noqa: E402

TRACK_16 = [  # log 25.11.2026 19:51:32
    "Soloist: I [f:999]     renderer_source: start-> play next track",
    "Soloist: I [f:134] FileStreamer file average bitrate: 868180",
    "Soloist: I [f:347]     codec: flac",
    "Soloist: I [f:348]     bitrate: 700000 bits/s",
    "Soloist: I [f:350]     sample format: 32-bit-float-pcm",
    "Soloist: I [f:129] AudioRendererImpl 0x7fac3b11c0 format [32-bit-float-pcm, 44100 Hz] "
    "driver [stream type default content type music]",
]
TRACK_24 = [  # log 19:53:12
    "Soloist: I [f:134] FileStreamer file average bitrate: 1498210",
    "Soloist: I [f:347]     codec: flac",
    "Soloist: I [f:348]     bitrate: 1400000 bits/s",
    "Soloist: I [f:350]     sample format: 32-bit-float-pcm",
]


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


class ParseTests(unittest.TestCase):
    def feed(self, quality, lines):
        for line in lines:
            quality.feed(line)

    def test_16_and_24_bit_flac(self):
        clock = Clock()
        quality = SourceQuality(clock)
        quality.on_track_changed()
        self.feed(quality, TRACK_16)
        self.assertEqual({"codec": "FLAC", "lossless": True, "bits": 16, "kbps": 868,
                          "rate": 44100}, quality.values())
        clock.now += 100
        quality.on_track_changed()
        self.feed(quality, TRACK_24)
        self.assertEqual(24, quality.values()["bits"])
        self.assertEqual(1498, quality.values()["kbps"])

    def test_prefetched_next_track_waits_for_the_track_change(self):
        clock = Clock()
        quality = SourceQuality(clock)
        quality.on_track_changed()
        self.feed(quality, TRACK_16)
        clock.now += 120  # near the end of the song: Soloist prepares the next one
        self.feed(quality, TRACK_24)
        self.assertEqual(16, quality.values()["bits"])
        quality.on_track_changed()
        self.assertEqual(24, quality.values()["bits"])

    def test_zero_average_and_lossy(self):
        quality = SourceQuality(Clock())
        self.feed(quality, ["Soloist: I [f:134] FileStreamer file average bitrate: 0",
                            "Soloist: I [f:347]     codec: vorbis",
                            "Soloist: I [f:348]     bitrate: 320000 bits/s",
                            "Soloist: I [f:350]     sample format: 32-bit-float-pcm"])
        values = quality.values()
        self.assertEqual("Ogg Vorbis", values["codec"])
        self.assertFalse(values["lossless"])
        self.assertNotIn("bits", values)
        self.assertEqual(320, values["kbps"])

    def test_unrelated_lines_change_nothing(self):
        quality = SourceQuality(Clock())
        quality.feed("Soloist: I [f:30] Create GainCalculator with loudness: -7.9dB")
        quality.feed(None)
        self.assertEqual({}, quality.values())


class PropertyTests(unittest.TestCase):
    def test_lossless_24_bit_played_in_24_bit(self):
        props = quality_properties({"codec": "FLAC", "lossless": True, "bits": 24,
                                    "kbps": 1498, "rate": 44100}, 24)
        self.assertEqual("FLAC · 24 Bit · 44,1 kHz", props["Quality"])
        self.assertEqual("24", props["BitDepth"])
        self.assertEqual("44,1 kHz", props["SampleRate"])
        self.assertEqual("1498 kbit/s", props["Bitrate"])
        self.assertEqual("true", props["Lossless"])

    def test_reduced_output_is_named(self):
        props = quality_properties({"codec": "FLAC", "lossless": True, "bits": 24,
                                    "rate": 44100}, 16)
        self.assertEqual("FLAC · 24 Bit · 44,1 kHz (16 Bit wiedergegeben)", props["Quality"])
        english = quality_properties({"codec": "FLAC", "lossless": True, "bits": 24,
                                      "rate": 44100}, 16, german=False)
        self.assertEqual("FLAC · 24-bit · 44.1 kHz (16-bit playback)", english["Quality"])

    def test_lossy_shows_bitrate(self):
        props = quality_properties({"codec": "Ogg Vorbis", "lossless": False, "kbps": 320,
                                    "rate": 44100}, 24)
        self.assertEqual("Ogg Vorbis · 320 kbit/s · 44,1 kHz", props["Quality"])
        self.assertNotIn("Lossless", props)

    def test_unknown_is_empty(self):
        self.assertEqual({}, quality_properties({}, 24))


class ServiceTests(unittest.TestCase):
    def test_properties_only_while_soloist_is_the_source(self):
        import service
        quality = SourceQuality(Clock())
        quality.on_track_changed()
        for line in TRACK_24:
            quality.feed(line)
        window = mock.Mock()
        state = {"source_quality": quality, "owned": True}
        service._publish_quality_properties(window, state, 24)
        window.setProperty.assert_any_call("Soloist.BitDepth", "24")
        window.reset_mock()
        state["owned"] = False
        service._publish_quality_properties(window, state, 24)
        window.clearProperty.assert_any_call("Soloist.Quality")


if __name__ == "__main__":
    unittest.main()
