"""Band info: Soloist.ArtistBio, ArtistGenre, ArtistFormed, ArtistOrigin (0.3.110)."""

import io
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import artist_info  # noqa: E402
import service  # noqa: E402

MBID = "11111111-1111-1111-1111-111111111111"
URI = "spotify:artist:" + "A" * 22


def item(name="Nirvana"):
    return {"decorations": {"creators": [{"entity": {
        "uri": URI, "decorations": {"identity": {"name": name}}}}]}}


class FactsTests(unittest.TestCase):
    def test_year_and_origin(self):
        artist = {"life-span": {"begin": "1987-04"}, "area": {"name": "United States"},
                  "begin-area": {"name": "Aberdeen"}}
        self.assertEqual(("1987", "Aberdeen"), artist_info.facts(artist))
        self.assertEqual(("", "United States"),
                         artist_info.facts({"area": {"name": "United States"}}))
        self.assertEqual("1987", artist_info.year_of("1987 in Aberdeen, Washington"))

    def test_article_language_falls_back_to_english(self):
        entity = {"entities": {"Q1": {"sitelinks": {"enwiki": {"title": "Nirvana (band)"}}}}}
        self.assertEqual(("en", "Nirvana (band)"),
                         artist_info.article_title(entity, "Q1", ["de", "en"]))

    def test_disambiguation_is_no_bio(self):
        self.assertEqual("", artist_info.summary_text({"type": "disambiguation", "extract": "x"}))
        self.assertEqual("A b", artist_info.summary_text({"type": "standard", "extract": "A\n b"}))


class ResolverTests(unittest.TestCase):
    def test_musicbrainz_wikidata_wikipedia_chain(self):
        answers = {
            "musicbrainz.org": {"life-span": {"begin": "1987"}, "begin-area": {"name": "Aberdeen"},
                                "relations": [{"type": "wikidata", "url": {
                                    "resource": "https://www.wikidata.org/wiki/Q11649"}}]},
            "wikidata.org": {"entities": {"Q11649": {"sitelinks": {
                "dewiki": {"title": "Nirvana (US-amerikanische Band)"}}}}},
            "de.wikipedia.org": {"type": "standard", "extract": "Nirvana war eine Grunge-Band."},
        }
        urls = []

        def opener(request, timeout):
            urls.append(request.full_url)
            for host, answer in answers.items():
                if host in request.full_url:
                    return io.BytesIO(json.dumps(answer).encode())
            raise AssertionError(request.full_url)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        res = artist_info.ArtistInfoResolver(os.path.join(folder.name, "c.json"), "UA",
                                             lambda m: None, opener=opener,
                                             musicbrainz_slot=lambda stop: None)
        self.addCleanup(res.close)
        self.assertIsNone(res.lookup(MBID, "de"))
        for _ in range(300):
            info = res.lookup(MBID, "de")
            if info is not None:
                break
            time.sleep(0.01)
        self.assertEqual({"bio": "Nirvana war eine Grunge-Band.", "formed": "1987",
                          "origin": "Aberdeen"}, info)
        self.assertIn("page/summary/Nirvana_%28US-amerikanische_Band%29", urls[2])


class Fake:
    def __init__(self, value):
        self.value = value

    def lookup(self, *args):
        return self.value

    def lookup_or_queue(self, *args):
        return self.value

    def lookup_art_or_queue(self, *args):
        return self.value


class Window:
    def __init__(self):
        self.properties = {}

    def setProperty(self, key, value):
        self.properties[key] = value

    def clearProperty(self, key):
        self.properties.pop(key, None)


class PropertyTests(unittest.TestCase):
    def state(self, library, web):
        return {"owned": True, "playback": {"item": item()},
                "musicbrainz_resolver": Fake(MBID), "library_artwork": Fake(library),
                "artist_info": Fake(web)}

    def test_library_text_wins_and_facts_merge(self):
        window = Window()
        state = self.state({"bio": "Aus der Bibliothek.", "genre": "Grunge", "formed": "1987"},
                           {"bio": "Wikipedia-Text.", "formed": "1988", "origin": "Aberdeen"})
        service._publish_artist_info_properties(window, state)
        self.assertEqual({"Soloist.ArtistBio": "Aus der Bibliothek.",
                          "Soloist.ArtistBioSource": "Kodi-Bibliothek",
                          "Soloist.ArtistGenre": "Grunge", "Soloist.ArtistFormed": "1987",
                          "Soloist.ArtistOrigin": "Aberdeen"}, window.properties)

    def test_wikipedia_when_library_has_no_text(self):
        window = Window()
        state = self.state({}, {"bio": "Wikipedia-Text.", "formed": "1987", "origin": ""})
        service._publish_artist_info_properties(window, state)
        self.assertEqual("Wikipedia", window.properties["Soloist.ArtistBioSource"])
        self.assertEqual("1987", window.properties["Soloist.ArtistFormed"])

    def test_new_artist_clears_and_stop_clears(self):
        window = Window()
        state = self.state({}, {"bio": "Text A.", "formed": "", "origin": ""})
        service._publish_artist_info_properties(window, state)
        state["playback"]["item"] = {"decorations": {"creators": [{"entity": {
            "uri": "spotify:artist:" + "B" * 22, "decorations": {"identity": {"name": "B"}}}}]}}
        state["artist_info"] = Fake(None)  # still looking
        service._publish_artist_info_properties(window, state)
        self.assertEqual({}, window.properties)
        state["artist_info"] = Fake({"bio": "Text B.", "formed": "", "origin": ""})
        service._publish_artist_info_properties(window, state)
        self.assertEqual("Text B.", window.properties["Soloist.ArtistBio"])
        state["owned"] = False
        service._publish_artist_info_properties(window, state)
        self.assertEqual({}, window.properties)


if __name__ == "__main__":
    unittest.main()
