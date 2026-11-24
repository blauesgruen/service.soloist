"""Automatic Soloist refresh before and after Spotify's 90-day limit."""

import datetime
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import service  # noqa: E402
from runtime import SoloistRuntimeError, build_date, expiry_date, refresh_state  # noqa: E402
from soloist_update import RETRY_SECONDS, SoloistUpdater  # noqa: E402

REAL = "soloist 1.4.0.7 build 1795456923 (20261123) (gcedbef4d51) (linux/aarch64)"
OLD = "soloist 1.3.10.68 build 1794528096 (20261113) (g19412df6ea) (linux/aarch64)"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class LifetimeTests(unittest.TestCase):
    def test_build_and_expiry_date_from_real_version_output(self):
        self.assertEqual(datetime.date(2026, 11, 23), build_date(REAL))
        self.assertEqual(datetime.date(2027, 2, 21), expiry_date(REAL))
        self.assertIsNone(build_date("soloist 1.4.0 (linux/arm)"))

    def test_refresh_window(self):
        day = datetime.date
        self.assertEqual("ok", refresh_state(OLD, day(2027, 1, 11)))      # 31 days left
        self.assertEqual("due", refresh_state(OLD, day(2027, 1, 12)))     # 30 days left
        self.assertEqual("due", refresh_state(OLD, day(2027, 2, 10)))
        self.assertEqual("expired", refresh_state(OLD, day(2027, 2, 11)))
        self.assertEqual("unknown", refresh_state("soloist", day(2027, 2, 11)))


class UpdaterTests(unittest.TestCase):
    def make(self, installer):
        clock = Clock()
        updater = SoloistUpdater("/data", lambda message: None, installer=installer, clock=clock)
        updater.note_installed(OLD, "arm64")
        return updater, clock

    def finish(self, updater):
        updater.thread.join(5)
        return updater.take_result()

    def test_successful_download_marks_restart(self):
        calls = []

        def installer(path, platform):
            calls.append((path, platform))
            return "/data/soloist/bin/soloist", REAL

        updater, _ = self.make(installer)
        self.assertTrue(updater.start())
        self.assertEqual((True, REAL), self.finish(updater))
        self.assertEqual([("/data", "arm64")], calls)
        self.assertTrue(updater.restart_pending)
        self.assertEqual(REAL, updater.version)
        self.assertIsNone(updater.take_result())

    def test_failed_download_is_retried_after_a_day_or_when_forced(self):
        def installer(path, platform):
            raise SoloistRuntimeError("Der Download von Spotify ist fehlgeschlagen")

        updater, clock = self.make(installer)
        self.assertTrue(updater.start())
        self.assertEqual(False, self.finish(updater)[0])
        self.assertFalse(updater.restart_pending)
        self.assertFalse(updater.start())
        self.assertTrue(updater.start(force=True))
        self.finish(updater)
        clock.now += RETRY_SECONDS
        self.assertTrue(updater.start())
        self.finish(updater)

    def test_tick_starts_only_when_due(self):
        updater, clock = self.make(lambda path, platform: ("/x", REAL))
        clock.now += 13 * 3600
        self.assertFalse(updater.tick(datetime.date(2026, 12, 1)))
        clock.now += 13 * 3600
        self.assertTrue(updater.tick(datetime.date(2027, 1, 20)))
        self.finish(updater)


class FakeAddon:
    def getSetting(self, name):
        return "Kodi Soloist" if name == "device_name" else ""


class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = tmp.name
        self.binary = os.path.join(self.data, "soloist", "bin", "soloist")
        os.makedirs(os.path.dirname(self.binary))
        with open(self.binary, "wb") as handle:
            handle.write(b"\x7fELF\x02\x01" + bytes(12) + (183).to_bytes(2, "little"))
        for patch in (mock.patch.object(service, "load_api_key", return_value="key"),
                      mock.patch.object(service, "detect_platform", return_value="arm64"),
                      mock.patch.object(service, "_notify")):
            patch.start()
            self.addCleanup(patch.stop)
        self.updater = SoloistUpdater(self.data, lambda message: None)
        self.process = mock.Mock()
        self.process.is_running.return_value = False
        self.process.start.return_value = "already_running"
        self.process.api_key = "key"

    def start(self, version, today):
        with mock.patch.object(service, "installed_version", return_value=version), \
                mock.patch("runtime.datetime") as fake_datetime, \
                mock.patch.object(service, "install_soloist",
                                  return_value=(self.binary, REAL)) as install, \
                mock.patch.object(self.updater, "start") as background:
            fake_datetime.date.today.return_value = today
            fake_datetime.timedelta = datetime.timedelta
            fake_datetime.date.side_effect = datetime.date
            service._start_soloist(FakeAddon(), self.data, self.process,
                                   mock.Mock(**{"availability.return_value": None}),
                                   mock.Mock(), updater=self.updater)
        return install, background

    def test_current_build_is_left_alone(self):
        install, background = self.start(OLD, datetime.date(2026, 12, 1))
        install.assert_not_called()
        background.assert_not_called()

    def test_build_close_to_expiry_updates_in_background(self):
        install, background = self.start(OLD, datetime.date(2027, 1, 20))
        install.assert_not_called()
        background.assert_called_once()

    def test_expired_build_is_replaced_before_start(self):
        install, background = self.start(OLD, datetime.date(2027, 2, 12))
        install.assert_called_once_with(self.data, platform="arm64")
        background.assert_not_called()
        self.assertEqual(REAL, self.updater.version)

    def restart_case(self, owned, status):
        self.updater.note_installed(REAL, "arm64")
        self.updater.restart_pending = True
        self.process.is_running.return_value = True
        state = {"owned": owned, "last_status": status, "soloist_updater": self.updater}
        with mock.patch.object(service, "_shutdown_soloist") as shutdown, \
                mock.patch.object(service, "_start_soloist", return_value="started") as start:
            service._service_soloist_update(FakeAddon(), self.data, self.process, mock.Mock(),
                                            mock.Mock(), state)
        return shutdown, start

    def test_new_build_restarts_soloist_only_when_idle(self):
        shutdown, start = self.restart_case(False, "idle")
        shutdown.assert_called_once()
        start.assert_called_once()
        self.assertFalse(self.updater.restart_pending)

    def test_restart_while_spotify_plays_elsewhere(self):
        self.updater.note_installed(REAL, "arm64")
        self.updater.restart_pending = True
        self.process.is_running.return_value = True
        state = {"owned": False, "last_status": "playing", "playback": {"is_active": False},
                 "soloist_updater": self.updater}
        with mock.patch.object(service, "_shutdown_soloist") as shutdown, \
                mock.patch.object(service, "_start_soloist", return_value="started"):
            service._service_soloist_update(FakeAddon(), self.data, self.process, mock.Mock(),
                                            mock.Mock(), state)
        shutdown.assert_called_once()

    def test_no_restart_while_playing(self):
        shutdown, start = self.restart_case(True, "playing")
        shutdown.assert_not_called()
        start.assert_not_called()
        self.assertTrue(self.updater.restart_pending)

    def test_deliberately_stopped_soloist_is_not_restarted(self):
        self.updater.restart_pending = True
        state = {"soloist_updater": self.updater}
        with mock.patch.object(service, "_start_soloist") as start:
            service._service_soloist_update(FakeAddon(), self.data, self.process, mock.Mock(),
                                            mock.Mock(), state)
        start.assert_not_called()
        self.assertFalse(self.updater.restart_pending)

    def test_expired_exit_restarts_after_download(self):
        self.updater.note_installed(REAL, "arm64")
        self.updater.result = (True, REAL)
        state = {"soloist_updater": self.updater, "restart_after_update": True}
        with mock.patch.object(service, "_start_soloist", return_value="started") as start:
            service._service_soloist_update(FakeAddon(), self.data, self.process, mock.Mock(),
                                            mock.Mock(), state)
        start.assert_called_once()
        self.assertNotIn("restart_after_update", state)


if __name__ == "__main__":
    unittest.main()
