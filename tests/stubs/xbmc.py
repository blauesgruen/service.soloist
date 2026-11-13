"""Minimal xbmc API stub used only by the service lifecycle test."""

LOGERROR = 4
LOGINFO = 1
logged_messages = []


class Monitor:
    abort_after = 2
    last_instance = None

    def __init__(self):
        self.calls = 0
        Monitor.last_instance = self

    def waitForAbort(self, timeout):
        self.calls += 1
        return self.calls >= self.abort_after


def log(message, level=LOGINFO):
    logged_messages.append((message, level))
