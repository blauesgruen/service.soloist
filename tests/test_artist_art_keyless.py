"""Keyless artist art: Kodi library thumb/clearlogo, Wikidata photo (0.3.103)."""

import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import service  # noqa: E402
import wikidata  # noqa: E402
from library_artwork import LibraryArtworkResolver  # noqa: E402

MBID = "11111111-1111-1111-1111-111111111111"
URI = "spotify:artist:" + "A" * 22


def library_reply(artists):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {
        "limits": {"start": 0, "end": 25, "total": len(artists)}, "artists": artists}})


class LibraryArtTests(unittest.TestCase):
    def test_thumb_and_clearlogo_are_returned(self):
        resolver = LibraryArtworkResolver(lambda raw: library_reply([{
            "artist": "Band", "musicbrainzartistid": [], "fanart": "image://fan",
            "art": {"thumb": "image://thumb", "clearlogo": "image://logo"}}]), lambda m: None)
        self.addCleanup(resolver.close)
        self.assertIsNone(resolver.lookup_art_or_queue(URI, "Band"))
        for _ in range(200):
            art = resolver.lookup_art_or_queue(URI, "Band")
            if art is not None:
                break
            time.sleep(0.005)
        self.assertEqual({"fanart": "image://fan", "thumb": "image://thumb",
                          "clearlogo": "image://logo", "bio": None, "genre": "", "formed": None}, art)
        self.assertEqual("image://fan", resolver.lookup_or_queue(URI, "Band"))

    def test_no_library_match_is_empty_not_pending(self):
        resolver = LibraryArtworkResolver(lambda raw: library_reply([]), lambda m: None)
        self.addCleanup(resolver.close)
        resolver.lookup_art_or_queue(URI, "Band")
        for _ in range(200):
            art = resolver.lookup_art_or_queue(URI, "Band")
            if art is not None:
                break
            time.sleep(0.005)
        self.assertEqual({}, art)


class WikidataParsingTests(unittest.TestCase):
    def test_qid_file_and_thumb(self):
        artist = {"relations": [
            {"type": "discogs", "url": {"resource": "https://www.discogs.com/artist/1"}},
            {"type": "wikidata", "url": {"resource": "https://www.wikidata.org/wiki/Q42"}}]}
        self.assertEqual("Q42", wikidata.wikidata_id(artist))
        claims = {"claims": {"P18": [
            {"rank": "deprecated", "mainsnak": {"datavalue": {"value": "Old.jpg"}}},
            {"rank": "normal", "mainsnak": {"datavalue": {"value": "Band live.jpg"}}}]}}
        self.assertEqual("Band live.jpg", wikidata.image_file(claims, "Q42"))
        info = {"query": {"pages": {"1": {"imageinfo": [{
            "thumburl": "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/x.jpg/640px-x.jpg"}]}}}}
        self.assertTrue(wikidata.thumb_url(info).startswith("https://upload.wikimedia.org/"))
        self.assertEqual("", wikidata.thumb_url({"query": {"pages": {"1": {"imageinfo": [
            {"thumburl": "https://evil.example/x.jpg"}]}}}}))

    def test_resolver_chain_and_shared_musicbrainz_slot(self):
        slots = []
        replies = {
            "musicbrainz.org": {"relations": [{"type": "wikidata", "url": {
                "resource": "https://www.wikidata.org/wiki/Q42"}}]},
            "www.wikidata.org": {"claims": {"P18": [
                {"mainsnak": {"datavalue": {"value": "Band.jpg"}}}]}},
            "commons.wikimedia.org": {"query": {"pages": {"1": {"imageinfo": [
                {"thumburl": "https://upload.wikimedia.org/t/640px-Band.jpg"}]}}}},
        }
        urls = []

        def opener(request, timeout):
            urls.append(request.full_url)
            host = request.full_url.split("/")[2]
            return io.BytesIO(json.dumps(replies[host]).encode())

        with tempfile.TemporaryDirectory() as temp:
            resolver = wikidata.WikidataPhotoResolver(
                os.path.join(temp, "w.json"), "UA/1", lambda m: None, opener=opener,
                musicbrainz_slot=lambda stop: slots.append(1))
            self.addCleanup(resolver.close)
            self.assertIsNone(resolver.lookup(MBID))
            for _ in range(200):
                photo = resolver.lookup(MBID)
                if photo is not None:
                    break
                time.sleep(0.005)
        self.assertEqual("https://upload.wikimedia.org/t/640px-Band.jpg", photo)
        self.assertEqual(1, len(slots))  # MusicBrainz request used the shared slot
        self.assertIn("inc=url-rels", urls[0])
        self.assertIn("P18", urls[1])
        self.assertIn("iiurlwidth=640", urls[2])


class Fake:
    def __init__(self, value):
        self.value = value

    def lookup_or_queue(self, uri, name):
        return self.value

    def lookup_art_or_queue(self, uri, name, mbid=None):
        return self.value

    def lookup(self, mbid):
        return self.value


class PriorityTests(unittest.TestCase):
    def state(self, library, fan, wiki):
        return {"owned": True,
                "playback": {"item": {"decorations": {"creators": [{"entity": {
                    "uri": URI, "decorations": {"identity": {"name": "Band"}}}}]}}},
                "musicbrainz_resolver": Fake(MBID), "library_artwork": Fake(library),
                "fanart": Fake(fan), "wikidata": Fake(wiki)}

    def test_library_first(self):
        _, values = service.artist_art_values(self.state(
            {"thumb": "image://t", "clearlogo": "image://l"},
            {"photo": "https://f/p", "logo": "https://f/l"}, "https://w/p"))
        self.assertEqual({"ArtistImage": "image://t", "ArtistLogo": "image://l"}, values)

    def test_without_key_wikidata_photo_and_no_logo(self):
        _, values = service.artist_art_values(self.state({}, {"photo": "", "logo": ""},
                                                         "https://w/p"))
        self.assertEqual({"ArtistImage": "https://w/p", "ArtistLogo": ""}, values)

    def test_wait_for_better_source_instead_of_swapping(self):
        # fanart.tv still pending: do not show the Wikidata photo yet.
        _, values = service.artist_art_values(self.state({}, None, "https://w/p"))
        self.assertEqual("", values["ArtistImage"])


if __name__ == "__main__":
    unittest.main()
