"""Several artist photos: Soloist.ArtistImage1..10 and the plugin list (0.3.112)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import fanart  # noqa: E402
import service  # noqa: E402
import stream  # noqa: E402
import xbmcgui  # noqa: E402
import xbmcplugin  # noqa: E402

URI = "spotify:artist:" + "A" * 22


class Window:
    def __init__(self):
        self.properties = {}

    def setProperty(self, key, value):
        self.properties[key] = value

    def clearProperty(self, key):
        self.properties.pop(key, None)


class PhotoListTests(unittest.TestCase):
    def test_ranked_by_likes_without_duplicates(self):
        data = {"artistthumb": [{"url": "https://f/a", "likes": "1"},
                                {"url": "https://f/b", "likes": "9"},
                                {"url": "https://f/b", "likes": "2"}]}
        self.assertEqual(["https://f/b", "https://f/a"],
                         fanart.ranked_images(data, fanart.PHOTO_TYPES))

    def test_order_dedupe_and_pending(self):
        self.assertEqual(["lib", "f1", "f2", "wiki"],
                         service._photo_list(("lib", ["f1", "lib", "f2"], "wiki")))
        self.assertEqual(["lib"], service._photo_list(("lib", None, "wiki")))
        self.assertEqual(10, len(service._photo_list(("", ["u%d" % n for n in range(15)], ""))))

    def test_numbered_properties_grow_and_clear(self):
        window, published = Window(), {}
        service._publish_artist_photo_list(window, published, ["a", "b"], False)
        self.assertEqual("2", window.properties["Soloist.ArtistImageCount"])
        self.assertEqual("b", window.properties["Soloist.ArtistImage2"])
        rev = window.properties["Soloist.ArtistImagesRev"]
        service._publish_artist_photo_list(window, published, ["a"], True)  # same artist: no shrink
        self.assertEqual("2", window.properties["Soloist.ArtistImageCount"])
        service._publish_artist_photo_list(window, published, ["a", "b", "c"], True)
        self.assertNotEqual(rev, window.properties["Soloist.ArtistImagesRev"])
        service._publish_artist_photo_list(window, published, [], False)  # new artist/stop
        self.assertEqual({}, window.properties)


class PluginListTests(unittest.TestCase):
    def test_lists_the_published_photos(self):
        xbmcgui.window_properties.clear()
        xbmcplugin.directories.clear()
        xbmcgui.window_properties.update({"Soloist.ArtistImageCount": "2",
                                          "Soloist.ArtistImage1": "https://f/a",
                                          "Soloist.ArtistImage2": "https://f/b"})
        stream.artist_images(7)
        handle, items = xbmcplugin.directories[0]
        self.assertEqual(7, handle)
        self.assertEqual(["https://f/a", "https://f/b"], [url for url, _, _ in items])
        self.assertEqual("https://f/b", items[1][1].art["thumb"])
        self.assertEqual((7, "end", True), xbmcplugin.directories[1])


if __name__ == "__main__":
    unittest.main()
