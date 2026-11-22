"""One-shot plugin handoff: real metadata and the declared InputStream properties."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "stubs"))
sys.path.insert(0, str(ROOT / "service.soloist.native"))

import xbmcgui
import xbmcplugin
from stream import resolve


class StreamResolutionTests(unittest.TestCase):
    def setUp(self):
        xbmcgui.window_properties.clear()
        xbmcplugin.resolved.clear()
        self.request = "a" * 32
        self.key = "service.soloist.native.stream." + self.request

    def request_data(self, url):
        return {"url": url, "artist_mbids": {}, "item": {"decorations": {
            "identity": {"name": "Title"},
            "creators": [{"entity": {"decorations": {"identity": {"name": "Artist"}}}}],
            "visual_identity": {"cover": [{"url": "https://i.scdn.co/image/cover", "size": "large"}]},
        }}}

    def test_resolution_supplies_initial_metadata_and_live_adapter_without_timeshift(self):
        url = "tcp://127.0.0.1:40000?timeout=5000000"
        xbmcgui.window_properties[self.key] = json.dumps(self.request_data(url))
        resolve(7, "?request=" + self.request)
        handle, succeeded, item = xbmcplugin.resolved[0]
        self.assertEqual(7, handle)
        self.assertTrue(succeeded)
        self.assertEqual(url, item.path)
        self.assertEqual("Title", item.music_info_tag.values["title"])
        self.assertEqual("Artist", item.music_info_tag.values["artist"])
        self.assertEqual("https://i.scdn.co/image/cover", item.art["thumb"])
        self.assertEqual("audio/x-matroska", item.mime_type)
        self.assertTrue(item.offscreen)
        self.assertFalse(item.content_lookup)
        self.assertEqual({"inputstream": "inputstream.ffmpegdirect",
                          "inputstream-player": "videodefaultplayer",
                          "inputstream.ffmpegdirect.open_mode": "ffmpeg",
                          "inputstream.ffmpegdirect.is_realtime_stream": "true"}, item.properties)
        self.assertNotIn(self.key, xbmcgui.window_properties)
        self.assertEqual(64, len(xbmcgui.window_properties[self.key + ".ready"]))
        resolve(7, "?request=" + self.request)
        self.assertFalse(xbmcplugin.resolved[-1][1])  # no replay

    def test_unknown_or_malformed_requests_do_not_open_a_stream(self):
        for query in ("", "?request=../other", "?request=" + "b" * 32):
            resolve(7, query)
            self.assertFalse(xbmcplugin.resolved[-1][1])

    def test_external_or_authenticated_or_non_tcp_urls_are_rejected(self):
        for url in ("tcp://192.168.0.1:40000?timeout=5000000",
                    "tcp://user:password@127.0.0.1:40000?timeout=5000000",
                    "http://127.0.0.1:40000/stream",
                    "tcp://127.0.0.1:40000?timeout=5000000&other=1"):
            xbmcgui.window_properties[self.key] = json.dumps(self.request_data(url))
            resolve(7, "?request=" + self.request)
            self.assertFalse(xbmcplugin.resolved[-1][1])
            self.assertNotIn(self.key, xbmcgui.window_properties)


if __name__ == "__main__":
    unittest.main()
