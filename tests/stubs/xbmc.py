"""Minimal xbmc API stub used only by the service lifecycle test."""

import json

LOGERROR = 4
LOGWARNING = 2
LOGINFO = 1
LOGDEBUG = 0
logged_messages = []
jsonrpc_calls = []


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


def executeJSONRPC(command):
    request = json.loads(command)
    jsonrpc_calls.append(request)
    if request.get("method") == "Player.Open":
        return '{"jsonrpc":"2.0","result":"OK","id":1}'
    return '{"jsonrpc":"2.0","result":{"canseek":false},"id":1}'


class Player:
    def __init__(self):
        self.playing = False
        self.played = []
        self.updated = []

    def isPlaying(self):
        return self.playing

    def getTime(self):
        return 0.0

    def getTotalTime(self):
        return 0.0

    def play(self, item, listitem=None):
        self.playing = True
        self.played.append((item, listitem))

    def updateInfoTag(self, item):
        self.updated.append(item)

    def pause(self):
        pass

    def stop(self):
        self.playing = False


builtins_executed = []
visible_conditions = set()


def executebuiltin(command, wait=False):
    builtins_executed.append(command)


def getCondVisibility(condition):
    return condition in visible_conditions


PLAYLIST_MUSIC = 0


class PlayList:
    """Kodi music playlist stub; tests put ListItem-like objects into items."""
    items = []

    def __init__(self, playlist_id):
        self.playlist_id = playlist_id

    def size(self):
        return len(PlayList.items)

    def __getitem__(self, index):
        return PlayList.items[index]

    def clear(self):
        PlayList.items.clear()
