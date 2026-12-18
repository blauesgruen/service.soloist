"""Artist logo and photo from fanart.tv, fetched off the Kodi and audio paths.

Input is a MusicBrainz artist ID (from musicbrainz.py). One worker thread
asks https://webservice.fanart.tv/v3/music/{mbid}; results are cached on
disk: hits 7 days, misses 24 hours, errors 15 minutes. Without an API key
nothing is requested.
"""

import json
import os
import queue
import re
import threading
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

FANART_URL = "https://webservice.fanart.tv/v3/music/{mbid}?api_key={key}"
REQUEST_TIMEOUT_SECONDS = 5
MIN_REQUEST_INTERVAL_SECONDS = 0.5
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_CACHE_ENTRIES = 1000
HIT_CACHE_SECONDS = 7 * 24 * 60 * 60
MISS_CACHE_SECONDS = 24 * 60 * 60
ERROR_CACHE_SECONDS = 15 * 60
BUSY_RETRY_SECONDS = 2 * 60
BUSY_HTTP_CODES = (429, 502, 503, 504)
MAX_URL_LENGTH = 2048
_MBID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_KEY_RE = re.compile(r"^[A-Za-z0-9]{8,64}$")

LOGO_TYPES = ("hdmusiclogo", "musiclogo")
PHOTO_TYPES = ("artistthumb",)
DISC_TYPES = ("cdart",)
MAX_ALBUMS = 300


MAX_PHOTOS = 10


def ranked_images(data, types, limit=MAX_PHOTOS):
    """All usable image URLs of the types, most liked first."""
    if not isinstance(data, dict):
        return []
    entries = []
    for kind in types:
        entries += [entry for entry in (data.get(kind) or []) if isinstance(entry, dict)
                    and _valid_url(entry.get("url"))]
    ranked = sorted(enumerate(entries), key=lambda pair: (-_likes(pair[1]), pair[0]))
    urls = []
    for _, entry in ranked:
        if entry["url"] not in urls:
            urls.append(entry["url"])
    return urls[:limit]


def disc_art_by_release_group(data):
    """{release-group MBID: most-liked cdart URL} from an artist answer."""
    albums = data.get("albums") if isinstance(data, dict) else None
    found = {}
    if not isinstance(albums, dict):
        return found
    for group, album in list(albums.items())[:MAX_ALBUMS]:
        group = str(group).lower()
        url = pick_image(album, DISC_TYPES)
        if _MBID_RE.match(group) and url:
            found[group] = url
    return found


def pick_image(data, types):
    """URL of the most-liked image of the first type present, else ""."""
    if not isinstance(data, dict):
        return ""
    for kind in types:
        entries = [entry for entry in (data.get(kind) or []) if isinstance(entry, dict)
                   and _valid_url(entry.get("url"))]
        if not entries:
            continue
        best = entries[0]
        best_likes = _likes(best)
        for entry in entries[1:]:
            if _likes(entry) > best_likes:
                best, best_likes = entry, _likes(entry)
        return best["url"]
    return ""


def _likes(entry):
    try:
        return int(entry.get("likes") or 0)
    except (TypeError, ValueError):
        return 0


def _valid_url(value):
    return (isinstance(value, str) and value.startswith("https://")
            and len(value) <= MAX_URL_LENGTH and not any(c.isspace() for c in value))


class FanartResolver:
    """Return cached artwork for an MBID, or queue one background request."""

    def __init__(self, cache_path, api_key, user_agent, logger, opener=None, clock=None):
        self.cache_path = cache_path
        self.api_key = api_key          # callable returning the current key ("" = off)
        self.user_agent = user_agent
        self.logger = logger
        self.opener = opener or urlopen
        self.clock = clock or time.time
        self._lock = threading.Lock()
        self._cache = self._load_cache()
        self._pending = set()
        self._requests = queue.Queue(maxsize=32)
        self._stop_event = threading.Event()
        self._thread = None
        self._last_request_at = 0.0

    def lookup(self, mbid):
        """{"logo": url, "photo": url, "cdart": {release group: url}} when known
        (values may be empty), else None."""
        mbid = (mbid or "").lower()
        if not _MBID_RE.match(mbid):
            return {"logo": "", "photo": "", "photos": [], "cdart": {}}
        key = self._key()
        if not key:
            return {"logo": "", "photo": "", "photos": [], "cdart": {}}
        with self._lock:
            entry = self._cache.get(mbid)
            if entry and entry.get("expires_at", 0) > self.clock():
                return {"logo": entry.get("logo", ""), "photo": entry.get("photo", ""),
                        "photos": list(entry.get("photos") or []),
                        "cdart": dict(entry.get("cdart") or {})}
            if mbid not in self._pending:
                try:
                    self._requests.put_nowait(mbid)
                except queue.Full:
                    return None
                self._pending.add(mbid)
                if self._thread is None or not self._thread.is_alive():
                    self._thread = threading.Thread(target=self._run, name="soloist-fanart",
                                                    daemon=True)
                    self._thread.start()
        return None

    def close(self):
        self._stop_event.set()
        try:
            self._requests.put_nowait(None)
        except queue.Full:
            pass
        if self._thread is not None:
            self._thread.join(timeout=0.1)

    def _key(self):
        try:
            key = (self.api_key() or "").strip()
        except Exception:
            return ""
        return key if _KEY_RE.match(key) else ""

    def _run(self):
        while not self._stop_event.is_set():
            try:
                mbid = self._requests.get(timeout=1.0)
            except queue.Empty:
                continue
            if mbid is None:
                return
            try:
                entry = self._fetch(mbid)
            except InterruptedError:
                return
            except Exception as error:  # network, HTTP, JSON: log only
                busy = isinstance(error, HTTPError) and error.code in BUSY_HTTP_CODES
                lifetime = BUSY_RETRY_SECONDS if busy else ERROR_CACHE_SECONDS
                if isinstance(error, HTTPError) and error.code in (401, 403):
                    detail = "HTTP {}, API-Schlüssel abgelehnt?".format(error.code)
                elif isinstance(error, HTTPError):
                    detail = "HTTP {}".format(error.code)
                else:
                    detail = type(error).__name__
                self.logger("fanart.tv-Abfrage fehlgeschlagen ({}); neuer Versuch in {} min.".format(
                    detail, lifetime // 60))
                entry = {"logo": "", "photo": "", "photos": [], "cdart": {},
                         "expires_at": self.clock() + lifetime}
            with self._lock:
                self._cache[mbid] = entry
                self._pending.discard(mbid)
                self._trim_cache()
                self._save_cache()

    def _fetch(self, mbid):
        key = self._key()
        if not key:
            return {"logo": "", "photo": "", "photos": [], "cdart": {},
                    "expires_at": self.clock() + ERROR_CACHE_SECONDS}
        self._wait_for_request_slot()
        request = Request(FANART_URL.format(mbid=quote(mbid), key=quote(key)),
                          headers={"Accept": "application/json",
                                   "User-Agent": self.user_agent})
        try:
            with self.opener(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            if error.code == 404:
                return {"logo": "", "photo": "", "photos": [], "cdart": {},
                        "expires_at": self.clock() + MISS_CACHE_SECONDS}
            raise
        if len(body) > MAX_RESPONSE_BYTES:
            raise ValueError("fanart.tv-Antwort zu groß")
        data = json.loads(body.decode("utf-8"))
        logo = pick_image(data, LOGO_TYPES)
        photo = pick_image(data, PHOTO_TYPES)
        cdart = disc_art_by_release_group(data)
        photos = ranked_images(data, PHOTO_TYPES)
        lifetime = HIT_CACHE_SECONDS if (logo or photo or cdart) else MISS_CACHE_SECONDS
        return {"logo": logo, "photo": photo, "photos": photos, "cdart": cdart,
                "expires_at": self.clock() + lifetime}

    def _wait_for_request_slot(self):
        if self._stop_event.is_set():
            raise InterruptedError("fanart.tv-Abfrage beendet")
        delay = MIN_REQUEST_INTERVAL_SECONDS - (time.monotonic() - self._last_request_at)
        if delay > 0 and self._stop_event.wait(delay):
            raise InterruptedError("fanart.tv-Abfrage beendet")
        self._last_request_at = time.monotonic()

    def _load_cache(self):
        try:
            with open(self.cache_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        cache = {}
        if isinstance(data, dict):
            for mbid, entry in list(data.items())[:MAX_CACHE_ENTRIES]:
                if (isinstance(mbid, str) and _MBID_RE.match(mbid) and isinstance(entry, dict)
                        and isinstance(entry.get("expires_at"), (int, float))):
                    cdart = entry.get("cdart")
                    photos = entry.get("photos")
                    current = isinstance(cdart, dict) and isinstance(photos, list)
                    cache[mbid] = {
                        "photos": [url for url in photos if _valid_url(url)][:MAX_PHOTOS]
                        if isinstance(photos, list) else [],
                        "logo": entry.get("logo") if _valid_url(entry.get("logo")) else "",
                        "photo": entry.get("photo") if _valid_url(entry.get("photo")) else "",
                        "cdart": {group: url for group, url in cdart.items()
                                  if isinstance(group, str) and _MBID_RE.match(group)
                                  and _valid_url(url)} if isinstance(cdart, dict) else {},
                        # Entries from before 0.3.107 (CD art) or 0.3.112 (photo
                        # list) are fetched again.
                        "expires_at": float(entry["expires_at"]) if current else 0.0,
                    }
        return cache

    def _trim_cache(self):
        if len(self._cache) <= MAX_CACHE_ENTRIES:
            return
        for mbid, _ in sorted(self._cache.items(),
                              key=lambda item: item[1].get("expires_at", 0))[
                                  :len(self._cache) - MAX_CACHE_ENTRIES]:
            self._cache.pop(mbid, None)

    def _save_cache(self):
        directory = os.path.dirname(self.cache_path)
        temporary = self.cache_path + ".tmp"
        try:
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(self._cache, handle)
            os.replace(temporary, self.cache_path)
        except OSError as error:
            self.logger("fanart.tv-Cache nicht gespeichert ({}).".format(type(error).__name__))
