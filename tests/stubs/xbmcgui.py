"""Minimal xbmcgui API stub used only by structural tests."""

notifications = []
dialogs = []
list_items = []
selected_index = 0
input_value = ""
yesno_value = True
window_properties = {}

INPUT_ALPHANUM = 0
ALPHANUM_HIDE_INPUT = 2
NOTIFICATION_INFO = "info"
NOTIFICATION_ERROR = "error"


class Window:
    def __init__(self, window_id):
        self.window_id = window_id

    def setProperty(self, key, value):
        window_properties[key] = value

    def getProperty(self, key):
        return window_properties.get(key, "")

    def clearProperty(self, key):
        window_properties.pop(key, None)


class Dialog:
    def notification(self, heading, message, icon=None, time=5000, sound=True):
        notifications.append((heading, message, icon))

    def ok(self, heading, message):
        dialogs.append((heading, message))

    def input(self, heading, defaultt="", type=INPUT_ALPHANUM, option=0):
        return input_value

    def yesno(self, heading, message, nolabel="No", yeslabel="Yes", autoclose=0):
        return yesno_value

    def select(self, heading, options):
        return selected_index


class ListItem:
    def __init__(self, label="", path="", offscreen=False):
        self.label = label
        self.offscreen = offscreen
        self.path = path
        self.info = {}
        self.art = {}
        self.properties = {}
        self.music_info_tag = MusicInfoTag()
        list_items.append(self)

    def setInfo(self, info_type, labels):
        self.info[info_type] = labels

    def setArt(self, values):
        self.art.update(values)

    def setMimeType(self, value):
        self.mime_type = value

    def setPath(self, path):
        self.path = path

    def getPath(self):
        return self.path

    def setLabel(self, label):
        self.label = label

    def setProperty(self, key, value):
        self.properties[key] = value

    def setContentLookup(self, value):
        self.content_lookup = value

    def getMusicInfoTag(self):
        return self.music_info_tag


class MusicInfoTag:
    def __init__(self):
        self.values = {}

    def setTitle(self, value):
        self.values["title"] = value

    def getTitle(self):
        return self.values.get("title", "")

    def getArtist(self):
        return self.values.get("artist", "")

    def setArtist(self, value):
        self.values["artist"] = value

    def setAlbum(self, value):
        self.values["album"] = value

    def setAlbumArtist(self, value):
        self.values["albumartist"] = value

    def setYear(self, value):
        self.values["year"] = value

    def setComment(self, value):
        self.values["comment"] = value

    def setDuration(self, value):
        self.values["duration"] = value

    def setMediaType(self, value):
        self.values["mediatype"] = value

    def setMusicBrainzArtistID(self, values):
        self.values["musicbrainzartistid"] = values


current_window_id = 10000
current_dialog_id = 9999


def getCurrentWindowId():
    return current_window_id


def getCurrentWindowDialogId():
    return current_dialog_id


class DialogProgress:
    instances = []

    def __init__(self):
        self.updates = []
        self.created = None
        self.closed = False
        DialogProgress.instances.append(self)

    def create(self, heading, message=""):
        self.created = (heading, message)

    def update(self, percent, message=""):
        self.updates.append((percent, message))

    def iscanceled(self):
        return False

    def close(self):
        self.closed = True


class _Control:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.text = None

    def setText(self, text):
        self.text = text


class ControlImage(_Control):
    pass


class ControlLabel(_Control):
    pass


class ControlTextBox(_Control):
    pass


class WindowDialog:
    shown = []

    def __init__(self):
        self.controls = []
        self.closed = False

    def addControl(self, control):
        self.controls.append(control)

    def doModal(self):
        WindowDialog.shown.append(self)

    def close(self):
        self.closed = True
