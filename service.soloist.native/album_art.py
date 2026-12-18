"""CD art (discart) for the current album, fetched off the Kodi and audio paths.

Two background resolvers:

* LibraryAlbumArtResolver asks Kodi's music library (JSON-RPC
  AudioLibrary.GetAlbums) for the artist's albums and picks the one whose
  title matches. It returns the album's discart and its MusicBrainz
  release-group ID when the library has them.
* ReleaseGroupResolver finds the MusicBrainz release-group ID by artist MBID
  and album title. fanart.tv files CD art under that ID.

Spotify often appends "(Remastered 2011)" or "- Deluxe Edition"; titles are
compared with such suffixes removed, and only a single match counts.
"""

import json
import os
import queue
import re
import threading
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from musicbrainz import MUSICBRAINZ_BASE_URL, wait_for_musicbrainz_slot

REQUEST_TIMEOUT_SECONDS = 5
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_ALBUMS = 500
MAX_CACHE_ENTRIES = 1000
LIBRARY_CACHE_SECONDS = 300.0
LIBRARY_MISS_SECONDS = 60.0
HIT_CACHE_SECONDS = 365 * 24 * 60 * 60
MISS_CACHE_SECONDS = 7 * 24 * 60 * 60
ERROR_CACHE_SECONDS = 15 * 60
BUSY_RETRY_SECONDS = 2 * 60
BUSY_HTTP_CODES = (429, 502, 503, 504)
MAX_ART_LENGTH = 8192
_MBID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_EDITION_WORDS = ("remaster", "deluxe", "edition", "expanded", "anniversary", "version",
                  "bonus", "mono", "stereo", "reissue", "special", "legacy", "collector",
                  "mix")
_BRACKET_RE = re.compile(r"\s*[\(\[]([^\)\]]*)[\)\]]\s*$")
_DASH_RE = re.compile(r"\s+[-–—]\s+([^-–—]*)$")


def album_key(title):
    """Comparable album title: NFKC, casefold, edition suffixes removed."""
    if not isinstance(title, str):
        return ""
    text = unicodedata.normalize("NFKC", title).strip()
    while True:
        match = _BRACKET_RE.search(text) or _DASH_RE.search(text)
        if not match or not any(word in match.group(1).casefold() for word in _EDITION_WORDS):
            break
        text = text[:match.start()].rstrip()
    return " ".join(text.casefold().split())


def _name_key(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _valid_art(value):
    return (isinstance(value, str) and 0 < len(value) <= MAX_ART_LENGTH
            and not any(unicodedata.category(char) == "Cc" for char in value))


class _Worker:
    """One daemon thread serving a cache: lookup() never blocks."""

    thread_name = "soloist-album-art"
    failed_value = None

    def __init__(self, clock):
        self.clock = clock
        self._lock = threading.Lock()
        self._cache = {}
        self._pending = set()
        self._requests = queue.Queue(maxsize=32)
        self._stop_event = threading.Event()
        self._thread = None

    def _cached_or_queue(self, key, task):
        with self._lock:
            if self._stop_event.is_set():
                return None
            entry = self._cache.get(key)
            if entry and entry[1] > self.clock():
                return entry[0]
            # Expired: refresh in the background but keep answering with the
            # old value, so a periodic re-check never turns a hit into "open".
            stale = entry[0] if entry else None
            if key not in self._pending:
                try:
                    self._requests.put_nowait((key, task))
                except queue.Full:
                    return None
                self._pending.add(key)
                if self._thread is None or not self._thread.is_alive():
                    self._thread = threading.Thread(target=self._run, name=self.thread_name,
                                                    daemon=True)
                    self._thread.start()
        return stale

    def close(self):
        self._stop_event.set()
        try:
            self._requests.put_nowait(None)
        except queue.Full:
            pass
        if self._thread is not None:
            self._thread.join(timeout=0.1)

    def _run(self):
        while not self._stop_event.is_set():
            try:
                job = self._requests.get(timeout=1.0)
            except queue.Empty:
                continue
            if job is None:
                return
            key, task = job
            try:
                value, lifetime = self._resolve(task)
            except InterruptedError:
                return
            except Exception:  # never leave the key pending forever
                value, lifetime = self.failed_value, ERROR_CACHE_SECONDS
            with self._lock:
                self._cache[key] = (value, self.clock() + lifetime)
                self._pending.discard(key)
                if len(self._cache) > MAX_CACHE_ENTRIES:
                    for old, _ in sorted(self._cache.items(), key=lambda item: item[1][1])[
                            :len(self._cache) - MAX_CACHE_ENTRIES]:
                        self._cache.pop(old, None)
                self._stored()

    def _stored(self):
        pass


class LibraryAlbumArtResolver(_Worker):
    """lookup(artist, album): None while unknown, {} without a library match,
    else {"discart": url or "", "releasegroup": mbid or ""}."""

    thread_name = "soloist-library-album"
    failed_value = {}

    def __init__(self, execute_jsonrpc, logger, clock=None):
        super().__init__(clock or time.monotonic)
        self.execute_jsonrpc = execute_jsonrpc
        self.logger = logger

    def lookup(self, artist, album):
        if (not isinstance(artist, str) or not artist.strip() or len(artist) > 512
                or not album_key(album) or len(album) > 512):
            return {}
        return self._cached_or_queue((_name_key(artist), album_key(album)), (artist, album))

    def _resolve(self, task):
        artist, album = task
        try:
            found = self._query(artist, album)
        except Exception as error:
            self.logger("Kodi-Album-Abfrage fehlgeschlagen ({}).".format(type(error).__name__))
            return {}, LIBRARY_MISS_SECONDS
        return found, LIBRARY_CACHE_SECONDS if found else LIBRARY_MISS_SECONDS

    def _query(self, artist, album):
        request = {
            "jsonrpc": "2.0", "id": 1, "method": "AudioLibrary.GetAlbums",
            "params": {
                "filter": {"field": "artist", "operator": "is", "value": artist},
                "properties": ["title", "art", "musicbrainzreleasegroupid"],
                "limits": {"start": 0, "end": MAX_ALBUMS},
            },
        }
        raw = self.execute_jsonrpc(json.dumps(request, separators=(",", ":")))
        if not isinstance(raw, str) or len(raw.encode("utf-8")) > 4 * MAX_RESPONSE_BYTES:
            raise ValueError("invalid response")
        result = json.loads(raw).get("result")
        if not isinstance(result, dict):
            raise ValueError("invalid result")
        albums = result.get("albums", [])  # Kodi omits the list when nothing matches
        if not isinstance(albums, list):
            raise ValueError("invalid albums")
        wanted = album_key(album)
        matches = [entry for entry in albums
                   if isinstance(entry, dict) and album_key(entry.get("title")) == wanted]
        if len(matches) != 1:
            return {}
        entry = matches[0]
        art = entry.get("art") if isinstance(entry.get("art"), dict) else {}
        discart = art.get("discart")
        group = entry.get("musicbrainzreleasegroupid")
        return {"discart": discart if _valid_art(discart) else "",
                "releasegroup": group.lower() if isinstance(group, str)
                and _MBID_RE.match(group.lower()) else ""}


class ReleaseGroupResolver(_Worker):
    """lookup(artist_mbid, album): None while unknown, "" without a match,
    else the MusicBrainz release-group ID. Cached on disk."""

    thread_name = "soloist-release-group"
    failed_value = ""

    def __init__(self, cache_path, user_agent, logger, opener=None, clock=None,
                 musicbrainz_slot=None):
        super().__init__(clock or time.time)
        self.cache_path = cache_path
        self.user_agent = user_agent
        self.logger = logger
        self.opener = opener or urlopen
        self.musicbrainz_slot = musicbrainz_slot or wait_for_musicbrainz_slot
        self._cache = self._load_cache()

    def lookup(self, artist_mbid, album):
        artist_mbid = (artist_mbid or "").lower()
        wanted = album_key(album)
        if not _MBID_RE.match(artist_mbid) or not wanted or len(album) > 512:
            return ""
        return self._cached_or_queue(artist_mbid + "|" + wanted, (artist_mbid, album))

    def _resolve(self, task):
        artist_mbid, album = task
        try:
            group = self._search(artist_mbid, album)
        except InterruptedError:
            raise
        except Exception as error:
            busy = isinstance(error, HTTPError) and error.code in BUSY_HTTP_CODES
            lifetime = BUSY_RETRY_SECONDS if busy else ERROR_CACHE_SECONDS
            detail = ("HTTP {}".format(error.code) if isinstance(error, HTTPError)
                      else type(error).__name__)
            self.logger("MusicBrainz-Albumsuche fehlgeschlagen ({}); neuer Versuch in {} min."
                        .format(detail, lifetime // 60))
            return "", lifetime
        return group, HIT_CACHE_SECONDS if group else MISS_CACHE_SECONDS

    def _search(self, artist_mbid, album):
        wanted = album_key(album)
        title = wanted.replace("\\", "\\\\").replace('"', '\\"')
        query = 'releasegroup:"{}" AND arid:{}'.format(title, artist_mbid)
        self.musicbrainz_slot(self._stop_event)
        request = Request("{}/release-group/?{}".format(
            MUSICBRAINZ_BASE_URL, urlencode({"query": query, "fmt": "json", "limit": "10"})),
            headers={"Accept": "application/json", "User-Agent": self.user_agent})
        with self.opener(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise ValueError("response too large")
        data = json.loads(body.decode("utf-8"))
        groups = data.get("release-groups") if isinstance(data, dict) else None
        if not isinstance(groups, list):
            return ""
        matches = []
        for group in groups:
            if not isinstance(group, dict):
                continue
            group_id = str(group.get("id", "")).lower()
            if _MBID_RE.match(group_id) and album_key(group.get("title")) == wanted:
                primary = 0 if group.get("primary-type") == "Album" else 1
                matches.append((primary, -int(group.get("score") or 0), group_id))
        return sorted(matches)[0][2] if matches else ""

    def _load_cache(self):
        try:
            with open(self.cache_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        cache = {}
        if isinstance(data, dict):
            for key, entry in list(data.items())[:MAX_CACHE_ENTRIES]:
                if (isinstance(key, str) and isinstance(entry, list) and len(entry) == 2
                        and isinstance(entry[0], str) and (entry[0] == "" or _MBID_RE.match(entry[0]))
                        and isinstance(entry[1], (int, float))):
                    cache[key] = (entry[0], float(entry[1]))
        return cache

    def _stored(self):
        directory = os.path.dirname(self.cache_path)
        temporary = self.cache_path + ".tmp"
        try:
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump({key: list(value) for key, value in self._cache.items()}, handle)
            os.replace(temporary, self.cache_path)
        except OSError as error:
            self.logger("Album-ID-Cache nicht gespeichert ({}).".format(type(error).__name__))
