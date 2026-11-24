"""Progress dialog while Soloist is downloaded from Spotify."""

import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import xbmcgui  # noqa: E402
import menu  # noqa: E402
import service  # noqa: E402
from runtime import install_soloist  # noqa: E402
from test_soloist_runtime import FakeResponse, make_archive  # noqa: E402


class FakeWindow:
    def __init__(self):
        self.properties = {}

    def setProperty(self, key, value):
        self.properties[key] = value

    def getProperty(self, key):
        return self.properties.get(key, "")

    def clearProperty(self, key):
        self.properties.pop(key, None)


class ProgressTests(unittest.TestCase):
    def test_download_reports_bytes_and_verification(self):
        archive = make_archive()
        response = FakeResponse(archive)
        response.headers = {"Content-Length": str(len(archive))}
        events = []
        with tempfile.TemporaryDirectory() as data_dir:
            install_soloist(data_dir, opener=lambda *a, **k: response, platform="arm64",
                            runner=lambda *a, **k: SimpleNamespace(
                                returncode=0, stdout="soloist 1.4.0 (linux/aarch64)"),
                            progress=lambda *event: events.append(event))
        self.assertEqual(("download", len(archive), len(archive)), events[-2])
        self.assertEqual(("verify", 0, 0), events[-1])

    def test_service_publishes_whole_percent_steps_for_the_request(self):
        window = FakeWindow()
        report = service._download_progress(window, "req")
        report("download", 512 * 1024, 2 * 1024 * 1024)
        state = json.loads(window.getProperty(service.PROGRESS_PROPERTY))
        self.assertEqual(("req", "download", 25), (state["request_id"], state["stage"],
                                                   state["percent"]))
        window.clearProperty(service.PROGRESS_PROPERTY)
        report("download", 512 * 1024 + 10, 2 * 1024 * 1024)  # same percent and MB
        self.assertEqual("", window.getProperty(service.PROGRESS_PROPERTY))

    def test_menu_dialog_follows_progress_and_closes(self):
        window = FakeWindow()
        xbmcgui.DialogProgress.instances.clear()
        progress = menu._DownloadProgress(window, "req")
        progress.update()
        self.assertEqual([], xbmcgui.DialogProgress.instances)  # nothing published yet
        report = service._download_progress(window, "req")
        report("download", 6 * 1024 * 1024, 12 * 1024 * 1024)
        progress.update()
        report("verify", 0, 0)
        progress.update()
        progress.close()
        dialog = xbmcgui.DialogProgress.instances[0]
        self.assertEqual(50, dialog.updates[0][0])
        self.assertIn("6.0 / 12.0 MB", dialog.updates[0][1])
        self.assertEqual(100, dialog.updates[-1][0])
        self.assertTrue(dialog.closed)

    def test_progress_of_another_request_is_ignored(self):
        window = FakeWindow()
        xbmcgui.DialogProgress.instances.clear()
        service._download_progress(window, "other")("download", 1, 2)
        menu._DownloadProgress(window, "req").update()
        self.assertEqual([], xbmcgui.DialogProgress.instances)


if __name__ == "__main__":
    unittest.main()
