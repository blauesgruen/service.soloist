"""Minimal xbmcaddon API stub used by structural tests."""


class Addon:
    def getAddonInfo(self, key):
        if key == "profile":
            return "special://profile/addon_data/service.soloist.native/"
        if key == "id":
            return "service.soloist.native"
        raise KeyError(key)

    def getSettingBool(self, setting_id):
        return False

    def getLocalizedString(self, string_id):
        return "localized:{}".format(string_id)
