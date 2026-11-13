"""Minimal xbmcvfs API stub used only by the service lifecycle test."""

translated_paths = []
created_paths = []


def translatePath(path):
    translated_paths.append(path)
    return "/kodi/profile/addon_data/service.soloist.native"


def exists(path):
    return True


def mkdirs(path):
    created_paths.append(path)
    return True
