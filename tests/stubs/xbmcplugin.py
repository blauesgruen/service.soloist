"""Record resolution requests without simulating Kodi playback."""

resolved = []
directories = []


def addDirectoryItems(handle, items, total=0):
    directories.append((handle, list(items)))
    return True


def endOfDirectory(handle, succeeded=True, updateListing=False, cacheToDisc=True):
    directories.append((handle, "end", succeeded))


def setResolvedUrl(handle, succeeded, item):
    resolved.append((handle, succeeded, item))
