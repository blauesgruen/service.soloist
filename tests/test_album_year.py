"""Album year from Soloist's metadata when present (0.3.105)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import audio  # noqa: E402
import xbmcgui  # noqa: E402


def event(album_decorations):
    return {"item": {"uri": "spotify:track:" + "T" * 22, "decorations": {
        "identity": {"name": "Song"},
        "creators": [{"entity": {"uri": "spotify:artist:" + "A" * 22,
                                 "decorations": {"identity": {"name": "Band"}}}}],
        "parent": {"entity": {"uri": "spotify:album:" + "B" * 22,
                              "decorations": album_decorations}},
    }}}


def tag(album_decorations, logger=None):
    item = audio.kodi_music_item(event(album_decorations), "tcp://127.0.0.1:1",
                                 xbmcgui.ListItem, diagnostic_logger=logger)
    return item.getMusicInfoTag().values


class AlbumYearTests(unittest.TestCase):
    def test_album_and_year_from_release_date(self):
        values = tag({"identity": {"name": "Album"}, "release": {"date": "2008-05-05"}})
        self.assertEqual("Album", values["album"])
        self.assertEqual(2008, values["year"])

    def test_year_formats(self):
        for value, year in (("2008", 2008), ("2008-05", 2008), (1999, 1999)):
            self.assertEqual(year, audio.release_year({"release_date": value}))

    def test_missing_or_invalid_date_sets_no_year(self):
        self.assertNotIn("year", tag({"identity": {"name": "Album"}}))
        self.assertIsNone(audio.release_year({"release_date": "unknown"}, {"date": 0}))

    def test_diagnostic_logs_field_names_not_values_once(self):
        audio._last_field_signature[0] = None
        lines = []
        decorations = {"identity": {"name": "Secret Album"}, "release": {"date": "2008"}}
        tag(decorations, lines.append)
        tag(decorations, lines.append)
        fields = [line for line in lines if line.startswith("Soloist-Titelfelder")]
        self.assertEqual(1, len(fields))
        self.assertIn("'release': {'date': None}", fields[0])
        self.assertIn("Jahr=2008", fields[0])
        self.assertNotIn("Secret Album", fields[0])


if __name__ == "__main__":
    unittest.main()
