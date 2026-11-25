"""Unity RTP gain at setup and live add-on settings in the service."""

import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import service  # noqa: E402
from audio import PulseRtpAudio  # noqa: E402


class RtpGainTests(unittest.TestCase):
    def test_reset_sets_only_our_rtp_stream_to_unity(self):
        calls = []
        outputs = [{"index": 4, "owner_module": "22", "volume": {"front-left": {"value": 1500000}}},
                   {"index": 5, "owner_module": "9", "volume": {"mono": {"value": 20000}}}]

        def runner(arguments, **kwargs):
            calls.append(arguments[1:])
            if arguments[-1] == "source-outputs":
                return SimpleNamespace(returncode=0, stdout=json.dumps(outputs))
            return SimpleNamespace(returncode=0, stdout="")
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None, runner=runner)
        audio.module_ids = ["21", "22"]
        self.assertEqual(65536, audio.reset_rtp_gain())
        self.assertIn(["set-source-output-volume", "4", "65536"], calls)
        self.assertNotIn(["set-source-output-volume", "5", "65536"], calls)

    def test_unity_gain_is_left_alone(self):
        calls = []
        outputs = [{"index": 4, "owner_module": "22", "volume": {"front-left": {"value": 65536}}}]

        def runner(arguments, **kwargs):
            calls.append(arguments[1:])
            return SimpleNamespace(returncode=0, stdout=json.dumps(outputs))
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None, runner=runner)
        audio.module_ids = ["21", "22"]
        audio.reset_rtp_gain()
        self.assertFalse(any(c[0].startswith("set-") for c in calls))

    def test_nothing_before_setup(self):
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None,
                              runner=lambda *a, **k: self.fail("pactl called"))
        self.assertIsNone(audio.reset_rtp_gain())


class LiveSettingsTests(unittest.TestCase):
    def test_settings_change_creates_a_fresh_addon_object(self):
        values = {"audio_diagnostics": False}
        created = []

        class FakeAddon:
            def __init__(self):
                self.snapshot = dict(values)
                created.append(self)

            def getSettingBool(self, key):
                return self.snapshot[key]

        addon = service._LiveAddon(FakeAddon)
        self.assertFalse(addon.getSettingBool("audio_diagnostics"))
        values["audio_diagnostics"] = True
        self.assertFalse(addon.getSettingBool("audio_diagnostics"))  # Kodi's cached view
        monitor = service._SettingsMonitor(addon.mark_stale)
        monitor.onSettingsChanged()
        self.assertTrue(addon.getSettingBool("audio_diagnostics"))
        self.assertEqual(2, len(created))
        addon.getSettingBool("audio_diagnostics")
        self.assertEqual(2, len(created))  # only re-created after a change

    def test_volume_option_is_gone(self):
        path = os.path.join(os.path.dirname(__file__), "..", "service.soloist.native",
                            "resources", "settings.xml")
        with open(path, encoding="utf-8") as handle:
            self.assertNotIn("volume_via_kodi", handle.read())


if __name__ == "__main__":
    unittest.main()
