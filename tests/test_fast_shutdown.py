"""Kodi gives a stopping service 5 s; shutdown waits stay short (0.3.95)."""

import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

from audio import PulseRtpAudio  # noqa: E402
import audio_bridge  # noqa: E402


class FastShutdownTests(unittest.TestCase):
    def test_pactl_timeout_is_short_when_kodi_stops(self):
        seen = []

        def runner(arguments, **kwargs):
            seen.append(kwargs["timeout"])
            return SimpleNamespace(returncode=0, stdout="")
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None, runner=runner)
        audio._pactl("info")
        audio.fast_shutdown = True
        audio._pactl("info")
        self.assertEqual([5, 1.5], seen)

    def test_recovery_thread_wait_is_short(self):
        audio = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None,
                              runner=lambda *a, **k: SimpleNamespace(returncode=0, stdout=""))
        thread = mock.Mock(**{"is_alive.return_value": True})
        audio._sink_recovery_thread = thread
        audio.fast_shutdown = True
        with mock.patch.object(audio, "_stop_transport"):
            audio.cleanup()
        thread.join.assert_called_once_with(timeout=0.5)

    def test_worker_close_fast_skips_polite_shutdown(self):
        bridge = audio_bridge.AudioBridgeProcess.__new__(audio_bridge.AudioBridgeProcess)
        bridge._closing = False
        bridge.url = "tcp://127.0.0.1:1?timeout=5000000"
        bridge.error = None
        bridge.process = mock.Mock(**{"poll.return_value": None})
        bridge._reader = mock.Mock()
        bridge._logs = mock.Mock()
        with mock.patch.object(bridge, "request") as request:
            bridge.close(fast=True)
        request.assert_not_called()
        bridge.process.terminate.assert_called_once()
        bridge.process.wait.assert_any_call(timeout=0.5)


if __name__ == "__main__":
    unittest.main()


class AsyncPlayerStopTests(unittest.TestCase):
    def test_shutdown_never_calls_blocking_player_stop(self):
        import xbmc
        import service
        player = mock.Mock(**{"isPlaying.return_value": True,
                              "getPlayingFile.return_value": "tcp://127.0.0.1:1"})
        state = {"owned": True, "av_ready": True, "pending_info_tag": None,
                 "player": player, "playback_url": "tcp://127.0.0.1:1"}
        xbmc.builtins_executed.clear()
        self.assertEqual("stop_queued", service._release_owned_player_async(state))
        player.stop.assert_not_called()
        self.assertIn("PlayerControl(Stop)", xbmc.builtins_executed)
        self.assertFalse(state["owned"])

    def test_foreign_playback_is_left_alone(self):
        import xbmc
        import service
        player = mock.Mock(**{"isPlaying.return_value": True,
                              "getPlayingFile.return_value": "/storage/movie.mkv"})
        state = {"owned": True, "player": player, "playback_url": "tcp://127.0.0.1:1"}
        xbmc.builtins_executed.clear()
        self.assertEqual("not_playing", service._release_owned_player_async(state))
        self.assertEqual([], xbmc.builtins_executed)
