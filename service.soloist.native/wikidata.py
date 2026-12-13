"""Keyless artist photo: MusicBrainz -> Wikidata (P18) -> Wikimedia Commons.

Input is a MusicBrainz artist ID. One worker thread asks MusicBrainz for
the artist's Wikidata link (sharing MusicBrainz's one-request-per-second
slot with musicbrainz.py), reads the Wikidata image claim (P18) and asks
Commons for a 640 px thumbnail URL. Results are cached on disk: hits 30
days, misses 7 days, errors 15 minutes.
"""

import json
import os
import queue
import re
import threading
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from musicbrainz import MUSICBRAINZ_BASE_URL, wait_for_musicbrainz_slot

REQUEST_TIMEOUT_SECONDS = 5
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_CACHE_ENTRIES = 1000
HIT_CACHE_SECONDS = 30 * 24 * 60 * 60
MISS_CACHE_SECONDS = 7 * 24 * 60 * 60
ERROR_CACHE_SECONDS = 15 * 60
BUSY_RETRY_SECONDS = 2 * 60  # server overloaded or rate limited: retry soon
BUSY_HTTP_CODES = (429, 502, 503, 504)
THUMB_WIDTH = 640
MAX_URL_LENGTH = 2048
_MBID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_QID_RE = re.compile(r"^https?://(?:www\.)?wikidata\.org/wiki/(Q[1-9][0-9]{0,11})$")


def error_detail(step, error):
    """Short, safe log text: which step failed and how (no URLs, no data)."""
    if isinstance(error, HTTPError):
        return "{} HTTP {}".format(step, error.code)
    return "{} {}".format(step, type(error).__name__)


def retry_seconds(error):
    if isinstance(error, HTTPError) and error.code in BUSY_HTTP_CODES:
        return BUSY_RETRY_SECONDS
    return ERROR_CACHE_SECONDS


def wikidata_id(musicbrainz_artist):
    """Q-ID from a MusicBrainz artist with url-rels, else ""."""
    relations = musicbrainz_artist.get("relations") if isinstance(musicbrainz_artist, dict) else None
    for relation in relations or []:
        if not isinstance(relation, dict) or relation.get("type") != "wikidata":
            continue
        resource = (relation.get("url") or {}).get("resource") if isinstance(
            relation.get("url"), dict) else None
        match = _QID_RE.match(resource or "")
        if match:
            return match.group(1)
    return ""


def image_file(claims_response, qid):
    """File name of the first P18 (image) claim, else ""."""
    try:
        claims = claims_response["claims"]["P18"]
    except (KeyError, TypeError):
        return ""
    for claim in claims if isinstance(claims, list) else []:
        try:
            if claim.get("rank") == "deprecated":
                continue
            value = claim["mainsnak"]["datavalue"]["value"]
        except (KeyError, TypeError, AttributeError):
            continue
        if isinstance(value, str) and 0 < len(value) <= 512 and "/" not in value:
            return value
    return ""


def thumb_url(imageinfo_response):
    """Commons thumbnail URL from an imageinfo query, else ""."""
    try:
        pages = imageinfo_response["query"]["pages"]
    except (KeyError, TypeError):
        return ""
    for page in (pages.values() if isinstance(pages, dict) else []):
        for info in (page.get("imageinfo") or []) if isinstance(page, dict) else []:
            url = info.get("thumburl") if isinstance(info, dict) else None
            if (isinstance(url, str) and url.startswith("https://upload.wikimedia.org/")
                    and len(url) <= MAX_URL_LENGTH):
                return url
    return ""


class WikidataPhotoResolver:
    """lookup(mbid): None while unknown, "" without a photo, else the URL."""

    def __init__(self, cache_path, user_agent, logger, opener=None, clock=None,
                 musicbrainz_slot=None):
        self.cache_path = cache_path
        self.user_agent = user_agent
        self.logger = logger
        self.opener = opener or urlopen
        self.clock = clock or time.time
        self.musicbrainz_slot = musicbrainz_slot or wait_for_musicbrainz_slot
        self._lock = threading.Lock()
        self._cache = self._load_cache()
        self._pending = set()
        self._requests = queue.Queue(maxsize=32)
        self._stop_event = threading.Event()
        self._thread = None
        self._step = ""

    def lookup(self, mbid):
        mbid = (mbid or "").lower()
        if not _MBID_RE.match(mbid):
            return ""
        with self._lock:
            entry = self._cache.get(mbid)
            if entry and entry.get("expires_at", 0) > self.clock():
                return entry.get("photo", "")
            if mbid not in self._pending:
                try:
                    self._requests.put_nowait(mbid)
                except queue.Full:
                    return None
                self._pending.add(mbid)
                if self._thread is None or not self._thread.is_alive():
                    self._thread = threading.Thread(target=self._run, name="soloist-wikidata",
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

    def _run(self):
        while not self._stop_event.is_set():
            try:
                mbid = self._requests.get(timeout=1.0)
            except queue.Empty:
                continue
            if mbid is None:
                return
            try:
                photo = self._fetch(mbid)
                lifetime = HIT_CACHE_SECONDS if photo else MISS_CACHE_SECONDS
            except InterruptedError:
                return
            except Exception as error:  # network, HTTP, JSON: log only
                lifetime = retry_seconds(error)
                self.logger("Wikidata-Abfrage fehlgeschlagen ({}); neuer Versuch in {} min.".format(
                    error_detail(self._step, error), lifetime // 60))
                photo = ""
            with self._lock:
                self._cache[mbid] = {"photo": photo, "expires_at": self.clock() + lifetime}
                self._pending.discard(mbid)
                self._trim_cache()
                self._save_cache()

    def _fetch(self, mbid):
        self._step = "MusicBrainz"
        self.musicbrainz_slot(self._stop_event)
        artist = self._get_json("{}/artist/{}?{}".format(
            MUSICBRAINZ_BASE_URL, quote(mbid), urlencode({"inc": "url-rels", "fmt": "json"})))
        qid = wikidata_id(artist) if artist else ""
        if not qid:
            return ""
        self._step = "Wikidata"
        claims = self._get_json("https://www.wikidata.org/w/api.php?" + urlencode(
            {"action": "wbgetclaims", "entity": qid, "property": "P18", "format": "json"}))
        name = image_file(claims, qid) if claims else ""
        if not name:
            return ""
        self._step = "Commons"
        info = self._get_json("https://commons.wikimedia.org/w/api.php?" + urlencode(
            {"action": "query", "titles": "File:" + name, "prop": "imageinfo",
             "iiprop": "url", "iiurlwidth": str(THUMB_WIDTH), "format": "json"}))
        return thumb_url(info) if info else ""

    def _get_json(self, url):
        if self._stop_event.is_set():
            raise InterruptedError("Wikidata-Abfrage beendet")
        request = Request(url, headers={"Accept": "application/json",
                                        "User-Agent": self.user_agent})
        try:
            with self.opener(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except HTTPError as error:
            if error.code == 404:
                return None
            raise
        if len(body) > MAX_RESPONSE_BYTES:
            raise ValueError("Antwort zu groß")
        data = json.loads(body.decode("utf-8"))
        return data if isinstance(data, dict) else None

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
                    photo = entry.get("photo")
                    cache[mbid] = {
                        "photo": photo if isinstance(photo, str) and photo.startswith(
                            "https://upload.wikimedia.org/") else "",
                        "expires_at": float(entry["expires_at"]),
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
            self.logger("Wikidata-Cache nicht gespeichert ({}).".format(type(error).__name__))
