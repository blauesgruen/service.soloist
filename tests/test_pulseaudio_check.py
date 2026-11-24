"""PulseAudio is checked before Soloist is downloaded or started."""

import os
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import service  # noqa: E402
from audio import PulseRtpAudio  # noqa: E402


def audio_with(runner):
    tmp = tempfile.mkdtemp()
    return PulseRtpAudio(tmp, lambda message: None, runner=runner)


class AvailabilityTests(unittest.TestCase):
    def test_usable_pulseaudio(self):
        def runner(arguments, **kwargs):
            out = "alsa_output.default" if "get-default-sink" in arguments else "Server Name: pulseaudio"
            return SimpleNamespace(returncode=0, stdout=out)
        self.assertIsNone(audio_with(runner).availability())

    def test_missing_pactl(self):
        def runner(arguments, **kwargs):
            raise FileNotFoundError("pactl")
        self.assertEqual("missing", audio_with(runner).availability())

    def test_daemon_not_running(self):
        def runner(arguments, **kwargs):
            return SimpleNamespace(returncode=1, stdout="Connection failure: Connection refused")
        self.assertEqual("not_running", audio_with(runner).availability())

    def test_hanging_daemon(self):
        def runner(arguments, **kwargs):
            raise subprocess.TimeoutExpired(arguments, 5)
        self.assertEqual("not_running", audio_with(runner).availability())

    def test_no_output_device(self):
        def runner(arguments, **kwargs):
            return SimpleNamespace(returncode=0, stdout="" if "get-default-sink" in arguments else "ok")
        self.assertEqual("no_sink", audio_with(runner).availability())


class FakeAddon:
    def getSetting(self, name):
        return "Kodi Soloist" if name == "device_name" else ""


class StartTests(unittest.TestCase):
    def test_no_download_without_pulseaudio(self):
        process = mock.Mock()
        process.is_running.return_value = False
        audio = mock.Mock(**{"availability.return_value": "missing"})
        with tempfile.TemporaryDirectory() as data, \
                mock.patch.object(service, "load_api_key", return_value="key"), \
                mock.patch.object(service, "detect_platform", return_value="arm64"), \
                mock.patch.object(service, "install_soloist") as install:
            code = service._start_soloist(FakeAddon(), data, process, audio, mock.Mock(),
                                          allow_download=True)
        self.assertEqual("pulseaudio_missing", code)
        install.assert_not_called()
        audio.setup.assert_not_called()
        process.start.assert_not_called()

    def test_every_result_has_a_message(self):
        import menu
        for problem in ("missing", "not_running", "no_sink"):
            self.assertIn("pulseaudio_" + problem, menu.RESULT_STRINGS)


if __name__ == "__main__":
    unittest.main()
