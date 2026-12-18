"""Soloist.AlbumDiscArt: Kodi library discart, then fanart.tv cdart (0.3.107)."""

import io
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import album_art  # noqa: E402
import fanart  # noqa: E402
import service  # noqa: E402

ARTIST_MBID = "11111111-1111-1111-1111-111111111111"
GROUP = "33333333-3333-3333-3333-333333333333"
OTHER_GROUP = "44444444-4444-4444-4444-444444444444"
URI = "spotify:artist:" + "A" * 22


def wait(resolver, *args):
    for _ in range(300):
        value = resolver.lookup(*args)
        if value is not None:
            return value
        time.sleep(0.01)
    raise AssertionError("no result")


class AlbumKeyTests(unittest.TestCase):
    def test_edition_suffixes_are_ignored(self):
        self.assertEqual("nevermind", album_art.album_key("Nevermind (Remastered)"))
        self.assertEqual("nevermind", album_art.album_key("Nevermind - 20th Anniversary Edition"))
        self.assertEqual("abbey road", album_art.album_key("Abbey Road (2019 Mix) [Deluxe]"))
        # Brackets that belong to the title stay.
        self.assertEqual("(what's the story) morning glory?",
                         album_art.album_key("(What's The Story) Morning Glory?"))
        self.assertEqual("live (at the bbc)", album_art.album_key("Live (At The BBC)"))


class LibraryAlbumTests(unittest.TestCase):
    def resolver(self, albums):
        result = {"limits": {"total": len(albums or [])}}
        if albums is not None:
            result["albums"] = albums
        reply = json.dumps({"jsonrpc": "2.0", "id": 1, "result": result})
        self.requests = []

        def execute(raw):
            self.requests.append(json.loads(raw))
            return reply
        res = album_art.LibraryAlbumArtResolver(execute, lambda m: None)
        self.addCleanup(res.close)
        return res

    def test_matching_album_gives_discart_and_group(self):
        res = self.resolver([
            {"title": "Bleach", "art": {"discart": "smb://x/bleach.png"}},
            {"title": "Nevermind", "art": {"discart": "smb://x/nm.png"},
             "musicbrainzreleasegroupid": GROUP.upper()},
        ])
        self.assertEqual({"discart": "smb://x/nm.png", "releasegroup": GROUP},
                         wait(res, "Nirvana", "Nevermind (Remastered)"))
        self.assertEqual("Nirvana", self.requests[0]["params"]["filter"]["value"])

    def test_no_albums_key_or_ambiguous_is_no_match(self):
        self.assertEqual({}, wait(self.resolver(None), "Nobody", "X"))
        twice = [{"title": "Nevermind"}, {"title": "Nevermind (Deluxe)"}]
        self.assertEqual({}, wait(self.resolver(twice), "Nirvana", "Nevermind"))


class ReleaseGroupTests(unittest.TestCase):
    def test_album_title_picks_the_album_group(self):
        answer = {"release-groups": [
            {"id": OTHER_GROUP, "title": "Nevermind", "primary-type": "Single", "score": 100},
            {"id": GROUP, "title": "Nevermind", "primary-type": "Album", "score": 98},
            {"id": "55555555-5555-5555-5555-555555555555", "title": "Bleach",
             "primary-type": "Album", "score": 100},
        ]}
        urls = []

        def opener(request, timeout):
            urls.append(request.full_url)
            return io.BytesIO(json.dumps(answer).encode())
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        res = album_art.ReleaseGroupResolver(os.path.join(folder.name, "c.json"), "UA",
                                             lambda m: None, opener=opener,
                                             musicbrainz_slot=lambda stop: None)
        self.addCleanup(res.close)
        self.assertEqual(GROUP, wait(res, ARTIST_MBID, "Nevermind (Remastered)"))
        self.assertIn("arid%3A" + ARTIST_MBID, urls[0])


class FanartCdartTests(unittest.TestCase):
    def test_most_liked_cdart_per_release_group(self):
        data = {"albums": {GROUP.upper(): {"cdart": [
            {"url": "https://f/a.png", "likes": "1"}, {"url": "https://f/b.png", "likes": "4"}]},
            OTHER_GROUP: {"albumcover": [{"url": "https://f/c.jpg"}]}}}
        self.assertEqual({GROUP: "https://f/b.png"}, fanart.disc_art_by_release_group(data))

    def test_old_cache_entry_without_cdart_is_fetched_again(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "fanart.json")
        with open(path, "w") as handle:
            json.dump({ARTIST_MBID: {"logo": "", "photo": "",
                                     "expires_at": time.time() + 9999}}, handle)
        res = fanart.FanartResolver(path, lambda: "abcdef0123456789", "UA", lambda m: None,
                                    opener=lambda r, timeout: io.BytesIO(b"{}"))
        self.addCleanup(res.close)
        self.assertIsNone(res.lookup(ARTIST_MBID))  # stale: fetched again
        self.assertEqual({"logo": "", "photo": "", "cdart": {}}, wait(res, ARTIST_MBID))


class Fake:
    def __init__(self, value):
        self.value = value
        self.calls = 0

    def lookup(self, *args):
        self.calls += 1
        return self.value

    def lookup_or_queue(self, *args):
        return self.value


class Window:
    def __init__(self):
        self.properties = {}

    def setProperty(self, key, value):
        self.properties[key] = value

    def clearProperty(self, key):
        self.properties.pop(key, None)


def item(album):
    return {"decorations": {
        "creators": [{"entity": {"uri": URI, "decorations": {"identity": {"name": "Nirvana"}}}}],
        "parent": {"entity": {"decorations": {"identity": {"name": album}}}}}}


class DiscArtPropertyTests(unittest.TestCase):
    def state(self, library, fan, groups, album="Nevermind"):
        return {"owned": True, "playback": {"item": item(album)},
                "library_album_art": Fake(library), "musicbrainz_resolver": Fake(ARTIST_MBID),
                "fanart": Fake(fan), "release_groups": Fake(groups)}

    def test_library_discart_wins(self):
        state = self.state({"discart": "smb://nm.png", "releasegroup": ""},
                           {"cdart": {GROUP: "https://f/nm.png"}}, GROUP)
        self.assertEqual("smb://nm.png", service.album_disc_art(state)[1])

    def test_fanart_by_release_group(self):
        state = self.state({}, {"cdart": {GROUP: "https://f/nm.png"}}, GROUP)
        self.assertEqual("https://f/nm.png", service.album_disc_art(state)[1])

    def test_without_fanart_cdart_no_musicbrainz_album_search(self):
        state = self.state({}, {"logo": "", "photo": "", "cdart": {}}, GROUP)
        self.assertEqual("", service.album_disc_art(state)[1])
        self.assertEqual(0, state["release_groups"].calls)

    def test_new_album_clears_old_disc_and_stop_clears(self):
        window = Window()
        state = self.state({"discart": "smb://nm.png"}, None, None)
        service._publish_album_properties(window, state)
        self.assertEqual("smb://nm.png", window.properties["Soloist.AlbumDiscArt"])
        state["playback"]["item"] = item("Bleach")
        state["library_album_art"] = Fake(None)  # still looking
        service._publish_album_properties(window, state)
        self.assertNotIn("Soloist.AlbumDiscArt", window.properties)
        state["library_album_art"] = Fake({"discart": "smb://bleach.png"})
        service._publish_album_properties(window, state)
        self.assertEqual("smb://bleach.png", window.properties["Soloist.AlbumDiscArt"])
        state["owned"] = False
        service._publish_album_properties(window, state)
        self.assertEqual({}, window.properties)


if __name__ == "__main__":
    unittest.main()


class StabilityTests(unittest.TestCase):
    """0.3.109: Metis showed no CD art although the log said fanart.tv."""

    def test_incomplete_state_while_playing_keeps_disc_and_logs_set(self):
        window, logs = Window(), []
        state = {"owned": True, "playback": {"item": item("Silence")},
                 "library_album_art": Fake({}), "musicbrainz_resolver": Fake(ARTIST_MBID),
                 "fanart": Fake({"cdart": {GROUP: "https://f/silence.png"}}),
                 "release_groups": Fake(GROUP), "debug_log": logs.append}
        service._publish_album_properties(window, state)
        self.assertIn("CD-Art gesetzt: Soloist.AlbumDiscArt=https://f/silence.png", logs)
        state["playback"] = {"status": "playing"}  # e.g. playback_state without the item
        service._publish_album_properties(window, state)
        self.assertEqual("https://f/silence.png", window.properties["Soloist.AlbumDiscArt"])
        state["owned"] = False
        service._publish_album_properties(window, state)
        self.assertEqual({}, window.properties)
        self.assertTrue(any(line.startswith("CD-Art geleert") for line in logs))

    def test_musicbrainz_without_id_is_empty_not_open(self):
        class NoId(Fake):
            def settled(self, uri, name):
                return True
        state = {"owned": True, "playback": {"item": item("Enema Of The State")},
                 "library_album_art": Fake({}), "musicbrainz_resolver": NoId(None),
                 "fanart": Fake(None), "release_groups": Fake(None)}
        key, value, summary = service.album_disc_art(state)
        self.assertEqual("", value)
        self.assertIn("fanart.tv leer", summary)

    def test_expired_library_entry_is_served_while_refreshing(self):
        now = [1000.0]
        calls = []

        def execute(raw):
            calls.append(raw)
            return json.dumps({"result": {"albums": [
                {"title": "Silence", "art": {"discart": "smb://s.png"}}]}})
        res = album_art.LibraryAlbumArtResolver(execute, lambda m: None, clock=lambda: now[0])
        self.addCleanup(res.close)
        first = wait(res, "Band", "Silence")
        now[0] += album_art.LIBRARY_CACHE_SECONDS + 1
        self.assertEqual(first, res.lookup("Band", "Silence"))  # stale, not None

    def test_failing_resolver_does_not_stay_pending(self):
        class Broken(album_art.ReleaseGroupResolver):
            def _resolve(self, task):
                raise KeyError("boom")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        res = Broken(os.path.join(folder.name, "c.json"), "UA", lambda m: None,
                     musicbrainz_slot=lambda stop: None)
        self.addCleanup(res.close)
        self.assertEqual("", wait(res, ARTIST_MBID, "Album"))
