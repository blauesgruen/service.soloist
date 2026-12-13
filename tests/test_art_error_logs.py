"""Clear failure logs and quick retries for overloaded art services (0.3.104)."""

import io
import json
import os
import sys
import tempfile
import time
import unittest
from urllib.error import HTTPError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import fanart  # noqa: E402
import wikidata  # noqa: E402

MBID = "11111111-1111-1111-1111-111111111111"


def http_error(url, code):
    return HTTPError(url, code, "x", {}, None)


class WikidataLogTests(unittest.TestCase):
    def run_chain(self, failing_host, code):
        messages = []

        def opener(request, timeout):
            host = request.full_url.split("/")[2]
            if host == failing_host:
                raise http_error(request.full_url, code)
            reply = {"musicbrainz.org": {"relations": [{"type": "wikidata", "url": {
                "resource": "https://www.wikidata.org/wiki/Q1"}}]}}.get(host, {})
            return io.BytesIO(json.dumps(reply).encode())

        with tempfile.TemporaryDirectory() as temp:
            path = os.path.join(temp, "w.json")
            resolver = wikidata.WikidataPhotoResolver(path, "UA", messages.append, opener=opener,
                                                      musicbrainz_slot=lambda stop: None)
            self.addCleanup(resolver.close)
            resolver.lookup(MBID)
            for _ in range(200):
                if resolver.lookup(MBID) is not None:
                    break
                time.sleep(0.005)
            with open(path) as handle:
                expires = json.load(handle)[MBID]["expires_at"]
        return messages, expires - time.time()

    def test_musicbrainz_busy_names_step_and_retries_in_two_minutes(self):
        messages, remaining = self.run_chain("musicbrainz.org", 503)
        self.assertEqual(["Wikidata-Abfrage fehlgeschlagen (MusicBrainz HTTP 503); "
                          "neuer Versuch in 2 min."], messages)
        self.assertLessEqual(remaining, wikidata.BUSY_RETRY_SECONDS)

    def test_other_error_names_wikidata_and_waits_longer(self):
        messages, remaining = self.run_chain("www.wikidata.org", 403)
        self.assertIn("(Wikidata HTTP 403)", messages[0])
        self.assertGreater(remaining, wikidata.BUSY_RETRY_SECONDS)


class FanartLogTests(unittest.TestCase):
    def test_rejected_key_is_named(self):
        messages = []

        def opener(request, timeout):
            raise http_error(request.full_url, 401)

        with tempfile.TemporaryDirectory() as temp:
            resolver = fanart.FanartResolver(os.path.join(temp, "f.json"),
                                             lambda: "abcdef0123456789", "UA",
                                             messages.append, opener=opener)
            self.addCleanup(resolver.close)
            resolver.lookup(MBID)
            for _ in range(200):
                if resolver.lookup(MBID) is not None:
                    break
                time.sleep(0.005)
        self.assertIn("HTTP 401, API-Schlüssel abgelehnt?", messages[0])


if __name__ == "__main__":
    unittest.main()
