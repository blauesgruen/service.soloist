"""Kodi service entry point for the Etappe 2 skeleton."""

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs


ADDON_ID = "service.soloist.native"


def run_service():
    """Prepare the Kodi profile path and wait for Kodi's shutdown signal."""
    addon = xbmcaddon.Addon()
    monitor = xbmc.Monitor()

    profile_path = addon.getAddonInfo("profile")
    data_path = xbmcvfs.translatePath(profile_path)
    if not xbmcvfs.exists(data_path) and not xbmcvfs.mkdirs(data_path):
        xbmc.log(
            "[{}] Add-on-Profilverzeichnis konnte nicht angelegt werden".format(
                ADDON_ID
            ),
            xbmc.LOGERROR,
        )
        return

    xbmc.log("[{}] Service-Grundgeruest gestartet".format(ADDON_ID), xbmc.LOGINFO)
    if addon.getSettingBool("show_startup_notification"):
        xbmcgui.Dialog().notification(
            addon.getLocalizedString(32000), addon.getLocalizedString(32001)
        )

    while not monitor.waitForAbort(1):
        pass

    xbmc.log("[{}] Kodi-Shutdown erkannt".format(ADDON_ID), xbmc.LOGINFO)


if __name__ == "__main__":
    run_service()
