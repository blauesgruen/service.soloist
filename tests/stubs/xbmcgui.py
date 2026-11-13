"""Minimal xbmcgui API stub used only by structural tests."""

notifications = []
dialogs = []


class Dialog:
    def notification(self, heading, message):
        notifications.append((heading, message))

    def ok(self, heading, message):
        dialogs.append((heading, message))
