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

    def test_unlimited_omits_the_option(self):
        self.assertNotIn("--cache-size", self.start_with(0))

    def test_setting_values_and_fallback(self):
        for value, expected in ((100, 100), (2000, 2000), (0, 0), (77, 500), (None, 500)):
            addon = SimpleNamespace(getSettingInt=lambda key, v=value: v)
            self.assertEqual(expected, service._cache_size_mb(addon))
        self.assertEqual(500, service._cache_size_mb(SimpleNamespace()))

    def test_default_setting_is_500_mb(self):
        path = os.path.join(os.path.dirname(__file__), "..", "service.soloist.native",
                            "resources", "settings.xml")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        block = text[text.index('id="cache_size_mb"'):]
        self.assertIn("<default>500</default>", block[:block.index("</setting>")])


if __name__ == "__main__":
    unittest.main()
