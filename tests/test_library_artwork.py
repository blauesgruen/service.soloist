"""Kodi music-library artist artwork lookup and cache behavior."""

import json
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service.soloist.native"))

from library_artwork import LibraryArtworkResolver


MBID_A = "11111111-1111-4111-8111-111111111111"
MBID_B = "22222222-2222-4222-8222-222222222222"


def response(artists, total=None):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
        "limits": {"start": 0, "end": 25, "total": len(artists) if total is None else total},
        "artists": artists,
    }})


class LibraryArtworkResolverTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.logs = []
        self.sequence = 0
        self.resolver = LibraryArtworkResolver(self.execute, self.logs.append)
        self.addCleanup(self.resolver.close)

    def execute(self, raw):
        request = json.loads(raw)
        self.calls.append(request)
        return self.reply

    def resolve(self, artists, name="A Name", mbid=None, total=None):
        self.reply = response(artists, total)
        self.sequence += 1
        uri = "spotify:artist:{:022d}".format(self.sequence)
        self.calls.clear()
        self.assertIsNone(self.resolver.lookup_or_queue(uri, name, mbid))
        self.wait_for_call()
        return self.resolver.lookup_or_queue(uri, name, mbid)

    def wait_for_call(self):
        deadline = time.monotonic() + 1.0
        while not self.calls and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertTrue(self.calls, "worker did not call the JSON-RPC callback")
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            with self.resolver._lock:
                if not self.resolver._pending:
                    return
            time.sleep(0.005)
        self.fail("worker did not finish")

    def test_exact_name_uses_direct_or_nested_fanart(self):
        direct = {"artist": "A Name", "fanart": "image://direct"}
        self.assertEqual("image://direct", self.resolve([direct]))
        self.assertEqual("AudioLibrary.GetArtists", self.calls[0]["method"])
        params = self.calls[0]["params"]
        self.assertEqual(False, params["albumartistsonly"])
        self.assertEqual({"field": "artist", "operator": "is", "value": "A Name"},
                         params["filter"])
        self.assertEqual(["musicbrainzartistid", "fanart", "thumbnail", "art",
                          "description", "genre", "formed", "born"], params["properties"])
        self.assertEqual({"start": 0, "end": 25}, params["limits"])

        self.calls.clear()
        nested = {"artist": "A Name", "art": {"fanart": "image://nested"}}
        self.assertEqual("image://nested", self.resolve([nested]))

    def test_multiple_exact_names_require_one_matching_mbid(self):
        rows = [
            {"artist": "A Name", "musicbrainzartistid": [MBID_A], "fanart": "image://a"},
            {"artist": "A Name", "musicbrainzartistid": [MBID_B], "fanart": "image://b"},
        ]
        self.assertIsNone(self.resolve(rows))
        self.assertEqual("image://b", self.resolve(rows, mbid=MBID_B))

    def test_unique_name_without_mbid_falls_back_but_conflicting_mbid_rejects(self):
        self.assertEqual("image://ok", self.resolve([{"artist": "A Name", "fanart": "image://ok"}],
                                                       mbid=MBID_A))
        self.calls.clear()
        self.assertIsNone(self.resolve([{"artist": "A Name", "musicbrainzartistid": [MBID_B],
                                         "fanart": "image://wrong"}], mbid=MBID_A))

    def test_malformed_library_id_is_not_treated_as_missing_id(self):
        self.assertIsNone(self.resolve([{
            "artist": "A Name", "musicbrainzartistid": ["invalid"],
            "fanart": "image://wrong",
        }], mbid=MBID_A))

    def test_casefold_nfkc_matches_exact_normalized_artist_name(self):
        self.assertEqual("image://ok", self.resolve([{"artist": "Ａ NAME", "fanart": "image://ok"}],
                                                       name="a name"))
        self.calls.clear()
        self.assertIsNone(self.resolve([{"artist": "A Name (Live)", "fanart": "image://wrong"}]))

    def test_ambiguous_over_limit_invalid_and_bad_art_return_no_image(self):
        self.assertIsNone(self.resolve([
            {"artist": "A Name", "fanart": "image://a"},
            {"artist": "A Name", "fanart": "image://b"},
        ]))
        self.calls.clear()
        self.assertIsNone(self.resolve([], total=26))
        self.calls.clear()
        self.assertIsNone(self.resolve([], total=1))
        self.calls.clear()
        self.assertIsNone(self.resolve([{"artist": "A Name", "fanart": "bad\nart"}]))
        self.assertIsNone(self.resolve([{"artist": "A Name", "fanart": "x" * 8193}]))

    def test_rpc_errors_are_short_cached_and_logs_contain_no_artist_data(self):
        self.reply = json.dumps({"jsonrpc": "2.0", "id": 1,
                                 "error": {"code": -32100, "message": "failure"}})
        uri = "spotify:artist:0123456789012345678901"
        self.assertIsNone(self.resolver.lookup_or_queue(uri, "Sensitive Artist"))
        self.wait_for_call()
        self.assertTrue(any("jsonrpc_-32100" in line for line in self.logs))
        self.assertNotIn("Sensitive Artist", "".join(self.logs))
        call_count = len(self.calls)
        self.assertIsNone(self.resolver.lookup_or_queue(uri, "Sensitive Artist"))
        self.assertEqual(call_count, len(self.calls))

    def test_empty_artist_uri_is_allowed_and_oversized_response_is_rejected(self):
        self.reply = response([{"artist": "Name Only", "fanart": "image://ok"}])
        self.assertIsNone(self.resolver.lookup_or_queue("", "Name Only"))
        self.wait_for_call()
        self.assertEqual("image://ok", self.resolver.lookup_or_queue("", "Name Only"))

        self.calls.clear()
        self.resolver = LibraryArtworkResolver(lambda _raw: " " * (512 * 1024 + 1),
                                               self.logs.append)
        self.addCleanup(self.resolver.close)
        self.assertIsNone(self.resolver.lookup_or_queue("", "Large"))
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            with self.resolver._lock:
                if not self.resolver._pending:
                    break
            time.sleep(0.005)
        self.assertTrue(any("oversized_or_invalid_response" in line for line in self.logs))

    def test_stale_value_is_returned_during_refresh_and_close_discards_result(self):
        entered = threading.Event()
        gate = threading.Event()
        self.reply = response([{"artist": "A Name", "fanart": "image://old"}])
        self.assertIsNone(self.resolver.lookup_or_queue("u", "A Name"))
        self.wait_for_call()
        self.assertEqual("image://old", self.resolver.lookup_or_queue("u", "A Name"))
        with self.resolver._lock:
            self.resolver._cache[("u", "a name", "")] = (
                {"fanart": "image://old", "thumb": None, "clearlogo": None},
                time.monotonic() - 1,
            )

        def blocked(_raw):
            entered.set()
            gate.wait(1)
            return response([{"artist": "A Name", "fanart": "image://new"}])

        self.resolver.execute_jsonrpc = blocked
        self.assertEqual("image://old", self.resolver.lookup_or_queue("u", "A Name"))
        self.assertTrue(entered.wait(1), "refresh did not reach the callback")
        self.assertFalse(self.resolver.close())
        gate.set()
        self.assertTrue(self.resolver.close())
        with self.resolver._lock:
            self.assertEqual("image://old",
                             self.resolver._cache[("u", "a name", "")][0]["fanart"])


if __name__ == "__main__":
    unittest.main()
