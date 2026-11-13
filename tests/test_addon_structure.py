"""Minimal structure and Kodi lifecycle checks for Etappe 2."""

import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADDON_DIR = ROOT / "service.soloist.native"
STUB_DIR = ROOT / "tests" / "stubs"
sys.path.insert(0, str(STUB_DIR))
sys.path.insert(0, str(ADDON_DIR))

import menu
import service
import xbmc
import xbmcgui
import xbmcvfs


class AddonStructureTests(unittest.TestCase):
    def test_manifest_declares_stable_id_and_kodi_entry_points(self):
        manifest = ET.parse(ADDON_DIR / "addon.xml").getroot()
        self.assertEqual("service.soloist.native", manifest.attrib["id"])
        self.assertEqual(ADDON_DIR.name, manifest.attrib["id"])

        extensions = {
            extension.attrib.get("point"): extension
            for extension in manifest.findall("extension")
        }
        self.assertEqual(
            "service.py", extensions["xbmc.service"].attrib["library"]
        )
        self.assertEqual(
            "menu.py", extensions["xbmc.python.script"].attrib["library"]
        )
        self.assertEqual(
            "executable",
            extensions["xbmc.python.script"].findtext("provides"),
        )
        self.assertEqual("linux", manifest.findtext(
            "extension[@point='xbmc.addon.metadata']/platform"
        ))
        python_import = manifest.find("requires/import[@addon='xbmc.python']")
        self.assertIsNotNone(python_import)
        self.assertEqual("3.0.0", python_import.attrib["version"])

    def test_settings_and_bilingual_catalogues_exist(self):
        settings = ET.parse(ADDON_DIR / "resources" / "settings.xml").getroot()
        self.assertEqual("1", settings.attrib["version"])
        self.assertEqual("service.soloist.native", settings.find("section").attrib["id"])
        self.assertEqual(
            "show_startup_notification",
            settings.find(".//setting").attrib["id"],
        )

        for language in ("de_de", "en_gb"):
            catalogue = (
                ADDON_DIR
                / "resources"
                / "language"
                / "resource.language.{}".format(language)
                / "strings.po"
            )
            self.assertTrue(catalogue.is_file(), str(catalogue))
            self.assertIn('msgctxt "#32003"', catalogue.read_text(encoding="utf-8"))

    def test_service_uses_kodi_profile_and_shutdown_signal(self):
        service.run_service()

        self.assertEqual(
            ["special://profile/addon_data/service.soloist.native/"],
            xbmcvfs.translated_paths,
        )
        self.assertIn(
            ("[service.soloist.native] Kodi-Shutdown erkannt", xbmc.LOGINFO),
            xbmc.logged_messages,
        )
        self.assertEqual(2, xbmc.Monitor.last_instance.calls)

    def test_script_menu_opens_status_dialog(self):
        menu.show_status()
        self.assertEqual(
            [("localized:32002", "localized:32003")], xbmcgui.dialogs
        )


if __name__ == "__main__":
    unittest.main()
