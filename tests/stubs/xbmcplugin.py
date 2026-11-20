"""Record resolution requests without simulating Kodi playback."""

resolved = []


def setResolvedUrl(handle, succeeded, item):
    resolved.append((handle, succeeded, item))
