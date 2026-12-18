"""Soloist.ArtistImage / Soloist.ArtistLogo from fanart.tv (0.3.102)."""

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
import service  # noqa: E402

MBID_A = "11111111-1111-1111-1111-111111111111"
MBID_B = "22222222-2222-2222-2222-222222222222"


def item(uri, name):
    return {"decorations": {"creators": [
        {"entity": {"uri": uri, "decorations": {"identity": {"name": name}}}},
        {"entity": {"uri": "spotify:artist:" + "Z" * 22,
                    "decorations": {"identity": {"name": "Featured"}}}},
    ]}}


class FakeMusicBrainz:
    def __init__(self, mbids):
        self.mbids = mbids

    def lookup_or_queue(self, uri, name):
        return self.mbids.get(uri)


class FakeFanart:
    def __init__(self, art):
        self.art = art

    def lookup(self, mbid):
        return self.art.get(mbid)


class FakeWindow:
    def __init__(self):
        self.properties = {}
        self.changes = []

    def setProperty(self, key, value):
        self.properties[key] = value
        self.changes.append(("set", key, value))

    def clearProperty(self, key):
        self.properties.pop(key, None)
        self.changes.append(("clear", key))


URI_A = "spotify:artist:" + "A" * 22
URI_B = "spotify:artist:" + "B" * 22


class PickImageTests(unittest.TestCase):
    def test_hd_logo_first_most_likes_wins(self):
        data = {"musiclogo": [{"url": "https://x/old.png", "likes": "99"}],
                "hdmusiclogo": [{"url": "https://x/a.png", "likes": "2"},
                                {"url": "https://x/b.png", "likes": "7"},
                                {"url": "http://insecure/c.png", "likes": "50"}]}
        self.assertEqual("https://x/b.png", fanart.pick_image(data, fanart.LOGO_TYPES))

    def test_fallback_to_musiclogo_and_first_without_likes(self):
        data = {"musiclogo": [{"url": "https://x/1.png"}, {"url": "https://x/2.png"}]}
        self.assertEqual("https://x/1.png", fanart.pick_image(data, fanart.LOGO_TYPES))
        self.assertEqual("", fanart.pick_image({}, fanart.PHOTO_TYPES))


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = os.path.join(self.temp.name, "fanart.json")
        self.requests = []
        self.response = {"hdmusiclogo": [{"url": "https://f/logo.png", "likes": "3"}],
                         "artistthumb": [{"url": "https://f/photo.jpg", "likes": "1"}]}
        self.key = "abcdef0123456789"

    def opener(self, request, timeout):
        self.requests.append((request.full_url, timeout))
        if self.response == 404:
            raise HTTPError(request.full_url, 404, "Not Found", {}, None)
        return io.BytesIO(json.dumps(self.response).encode())

    def resolver(self):
        res = fanart.FanartResolver(self.cache, lambda: self.key, "UA/1", lambda m: None,
                                    opener=self.opener)
        self.addCleanup(res.close)
        return res

    def wait(self, res, mbid):
        for _ in range(200):
            value = res.lookup(mbid)
            if value is not None:
                return value
            time.sleep(0.01)
        self.fail("no result")

    def test_fetches_once_then_serves_from_cache(self):
        res = self.resolver()
        self.assertIsNone(res.lookup(MBID_A))
        art = self.wait(res, MBID_A)
        self.assertEqual({"logo": "https://f/logo.png", "photo": "https://f/photo.jpg",
                          "photos": ["https://f/photo.jpg"], "cdart": {}}, art)
        self.assertEqual(1, len(self.requests))
        self.assertIn(MBID_A, self.requests[0][0])
        self.assertEqual(5, self.requests[0][1])
        # A new resolver reads the disk cache without a request.
        self.assertEqual(art, fanart.FanartResolver(self.cache, lambda: self.key, "UA",
                                                    lambda m: None,
                                                    opener=self.opener).lookup(MBID_A))
        self.assertEqual(1, len(self.requests))

    def test_miss_is_cached_for_a_day(self):
        self.response = 404
        res = self.resolver()
        res.lookup(MBID_A)
        self.assertEqual({"logo": "", "photo": "", "photos": [], "cdart": {}}, self.wait(res, MBID_A))
        with open(self.cache) as handle:
            expires = json.load(handle)[MBID_A]["expires_at"]
        self.assertGreaterEqual(expires - time.time(), fanart.MISS_CACHE_SECONDS - 60)

    def test_without_key_nothing_is_requested(self):
        self.key = ""
        self.assertEqual({"logo": "", "photo": "", "photos": [], "cdart": {}}, self.resolver().lookup(MBID_A))
        self.assertEqual([], self.requests)

    def test_network_error_only_logs(self):
        def failing(request, timeout):
            raise OSError("down")
        messages = []
        res = fanart.FanartResolver(self.cache, lambda: self.key, "UA", messages.append,
                                    opener=failing)
        self.addCleanup(res.close)
        res.lookup(MBID_A)
        self.assertEqual({"logo": "", "photo": "", "photos": [], "cdart": {}}, self.wait(res, MBID_A))
        self.assertTrue(any("fehlgeschlagen" in m for m in messages))


class PropertyTests(unittest.TestCase):
    def state(self, uri, name, owned=True):
        return {
            "owned": owned,
            "playback": {"item": item(uri, name)},
            "musicbrainz_resolver": FakeMusicBrainz({URI_A: MBID_A, URI_B: MBID_B}),
            "fanart": FakeFanart({MBID_A: {"logo": "https://f/a-logo.png",
                                           "photo": "https://f/a.jpg"}}),
        }

    def test_first_artist_is_used_and_set(self):
        window, state = FakeWindow(), self.state(URI_A, "A")
        service._publish_artist_properties(window, state)
        self.assertEqual("https://f/a.jpg", window.properties["Soloist.ArtistImage"])
        self.assertEqual("https://f/a-logo.png", window.properties["Soloist.ArtistLogo"])

    def test_same_artist_changes_nothing(self):
        window, state = FakeWindow(), self.state(URI_A, "A")
        service._publish_artist_properties(window, state)
        window.changes.clear()
        state["fanart"].art = {}  # e.g. result not available this round
        service._publish_artist_properties(window, state)
        self.assertEqual([], window.changes)

    def test_new_artist_never_keeps_the_previous_image(self):
        window, state = FakeWindow(), self.state(URI_A, "A")
        service._publish_artist_properties(window, state)
        state["playback"]["item"] = item(URI_B, "B")  # B: still being looked up
        service._publish_artist_properties(window, state)
        self.assertNotIn("Soloist.ArtistImage", window.properties)
        self.assertNotIn("Soloist.ArtistLogo", window.properties)
        state["fanart"].art[MBID_B] = {"logo": "", "photo": "https://f/b.jpg"}
        service._publish_artist_properties(window, state)  # late result for B
        self.assertEqual("https://f/b.jpg", window.properties["Soloist.ArtistImage"])
        self.assertNotIn("Soloist.ArtistLogo", window.properties)

    def test_stop_clears_both(self):
        window, state = FakeWindow(), self.state(URI_A, "A")
        service._publish_artist_properties(window, state)
        state["owned"] = False
        service._publish_artist_properties(window, state)
        self.assertEqual({}, window.properties)


if __name__ == "__main__":
    unittest.main()
