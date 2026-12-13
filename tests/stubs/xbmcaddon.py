"""Minimal xbmcaddon API stub used by structural tests."""


class Addon:
    settings = {"device_name": ""}

    def getAddonInfo(self, key):
        if key == "profile":
            return "special://profile/addon_data/service.soloist.native/"
        if key == "id":
            return "service.soloist.native"
        if key == "version":
            return "0.0.0-test"
        raise KeyError(key)

    def getSettingBool(self, setting_id):
        return False

    def getSetting(self, setting_id):
        return self.settings.get(setting_id, "")

    def setSetting(self, setting_id, value):
        self.settings[setting_id] = value

    def getLocalizedString(self, string_id):
        return "localized:{}".format(string_id)
