"""Info log lines are bound to the diagnostics switch (0.3.98)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import xbmc  # noqa: E402
import service  # noqa: E402


class LogGateTests(unittest.TestCase):
    def setUp(self):
        xbmc.logged_messages.clear()
        self.addCleanup(service._set_info_logging, None)

    def levels(self):
        return [level for _, level in xbmc.logged_messages]

    def test_info_is_debug_while_diagnostics_off(self):
        service._set_info_logging(lambda: False)
        service._safe_log("info")
        service._safe_log("warning", level=xbmc.LOGWARNING)
        service._safe_log("error", level=xbmc.LOGERROR)
        self.assertEqual([xbmc.LOGDEBUG, xbmc.LOGWARNING, xbmc.LOGERROR], self.levels())

    def test_info_stays_info_with_diagnostics_on(self):
        service._set_info_logging(lambda: True)
        service._safe_log("info")
        self.assertEqual([xbmc.LOGINFO], self.levels())

    def test_api_key_is_still_redacted(self):
        service._set_info_logging(lambda: True)
        service._safe_log("key=spak_secret", api_key="spak_secret")
        self.assertIn("[redacted]", xbmc.logged_messages[0][0])
        self.assertNotIn("spak_secret", xbmc.logged_messages[0][0])


if __name__ == "__main__":
    unittest.main()
