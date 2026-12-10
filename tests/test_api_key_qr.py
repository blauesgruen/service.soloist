"""QR code to Spotify's API-key page in settings, menu and setup (0.3.101)."""

import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
ADDON_DIR = ROOT / "service.soloist.native"
sys.path.insert(0, str(ROOT / "tests" / "stubs"))
sys.path.insert(0, str(ADDON_DIR))

import menu  # noqa: E402
import xbmcgui  # noqa: E402

URL = "https://developer.spotify.com/dashboard/soloist"


class FakeAddon:
    def getAddonInfo(self, key):
        return str(ADDON_DIR) if key == "path" else ""

    def getLocalizedString(self, string_id):
        return "text:{}".format(string_id)


def png_size(path):
    with open(path, "rb") as handle:
        data = handle.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


class ApiKeyQrTests(unittest.TestCase):
    def setUp(self):
        xbmcgui.WindowDialog.shown.clear()

    def test_images_ship_with_the_addon(self):
        width, height = png_size(ADDON_DIR / menu.QR_IMAGE)
        self.assertEqual(width, height)
        self.assertGreaterEqual(width, 300)
        png_size(ADDON_DIR / menu.PANEL_IMAGE)

    def test_window_shows_code_address_and_hint(self):
        window = menu._ApiKeyQrWindow(FakeAddon())
        images = [c.args[4] for c in window.controls if isinstance(c, xbmcgui.ControlImage)]
        self.assertIn(os.path.join(str(ADDON_DIR), menu.QR_IMAGE), images)
        labels = [c.args[4] for c in window.controls if isinstance(c, xbmcgui.ControlLabel)]
        self.assertIn(URL, labels)
        self.assertIn("text:32087", labels)
        boxes = [c for c in window.controls if isinstance(c, xbmcgui.ControlTextBox)]
        self.assertEqual("text:32088", boxes[0].text)

    def test_back_closes_other_keys_do_not(self):
        window = menu._ApiKeyQrWindow(FakeAddon())
        window.onAction(SimpleNamespace(getId=lambda: 107))  # mouse move
        self.assertFalse(window.closed)
        window.onAction(SimpleNamespace(getId=lambda: 92))  # back
        self.assertTrue(window.closed)

    def test_setting_runs_the_qr_script(self):
        settings = ET.parse(ADDON_DIR / "resources" / "settings.xml").getroot()
        setting = settings.find(".//setting[@id='api_key_qr']")
        self.assertEqual("RunScript(service.soloist.native,api_key_qr)",
                         setting.find("control/data").text)
        for language in ("de_de", "en_gb"):
            text = (ADDON_DIR / "resources" / "language" / ("resource.language." + language)
                    / "strings.po").read_text(encoding="utf-8")
            for string_id in (32085, 32086, 32087, 32088):
                self.assertIn('msgctxt "#{}"'.format(string_id), text)

    def test_setup_without_key_shows_the_code_first(self):
        with tempfile.TemporaryDirectory() as data, \
                mock.patch.object(menu, "_data_path", return_value=data), \
                mock.patch.object(menu, "_save_key") as save_key, \
                mock.patch.object(menu, "show_api_key_qr") as show_qr:
            order = []
            show_qr.side_effect = lambda addon: order.append("qr")
            save_key.side_effect = lambda addon: order.append("input")
            menu._start(FakeAddon())
        self.assertEqual(["qr", "input"], order)

    def test_qr_png_is_a_valid_image(self):
        # The IDAT stream must inflate; a truncated file would show nothing in Kodi.
        data = (ADDON_DIR / menu.QR_IMAGE).read_bytes()
        position, idat = 8, b""
        while position < len(data):
            length = int.from_bytes(data[position:position + 4], "big")
            kind = data[position + 4:position + 8]
            if kind == b"IDAT":
                idat += data[position + 8:position + 8 + length]
            position += 12 + length
        self.assertTrue(zlib.decompress(idat))


if __name__ == "__main__":
    unittest.main()
