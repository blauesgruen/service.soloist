"""Band info (biography, formed, origin) from MusicBrainz and Wikipedia.

lookup(mbid, language) runs in a background thread and returns None while
unknown, else {"bio", "formed", "origin"} (values may be "").

* MusicBrainz artist (inc=url-rels): year of formation/birth (life-span
  begin), origin (begin-area, else area) and the Wikidata ID.
* Wikidata sitelinks give the Wikipedia article in the wanted language
  (fallback English); the Wikipedia REST summary gives its lead section as
  plain text. Wikipedia text is CC BY-SA: skins must name the source.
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
from wikidata import error_detail, retry_seconds, wikidata_id

REQUEST_TIMEOUT_SECONDS = 5
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_CACHE_ENTRIES = 1000
MAX_BIO_LENGTH = 8000
HIT_CACHE_SECONDS = 30 * 24 * 60 * 60
MISS_CACHE_SECONDS = 7 * 24 * 60 * 60
_MBID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_YEAR_RE = re.compile(r"\b(1[0-9]{3}|20[0-9]{2})\b")
_LANG_RE = re.compile(r"^[a-z]{2,3}$")
EMPTY = {"bio": "", "formed": "", "origin": ""}


def year_of(value):
    """First plausible year in a text such as "1987", "1987-04" or "1987 in X"."""
    match = _YEAR_RE.search(value) if isinstance(value, str) else None
    return match.group(1) if match else ""


def facts(musicbrainz_artist):
    """Year of formation/birth and origin from a MusicBrainz artist."""
    if not isinstance(musicbrainz_artist, dict):
        return "", ""
    span = musicbrainz_artist.get("life-span")
    formed = year_of(span.get("begin")) if isinstance(span, dict) else ""
    origin = ""
    for key in ("begin-area", "area"):
        area = musicbrainz_artist.get(key)
        if isinstance(area, dict) and isinstance(area.get("name"), str) and area["name"].strip():
            origin = area["name"].strip()[:200]
            break
    return formed, origin


def article_title(entity_response, qid, languages):
    """(language, title) of the first Wikipedia article for the languages."""
    try:
        sitelinks = entity_response["entities"][qid]["sitelinks"]
    except (KeyError, TypeError):
        return "", ""
    for language in languages:
        link = sitelinks.get(language + "wiki") if isinstance(sitelinks, dict) else None
        title = link.get("title") if isinstance(link, dict) else None
        if isinstance(title, str) and title.strip():
            return language, title.strip()
    return "", ""


def summary_text(summary_response):
    """Plain-text lead section, or "" for disambiguation pages and junk."""
    if not isinstance(summary_response, dict) or summary_response.get("type") == "disambiguation":
        return ""
    text = summary_response.get("extract")
    if not isinstance(text, str):
        return ""
    text = " ".join(text.split())
    return text[:MAX_BIO_LENGTH]


class ArtistInfoResolver:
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

    def lookup(self, mbid, language="de"):
        mbid = (mbid or "").lower()
        language = language if isinstance(language, str) and _LANG_RE.match(language) else "en"
        if not _MBID_RE.match(mbid):
            return dict(EMPTY)
        key = mbid + "|" + language
        with self._lock:
            entry = self._cache.get(key)
            if entry and entry.get("expires_at", 0) > self.clock():
                return {name: entry.get(name, "") for name in EMPTY}
            stale = {name: entry.get(name, "") for name in EMPTY} if entry else None
            if key not in self._pending:
                try:
                    self._requests.put_nowait((key, mbid, language))
                except queue.Full:
                    return stale
                self._pending.add(key)
                if self._thread is None or not self._thread.is_alive():
                    self._thread = threading.Thread(target=self._run, name="soloist-artist-info",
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
            key, mbid, language = job
            try:
                info = self._fetch(mbid, language)
                lifetime = HIT_CACHE_SECONDS if any(info.values()) else MISS_CACHE_SECONDS
            except InterruptedError:
                return
            except Exception as error:  # network, HTTP, JSON: log only
                lifetime = retry_seconds(error)
                self.logger("Bandinfo-Abfrage fehlgeschlagen ({}); neuer Versuch in {} min.".format(
                    error_detail(self._step, error), lifetime // 60))
                info = dict(EMPTY)
            with self._lock:
                self._cache[key] = dict(info, expires_at=self.clock() + lifetime)
                self._pending.discard(key)
                self._trim_cache()
                self._save_cache()

    def _fetch(self, mbid, language):
        self._step = "MusicBrainz"
        self.musicbrainz_slot(self._stop_event)
        artist = self._get_json("{}/artist/{}?{}".format(
            MUSICBRAINZ_BASE_URL, quote(mbid), urlencode({"inc": "url-rels", "fmt": "json"})))
        formed, origin = facts(artist)
        info = {"bio": "", "formed": formed, "origin": origin}
        qid = wikidata_id(artist) if artist else ""
        if not qid:
            return info
        self._step = "Wikidata"
        languages = [language] + (["en"] if language != "en" else [])
        entity = self._get_json("https://www.wikidata.org/w/api.php?" + urlencode(
            {"action": "wbgetentities", "ids": qid, "props": "sitelinks",
             "sitefilter": "|".join(code + "wiki" for code in languages), "format": "json"}))
        wiki_language, title = article_title(entity, qid, languages)
        if not title:
            return info
        self._step = "Wikipedia"
        summary = self._get_json("https://{}.wikipedia.org/api/rest_v1/page/summary/{}".format(
            wiki_language, quote(title.replace(" ", "_"), safe="")))
        info["bio"] = summary_text(summary)
        return info

    def _get_json(self, url):
        if self._stop_event.is_set():
            raise InterruptedError("Bandinfo-Abfrage beendet")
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
            for key, entry in list(data.items())[:MAX_CACHE_ENTRIES]:
                if (isinstance(key, str) and isinstance(entry, dict)
                        and isinstance(entry.get("expires_at"), (int, float))):
                    cleaned = {name: entry.get(name) if isinstance(entry.get(name), str) else ""
                               for name in EMPTY}
                    cleaned["bio"] = cleaned["bio"][:MAX_BIO_LENGTH]
                    cleaned["expires_at"] = float(entry["expires_at"])
                    cache[key] = cleaned
        return cache

    def _trim_cache(self):
        if len(self._cache) <= MAX_CACHE_ENTRIES:
            return
        for key, _ in sorted(self._cache.items(), key=lambda item: item[1].get("expires_at", 0))[
                :len(self._cache) - MAX_CACHE_ENTRIES]:
            self._cache.pop(key, None)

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
            self.logger("Bandinfo-Cache nicht gespeichert ({}).".format(type(error).__name__))
