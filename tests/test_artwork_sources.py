"""0.3.106: Kodi's empty artist answer is a miss; image sources are logged."""

import json
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import service  # noqa: E402
from library_artwork import LibraryArtworkResolver  # noqa: E402


class EmptyLibraryAnswerTests(unittest.TestCase):
    def test_missing_artists_key_is_a_miss_not_an_error(self):
        logs = []
        reply = json.dumps({"jsonrpc": "2.0", "id": 1,
                            "result": {"limits": {"start": 0, "end": 0, "total": 0}}})
        resolver = LibraryArtworkResolver(lambda raw: reply, logs.append)
        self.addCleanup(resolver.close)
        uri = "spotify:artist:" + "A" * 22
        self.assertIsNone(resolver.lookup_art_or_queue(uri, "Not In Library"))
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            with resolver._lock:
                if not resolver._pending:
                    break
            time.sleep(0.005)
        self.assertEqual({}, resolver.lookup_art_or_queue(uri, "Not In Library"))
        self.assertEqual([], logs)


class SourceSummaryTests(unittest.TestCase):
    def test_source_names(self):
        self.assertEqual("Wikidata", service._source_state(
            (("Bibliothek", ""), ("fanart.tv", ""), ("Wikidata", "https://w/p"))))
        self.assertEqual("keins (Bibliothek leer, fanart.tv offen)", service._source_state(
            (("Bibliothek", ""), ("fanart.tv", None), ("Wikidata", "https://w/p"))))
        self.assertEqual("keins (Bibliothek leer, fanart.tv leer)", service._source_state(
            (("Bibliothek", ""), ("fanart.tv", ""))))

    def test_summary_logged_once_per_change(self):
        class Window:
            def setProperty(self, *a):
                pass

            def clearProperty(self, *a):
                pass
        logs = []
        uri = "spotify:artist:" + "B" * 22
        state = {"owned": True, "debug_log": logs.append,
                 "playback": {"item": {"decorations": {"creators": [{"entity": {
                     "uri": uri, "decorations": {"identity": {"name": "Band"}}}}]}}}}
        service._publish_artist_properties(Window(), state)
        service._publish_artist_properties(Window(), state)
        self.assertEqual(1, len(logs))
        self.assertIn("Künstler=Band", logs[0])


if __name__ == "__main__":
    unittest.main()
