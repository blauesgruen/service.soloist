"""Soloist's cache is limited (default 500 MB) instead of unlimited (0.3.96)."""

import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import service  # noqa: E402
from soloist_process import SoloistProcess  # noqa: E402


class CacheSizeTests(unittest.TestCase):
    def start_with(self, cache_size_mb):
        captured = {}

        def popen(arguments, **kwargs):
            captured["args"] = arguments
            raise OSError("stop after capturing the arguments")
        with tempfile.TemporaryDirectory() as root:
            binary = os.path.join(root, "soloist")
            with open(binary, "w") as handle:
                handle.write("#!/bin/sh\n")
            os.chmod(binary, 0o700)
            process = SoloistProcess(binary, os.path.join(root, "d"), os.path.join(root, "c"),
                                     lambda message: None, popen_factory=popen)
            process.start("Kodi", "key", cache_size_mb=cache_size_mb)
        return captured["args"]

    def test_cache_limit_is_passed_to_soloist(self):
        args = self.start_with(500)
        self.assertEqual("500", args[args.index("--cache-size") + 1])

    def test_spotify_volume_starts_at_100(self):
        # Soloist's own default is 40 %; Kodi owns the audible volume (0.3.99).
        args = self.start_with(100)
        self.assertEqual("100", args[args.index("--initial-volume") + 1])

    def test_unlimited_omits_the_option(self):
        self.assertNotIn("--cache-size", self.start_with(0))

    def test_setting_values_and_fallback(self):
        for value, expected in ((100, 100), (2000, 2000), (0, 0), (50, 100), (None, 100)):
            addon = SimpleNamespace(getSettingInt=lambda key, v=value: v)
            self.assertEqual(expected, service._cache_size_mb(addon))
        self.assertEqual(100, service._cache_size_mb(SimpleNamespace()))

    def test_default_setting_is_100_mb(self):
        path = os.path.join(os.path.dirname(__file__), "..", "service.soloist.native",
                            "resources", "settings.xml")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        block = text[text.index('id="cache_size_mb"'):]
        self.assertIn("<default>100</default>", block[:block.index("</setting>")])


class ClearCacheTests(unittest.TestCase):
    def test_only_cache_contents_are_deleted(self):
        with tempfile.TemporaryDirectory() as data:
            cache = os.path.join(data, "soloist", "cache")
            os.makedirs(os.path.join(cache, "sub"))
            with open(os.path.join(cache, "a.bin"), "wb") as handle:
                handle.write(b"x" * 1000)
            with open(os.path.join(cache, "sub", "b.bin"), "wb") as handle:
                handle.write(b"y" * 500)
            outside = os.path.join(data, "keep.txt")
            with open(outside, "w") as handle:
                handle.write("keep")
            os.symlink(outside, os.path.join(cache, "link"))
            freed = service._clear_soloist_cache(data)
            self.assertEqual(1500, freed)
            self.assertEqual(["link"], os.listdir(cache))  # links out are left alone
            self.assertTrue(os.path.exists(outside))

    def test_missing_cache_folder(self):
        with tempfile.TemporaryDirectory() as data:
            self.assertEqual(0, service._clear_soloist_cache(data))

    def test_command_stops_clears_and_restarts(self):
        window = mock.Mock()
        process = mock.Mock(**{"is_running.return_value": True, "api_key": "k"})
        state = {"queue_bridge": None, "soloist_updater": None}
        with mock.patch.object(service, "_shutdown_soloist") as stop, \
                mock.patch.object(service, "_clear_soloist_cache", return_value=5 * 1048576), \
                mock.patch.object(service, "_start_soloist", return_value="started") as start, \
                mock.patch.object(service, "_result") as result:
            service._handle_command({"action": "clear_cache", "request_id": "r"}, mock.Mock(),
                                    "/data", process, window, mock.Mock(), mock.Mock(), state)
        stop.assert_called_once()
        start.assert_called_once()
        result.assert_called_once_with(window, "r", "cache_cleared:5")


if __name__ == "__main__":
    unittest.main()


class TrimCacheTests(unittest.TestCase):
    def make(self, cache, name, mb, age):
        path = os.path.join(cache, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.truncate(int(mb * 1048576))
        stamp = 1_000_000 - age
        os.utime(path, (stamp, stamp))
        return path

    def test_oldest_audio_is_removed_down_to_the_limit(self):
        with tempfile.TemporaryDirectory() as data:
            cache = os.path.join(data, "soloist", "cache")
            old1 = self.make(cache, "cache/a1/old1.file", 60, 3600)
            old2 = self.make(cache, "cache/a2/old2.file", 60, 1800)
            recent = self.make(cache, "cache/b1/recent.file", 60, 60)  # playing / prefetched
            index = self.make(cache, "index.db", 0.1, 7200)     # not a track file, never removed
            before, freed = service._trim_soloist_cache(data, 100, now=1_000_000)
            self.assertAlmostEqual(180.1, before / 1048576, places=1)
            self.assertFalse(os.path.exists(old1))
            self.assertFalse(os.path.exists(old2))  # still above 100 after old1
            self.assertTrue(os.path.exists(recent))
            self.assertTrue(os.path.exists(index))
            self.assertEqual(120 * 1048576, freed)

    def test_under_limit_or_unlimited_keeps_everything(self):
        with tempfile.TemporaryDirectory() as data:
            cache = os.path.join(data, "soloist", "cache")
            old = self.make(cache, "cache/o1/old.file", 50, 3600)
            self.assertEqual(0, service._trim_soloist_cache(data, 100, now=1_000_000)[1])
            self.make(cache, "cache/o2/old2.file", 80, 3600)
            self.assertEqual((0, 0), service._trim_soloist_cache(data, 0, now=1_000_000))
            self.assertTrue(os.path.exists(old))

    def test_small_track_files_count_too_and_other_files_stay(self):
        with tempfile.TemporaryDirectory() as data:
            cache = os.path.join(data, "soloist", "cache")
            small = self.make(cache, "cache/ef/small.file", 0.8, 3600)
            other = self.make(cache, "settings.bin", 120, 7200)
            big = self.make(cache, "cache/b7/big.file", 50, 1800)
            service._trim_soloist_cache(data, 100, now=1_000_000)
            self.assertFalse(os.path.exists(small))
            self.assertFalse(os.path.exists(big))
            self.assertTrue(os.path.exists(other))

    def test_links_out_of_the_cache_are_not_followed(self):
        with tempfile.TemporaryDirectory() as data:
            cache = os.path.join(data, "soloist", "cache")
            os.makedirs(cache)
            outside = os.path.join(data, "outside.bin")
            with open(outside, "wb") as handle:
                handle.truncate(300 * 1048576)
            os.utime(outside, (1, 1))
            os.symlink(outside, os.path.join(cache, "link.file"))
            self.make(cache, "cache/o3/old.file", 150, 3600)
            service._trim_soloist_cache(data, 100, now=1_000_000)
            self.assertTrue(os.path.exists(outside))
