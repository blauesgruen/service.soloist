"""Small Kodi status view for the Etappe 2 add-on skeleton."""

import xbmcaddon
import xbmcgui


def show_status():
    """Show the current implementation boundary in Kodi."""
    addon = xbmcaddon.Addon()
    xbmcgui.Dialog().ok(
        addon.getLocalizedString(32002), addon.getLocalizedString(32003)
    )


if __name__ == "__main__":
    show_status()
