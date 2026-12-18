"""Kodi service entry point and owner of the Soloist child process."""

import json
import shutil
import hashlib
import math
import os
import time
import traceback
import uuid

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from credentials import load_api_key
from audio import AudioSetupError
from audio_bridge import ProcessPulseRtpAudio
from runtime import install_soloist
from runtime import SoloistRuntimeError
from runtime import MissingLibraryError, UnsupportedPlatformError
from runtime import binary_matches_platform, detect_platform
from runtime import EXPIRED_EXIT_CODE, expiry_date, installed_version
from runtime import install_libatomic
from soloist_update import SoloistUpdater
from source_quality import QUALITY_PROPERTY_NAMES, SourceQuality, quality_properties
from audio import kodi_music_item, music_item_revision
from audio import playback_snapshot
from audio import estimated_position_ms as _estimated_soloist_position_ms
from audio import creator_artists
from audio import album_title
from musicbrainz import MusicBrainzResolver
from library_artwork import LibraryArtworkResolver
from fanart import FanartResolver
from wikidata import WikidataPhotoResolver
from artist_info import ArtistInfoResolver, year_of
from album_art import (LibraryAlbumArtResolver, ArtistReleaseGroupsResolver, album_key,
                       match_release_group)
from soloist_process import SoloistProcess
from soloist_websocket import SoloistWebSocket
from queue_bridge import PlaylistMoved, SoloistQueueBridge


ADDON_ID = "service.soloist.native"
COMMAND_PROPERTY = "service.soloist.native.command"
RESULT_PROPERTY = "service.soloist.native.result"
PROGRESS_PROPERTY = "service.soloist.native.progress"
UPDATE_READY_PROPERTY = "service.soloist.native.update_ready"
# At most one automatic restart per hour after Soloist reports an expired build.
EXPIRED_RESTART_PAUSE = 3600.0
WINDOW_ID = 10000
POSITION_DIAGNOSTIC_INTERVAL = 15.0
AUDIO_FLOW_DIAGNOSTIC_INTERVAL = 5.0
# Checks still run every 5 s; healthy samples are only written once a minute
# and on track changes, anomalies at once and then every 30 s.
AUDIO_FLOW_LOG_HEALTHY_INTERVAL = 60.0
AUDIO_FLOW_LOG_ANOMALY_INTERVAL = 30.0
STARTUP_DELAY_SECONDS = 5.0
CONNECTION_NOTICE_TIMEOUT = 15.0
COMMAND_CONFIRMATION_TIMEOUT = 8.0


# Info lines only appear in Kodi's log while "Soloist audio diagnostics" is
# on; otherwise they drop to debug level (shown only with Kodi debug logging).
# Warnings and errors are always written.
_info_logging_enabled = None


def _set_info_logging(enabled):
    global _info_logging_enabled
    _info_logging_enabled = enabled


def _safe_log(message, api_key=None, level=xbmc.LOGINFO):
    if level == xbmc.LOGINFO and callable(_info_logging_enabled):
        try:
            if not _info_logging_enabled():
                level = xbmc.LOGDEBUG
        except (RuntimeError, TypeError, AttributeError):
            pass
    text = str(message)
    if api_key:
        text = text.replace(api_key, "[redacted]")
    xbmc.log("[{}] {}".format(ADDON_ID, text), level)


def _result(window, request_id, code):
    if request_id:
        window.setProperty(
            RESULT_PROPERTY,
            json.dumps({"request_id": request_id, "code": code}),
        )


def _notify(
    addon,
    message_id,
    icon=xbmcgui.NOTIFICATION_INFO,
    display_time=5000,
    sound=True,
):
    if addon.getSettingBool("show_startup_notification"):
        xbmcgui.Dialog().notification(
            addon.getLocalizedString(32000),
            addon.getLocalizedString(message_id),
            icon,
            display_time,
            sound,
        )
        return True
    return False


def _debug_log(addon, message, api_key=None):
    """Write selected, redacted diagnostics when add-on logging is enabled."""
    if addon.getSettingBool("audio_diagnostics"):
        _safe_log("[Diagnose] {}".format(message), api_key, xbmc.LOGINFO)


def _player_debug_log(player_state, message):
    logger = player_state.get("debug_log")
    if callable(logger):
        logger(message)


def _check_buffering_health(playback, player_state, websocket, transport_state,
                            owns_source, now):
    """Request one fresh read-only state during a sustained zero-PCM buffer phase."""
    if (not isinstance(playback, dict) or playback.get("status") != "buffering"
            or playback.get("is_active") is not True or not owns_source
            or player_state.get("kodi_paused", False)):
        player_state.pop("buffering_probe", None)
        return
    recovery = transport_state if isinstance(transport_state, dict) else {}
    track = _item_identity_key(playback.get("item")) or "unknown"
    probe = player_state.get("buffering_probe")
    if not isinstance(probe, dict) or probe.get("track") != track:
        probe = {
            "track": track,
            "since": now,
            "requested_at": None,
            "cursor": None,
            "snapshot_received_at": None,
            "unanswered_reported": False,
        }
        player_state["buffering_probe"] = probe

    if now - probe["since"] < 30.0 or recovery.get("zero_pcm_run_ms", 0) < 15000:
        return
    if probe["requested_at"] is None and not probe["unanswered_reported"]:
        cursor_method = getattr(websocket, "event_cursor", None)
        cursor = cursor_method() if callable(cursor_method) else None
        sent = bool(websocket.send_command("get_state"))
        if sent:
            probe["cursor"] = cursor
            probe["requested_at"] = now
        else:
            probe["unanswered_reported"] = True
            _player_debug_log(
                player_state,
                "Lange Pufferphase: read-only get_state nicht eingereiht; "
                "buffering_s={:.1f} zero_pcm_ms={} send_ok=false.".format(
                    now - probe["since"], recovery.get("zero_pcm_run_ms")
                ),
            )
        return

    requested_at = probe["requested_at"]
    if (requested_at is not None and probe["snapshot_received_at"] is None
            and not probe["unanswered_reported"] and now - requested_at >= 5.0):
        probe["unanswered_reported"] = True
        _player_debug_log(
            player_state,
            "Lange Pufferphase: kein frischer playback_state nach read-only "
            "get_state; buffering_s={:.1f} zero_pcm_ms={} send_ok=true.".format(
                now - probe["since"], recovery.get("zero_pcm_run_ms")
            ),
        )


def _mark_buffering_state_snapshot(event, playback, player_state, now):
    """Record a post-request full state by local event order, not request correlation."""
    if event.get("type") == "track_changed":
        player_state.pop("buffering_probe", None)
        return
    probe = player_state.get("buffering_probe")
    if isinstance(probe, dict) and (
        not isinstance(playback, dict)
        or playback.get("status") != "buffering"
        or playback.get("is_active") is not True
        or (_item_identity_key(playback.get("item")) or "unknown") != probe.get("track")
    ):
        player_state.pop("buffering_probe", None)
        return
    if (event.get("type") != "playback_state" or not isinstance(probe, dict)
            or probe.get("requested_at") is None or probe.get("snapshot_received_at") is not None
            or not isinstance(playback, dict) or playback.get("status") != "buffering"
            or playback.get("is_active") is not True
            or (_item_identity_key(playback.get("item")) or "unknown") != probe.get("track")):
        return
    sequence = event.get("_soloist_event_sequence")
    cursor = probe.get("cursor")
    if cursor is not None and (isinstance(sequence, bool) or not isinstance(sequence, int)
                               or sequence <= cursor):
        return
    probe["snapshot_received_at"] = now
    _player_debug_log(
        player_state,
        "Lange Pufferphase: frischer playback_state {:.0f}ms nach Statusprobe; "
        "weiter buffering. Keine Request-ID-Korrelation.".format(
            (now - probe["requested_at"]) * 1000),
    )


def _observe_player_call(player_state, operation, callback):
    """Measure native reads without changing their results or suppressing errors.

    Unlike executeJSONRPC, legacy Player getters need not release Python's
    GIL while acquiring native locks. Report slow reads individually; ordinary
    reads add no log traffic. A duration alone does not prove a GIL stall.
    """
    started = time.monotonic()
    completed = False
    try:
        result = callback()
        completed = True
        return result
    finally:
        elapsed_ms = (time.monotonic() - started) * 1000
        if elapsed_ms >= 100:
            _player_debug_log(
                player_state,
                "Langsame Kodi-Playerabfrage {}: {:.1f}ms, abgeschlossen={}, "
                "Beginn_monoton={:.6f}.".format(
                    operation, elapsed_ms, completed, started
                ),
            )


def _player_can_seek():
    """Return Kodi's seek capability for the music player, or None if unknown."""
    request = {
        "jsonrpc": "2.0",
        "method": "Player.GetProperties",
        "params": {"playerid": 0, "properties": ["canseek"]},
        "id": 1,
    }
    try:
        response = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    except Exception:
        return None
    if not isinstance(response, dict):
        return None
    result = response.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("canseek"), bool):
        return None
    return result["canseek"]



TIME_PROPERTY_PREFIX = "Soloist."
TIME_PROPERTY_NAMES = (
    "Active", "Status", "Time", "Elapsed", "TimeSeconds", "Duration", "DurationSeconds",
    "Remaining", "RemainingSeconds", "Progress",
)


def _format_song_time(seconds):
    """Match Kodi's Player.Time style: mm:ss below one hour, else h:mm:ss."""
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return "{}:{:02d}:{:02d}".format(hours, minutes, secs)
    return "{:02d}:{:02d}".format(minutes, secs)


def soloist_time_properties(playback, owned):
    """Song clock for skins from Soloist's own position anchor, not Kodi's stream clock.

    Returns {} when Soloist is not the active Kodi source, so callers clear
    every property. Unknown values stay empty instead of being guessed.
    """
    if not owned or not isinstance(playback, dict):
        return {}
    status = playback.get("status")
    if status not in ("playing", "buffering", "paused"):
        return {}
    position_ms = _estimated_soloist_position_ms(playback.get("position"))
    item = playback.get("item")
    duration_ms = None
    if isinstance(item, dict):
        value = (((item.get("decorations") or {}).get("playback") or {})
                 .get("duration_ms"))
        if (not isinstance(value, bool) and isinstance(value, int)
                and 1000 <= value <= 24 * 3600 * 1000):
            duration_ms = value
    if position_ms is not None and duration_ms is not None:
        position_ms = min(position_ms, duration_ms)
    values = {"Active": "true", "Status": status}
    if position_ms is not None:
        values["Time"] = _format_song_time(position_ms // 1000)
        # Skin alias (Metis reads soloist.elapsed); window keys are case-insensitive.
        values["Elapsed"] = values["Time"]
        values["TimeSeconds"] = str(position_ms // 1000)
    if duration_ms is not None:
        values["Duration"] = _format_song_time(duration_ms // 1000)
        values["DurationSeconds"] = str(duration_ms // 1000)
    if position_ms is not None and duration_ms is not None:
        remaining = (duration_ms - position_ms) // 1000
        values["Remaining"] = _format_song_time(remaining)
        values["RemainingSeconds"] = str(remaining)
        values["Progress"] = str(min(100, position_ms * 100 // duration_ms))
    return values


def _publish_time_properties(window, player_state):
    """Write the skin song clock to the Home window; only changed values are set."""
    values = soloist_time_properties(player_state.get("playback"),
                                     bool(player_state.get("owned")))
    published = player_state.setdefault("time_properties", {})
    for name in TIME_PROPERTY_NAMES:
        value = values.get(name, "")
        if published.get(name, "") == value:
            continue
        if value:
            window.setProperty(TIME_PROPERTY_PREFIX + name, value)
        else:
            window.clearProperty(TIME_PROPERTY_PREFIX + name)
        published[name] = value


ARTIST_PROPERTY_NAMES = ("ArtistImage", "ArtistLogo")


def _first_available(candidates):
    """First non-empty value in priority order; stop at a source that is still
    pending (None) so a later, better result never replaces a shown image."""
    for value in candidates:
        if value is None:
            return ""
        if value:
            return value
    return ""


def artist_art_values(player_state):
    """(artist key, {"ArtistImage", "ArtistLogo"}) for the current track's first artist.

    Photo: Kodi library thumb, fanart.tv artistthumb (with key), Wikidata.
    Logo: Kodi library clearlogo, fanart.tv logo (with key). Only caches are
    read here; missing data is queued for the background threads.
    """
    if not player_state.get("owned"):
        return None, {}
    artists = creator_artists(player_state.get("playback", {}).get("item"))
    if not artists:
        return None, {}
    artist = artists[0]
    musicbrainz = player_state.get("musicbrainz_resolver")
    mbid = musicbrainz.lookup_or_queue(artist["uri"], artist["name"]) if musicbrainz else ""
    mbid_state = mbid or (None if musicbrainz and not _mb_settled(musicbrainz, artist) else "")

    library = player_state.get("library_artwork")
    library_art = (library.lookup_art_or_queue(artist["uri"], artist["name"], mbid or None)
                   if library else {})
    library_thumb = None if library_art is None else (library_art.get("thumb") or "")
    library_logo = None if library_art is None else (library_art.get("clearlogo") or "")

    fanart = player_state.get("fanart")
    if fanart is None:
        fan = {"photo": "", "logo": ""}
    elif mbid:
        fan = fanart.lookup(mbid)
    else:
        fan = None if mbid_state is None else {"photo": "", "logo": ""}
    fan_photo = None if fan is None else fan.get("photo", "")
    fan_logo = None if fan is None else fan.get("logo", "")

    wikidata = player_state.get("wikidata")
    if wikidata is None:
        wiki_photo = ""
    elif mbid:
        wiki_photo = wikidata.lookup(mbid)
    else:
        wiki_photo = None if mbid_state is None else ""

    values = {"ArtistImage": _first_available((library_thumb, fan_photo, wiki_photo)),
              "ArtistLogo": _first_available((library_logo, fan_logo))}
    fan_photos = None if fan is None else list(fan.get("photos") or ([fan_photo] if fan_photo
                                                                       else []))
    player_state["artist_photos"] = _photo_list((library_thumb, fan_photos, wiki_photo))
    player_state["artist_art_sources"] = {
        "name": artist["name"],
        "ArtistImage": _source_state((("Bibliothek", library_thumb), ("fanart.tv", fan_photo),
                                      ("Wikidata", wiki_photo))),
        "ArtistLogo": _source_state((("Bibliothek", library_logo), ("fanart.tv", fan_logo))),
    }
    return artist["uri"] or artist["name"], values


MAX_ARTIST_PHOTOS = 10


def _photo_list(sources):
    """Photos in source order (library, fanart.tv by likes, Wikidata), without
    duplicates, at most 10. Stops at a source that is still pending (None),
    like _first_available, so the list only grows for the same artist."""
    photos = []
    for source in sources:
        if source is None:
            break
        for url in (source if isinstance(source, list) else [source]):
            if url and url not in photos:
                photos.append(url)
    return photos[:MAX_ARTIST_PHOTOS]


def _publish_artist_photo_list(window, published, photos, same_artist):
    """Soloist.ArtistImage1..10, Soloist.ArtistImageCount and the list revision
    Soloist.ArtistImagesRev (for plugin://…?action=artistimages)."""
    old = published.get("photos", [])
    if photos == old or (same_artist and len(photos) <= len(old)):
        return
    for index in range(MAX_ARTIST_PHOTOS):
        name = "{}ArtistImage{}".format(TIME_PROPERTY_PREFIX, index + 1)
        if index < len(photos):
            window.setProperty(name, photos[index])
        elif index < len(old):
            window.clearProperty(name)
    if photos:
        window.setProperty(TIME_PROPERTY_PREFIX + "ArtistImageCount", str(len(photos)))
        revision = hashlib.sha1("\n".join(photos).encode("utf-8")).hexdigest()[:12]
        window.setProperty(TIME_PROPERTY_PREFIX + "ArtistImagesRev", revision)
    else:
        window.clearProperty(TIME_PROPERTY_PREFIX + "ArtistImageCount")
        window.clearProperty(TIME_PROPERTY_PREFIX + "ArtistImagesRev")
    published["photos"] = list(photos)


def _source_state(sources):
    """Diagnostics: which source answered, e.g. "Wikidata" or
    "keins (Bibliothek leer, fanart.tv leer, Wikidata offen)"."""
    for label, value in sources:
        if value is None:
            break
        if value:
            return label
    states = []
    for label, value in sources:
        states.append("{} {}".format(label, "offen" if value is None else "leer"))
        if value is None:
            break
    return "keins ({})".format(", ".join(states))


def _publish_artist_properties(window, player_state):
    """Soloist.ArtistImage/ArtistLogo: new artist -> set or clear at once;
    same artist -> only fill in late results, never blank (no flicker)."""
    artist, values = artist_art_values(player_state)
    published = player_state.setdefault("artist_properties", {"artist": None})
    if artist is None and player_state.get("owned"):
        return
    same_artist = artist is not None and artist == published.get("artist")
    published["artist"] = artist
    _publish_artist_photo_list(window, published,
                               player_state.get("artist_photos", []) if artist else [],
                               same_artist)
    for name in ARTIST_PROPERTY_NAMES:
        value = values.get(name, "")
        if published.get(name, "") == value or (same_artist and not value):
            continue
        if value:
            window.setProperty(TIME_PROPERTY_PREFIX + name, value)
        else:
            window.clearProperty(TIME_PROPERTY_PREFIX + name)
        published[name] = value
    sources = player_state.get("artist_art_sources") if artist is not None else None
    if sources:
        summary = "Künstlerbilder: Künstler={} Foto={} Logo={}".format(
            sources["name"], sources["ArtistImage"], sources["ArtistLogo"])
        if summary != published.get("summary"):
            published["summary"] = summary
            _player_debug_log(player_state, summary)


ALBUM_PROPERTY_NAMES = ("AlbumDiscArt",)
INFO_PROPERTY_NAMES = ("ArtistBio", "ArtistBioSource", "ArtistGenre", "ArtistFormed",
                       "ArtistOrigin")


def artist_info_values(player_state):
    """(artist key, band info properties, diagnostics line) for the first artist.

    Biography: Kodi library description, else Wikipedia lead section (Kodi's
    language, else English). Genre: library. Formed: library formed/born
    year, else MusicBrainz. Origin: MusicBrainz begin area / area.
    """
    if not player_state.get("owned"):
        return None, {}, ""
    artists = creator_artists(player_state.get("playback", {}).get("item"))
    if not artists:
        return None, {}, ""
    artist = artists[0]
    musicbrainz = player_state.get("musicbrainz_resolver")
    mbid = musicbrainz.lookup_or_queue(artist["uri"], artist["name"]) if musicbrainz else ""

    library = player_state.get("library_artwork")
    lib = (library.lookup_art_or_queue(artist["uri"], artist["name"], mbid or None)
           if library else {})

    resolver = player_state.get("artist_info")
    if resolver is None:
        web = dict.fromkeys(("bio", "formed", "origin"), "")
    elif mbid:
        web = resolver.lookup(mbid, "de" if _kodi_language_is_german() else "en")
    elif musicbrainz is not None and not _mb_settled(musicbrainz, artist):
        web = None
    else:
        web = dict.fromkeys(("bio", "formed", "origin"), "")

    def part(source, name, convert=lambda value: value or ""):
        return None if source is None else convert(source.get(name))

    lib_bio, web_bio = part(lib, "bio"), part(web, "bio")
    bio = _first_available((lib_bio, web_bio))
    values = {
        "ArtistBio": bio,
        "ArtistBioSource": ("Kodi-Bibliothek" if bio and bio == lib_bio
                            else "Wikipedia" if bio else ""),
        "ArtistGenre": part(lib, "genre") or "",
        "ArtistFormed": _first_available((part(lib, "formed", year_of), part(web, "formed"))),
        "ArtistOrigin": part(web, "origin") or "",
    }
    source = _source_state((("Bibliothek", lib_bio), ("Wikipedia", web_bio)))
    summary = "Bandinfo: Künstler={} Bio={} Genre={} Gründung={} Herkunft={}".format(
        artist["name"], source, values["ArtistGenre"] or "-", values["ArtistFormed"] or "-",
        values["ArtistOrigin"] or "-")
    return artist["uri"] or artist["name"], values, summary


def _publish_artist_info_properties(window, player_state):
    """Band info: new artist -> set or clear at once; same artist -> only fill
    in late results; incomplete metadata while playing changes nothing."""
    key, values, summary = artist_info_values(player_state)
    published = player_state.setdefault("info_properties", {"artist": None})
    if key is None and player_state.get("owned"):
        return
    same_artist = key is not None and key == published.get("artist")
    published["artist"] = key
    for name in INFO_PROPERTY_NAMES:
        value = values.get(name, "")
        if published.get(name, "") == value or (same_artist and not value):
            continue
        if value:
            window.setProperty(TIME_PROPERTY_PREFIX + name, value)
        else:
            window.clearProperty(TIME_PROPERTY_PREFIX + name)
        published[name] = value
    if key is not None and summary != published.get("summary"):
        published["summary"] = summary
        _player_debug_log(player_state, summary)


def album_disc_art(player_state):
    """(album key, CD art URL, source text) for the current track.

    Kodi library discart first, then fanart.tv cdart (with key): the
    fanart.tv answer for the artist lists CD art per MusicBrainz release
    group; the group comes from the library album or a MusicBrainz search.
    """
    if not player_state.get("owned"):
        return None, "", ""
    item = player_state.get("playback", {}).get("item")
    artists = creator_artists(item)
    album = album_title(item)
    if not artists or not album_key(album):
        return None, "", ""
    artist = artists[0]
    key = (artist["uri"] or artist["name"], album_key(album))

    library = player_state.get("library_album_art")
    lib = library.lookup(artist["name"], album) if library else {}
    lib_disc = None if lib is None else (lib.get("discart") or "")

    fan_disc = ""
    why = []  # diagnostics: why a source gave nothing
    if lib and not lib_disc:
        why.append("Bibliothek: Album {}".format(
            "ohne CD-Art" if lib.get("match") == "gefunden" else lib.get("match", "nicht gefunden")))
    musicbrainz = player_state.get("musicbrainz_resolver")
    fanart = player_state.get("fanart")
    if fanart is None or musicbrainz is None:
        why.append("fanart.tv: aus")
    else:
        mbid = musicbrainz.lookup_or_queue(artist["uri"], artist["name"])
        fan = fanart.lookup(mbid) if mbid else None
        if not mbid:
            fan_disc = "" if _mb_settled(musicbrainz, artist) else None
            if fan_disc == "":
                why.append("fanart.tv: keine MusicBrainz-Künstler-ID")
        elif fan is None:
            fan_disc = None
        elif not fan.get("cdart"):
            why.append("fanart.tv: keine CD-Art beim Künstler (oder kein Schlüssel)")
        else:
            group = (lib or {}).get("releasegroup") or ""
            if not group:
                releases = player_state.get("release_groups")
                titles = releases.lookup(mbid) if releases else {}
                candidates = ({g: t for g, t in titles.items() if g in fan["cdart"]}
                              if titles is not None else {})
                group = None if titles is None else match_release_group(album, candidates)
                if titles is not None and not group:
                    why.append("fanart.tv: {} Alben mit CD-Art, Albenliste {} Titel, "
                               "kein passender ({})".format(
                                   len(fan["cdart"]), len(titles),
                                   " | ".join(sorted(candidates.values())[:8]) or "-"))
            fan_disc = None if group is None else fan["cdart"].get(group, "")
    value = _first_available((lib_disc, fan_disc))
    source = _source_state((("Bibliothek", lib_disc), ("fanart.tv", fan_disc)))
    detail = "" if value else (" – " + "; ".join(why) if why else "")
    return key, value, "CD-Art: Album={} Quelle={}{}".format(album, source, detail)


def _mb_settled(musicbrainz, artist):
    settled = getattr(musicbrainz, "settled", None)
    return bool(callable(settled) and settled(artist["uri"], artist["name"]))


def _publish_album_properties(window, player_state):
    """Soloist.AlbumDiscArt: new album -> set or clear at once; same album ->
    only fill in a late result, never blank. A state without album data while
    Soloist still plays (e.g. an incomplete playback_state) changes nothing;
    only a new album or the end of playback clears."""
    key, value, summary = album_disc_art(player_state)
    published = player_state.setdefault("album_properties", {"album": None})
    if key is None and player_state.get("owned"):
        return
    same_album = key is not None and key == published.get("album")
    published["album"] = key
    old = published.get("AlbumDiscArt", "")
    if old != value and not (same_album and not value):
        if value:
            window.setProperty(TIME_PROPERTY_PREFIX + "AlbumDiscArt", value)
            _player_debug_log(player_state,
                              "CD-Art gesetzt: Soloist.AlbumDiscArt={}".format(value))
        else:
            window.clearProperty(TIME_PROPERTY_PREFIX + "AlbumDiscArt")
            _player_debug_log(player_state, "CD-Art geleert: Soloist.AlbumDiscArt ({})".format(
                "neues Album" if key is not None else "Wiedergabe beendet"))
        published["AlbumDiscArt"] = value
    if key is not None and summary != published.get("summary"):
        published["summary"] = summary
        _player_debug_log(player_state, summary)


def _kodi_language_is_german():
    try:
        return xbmc.getLanguage(xbmc.ISO_639_1) == "de"
    except (AttributeError, RuntimeError):
        return True


def _publish_quality_properties(window, player_state, output_bits):
    """Source quality of the current track for skins (Soloist.Quality etc.).

    Shown only while Soloist is the active Kodi source, like the song clock.
    """
    quality = player_state.get("source_quality")
    values = {}
    if quality is not None and player_state.get("owned"):
        values = quality_properties(quality.values(), output_bits,
                                    german=_kodi_language_is_german())
    published = player_state.setdefault("quality_properties", {})
    for name in QUALITY_PROPERTY_NAMES:
        value = values.get(name, "")
        if published.get(name, "") == value:
            continue
        if value:
            window.setProperty(TIME_PROPERTY_PREFIX + name, value)
        else:
            window.clearProperty(TIME_PROPERTY_PREFIX + name)
        published[name] = value


def _log_position_diagnostic(event, player_state):
    """Log a rate-limited, read-only comparison of Soloist and Kodi clocks."""
    if event.get("type") != "position_sync" or not player_state.get("owned"):
        return
    enabled = player_state.get("debug_logging_enabled")
    if not callable(enabled) or not enabled():
        return
    now = time.monotonic()
    if (
        now - player_state.get("last_position_diagnostic", 0.0)
        < POSITION_DIAGNOSTIC_INTERVAL
    ):
        return
    player = player_state["player"]
    if not _observe_player_call(player_state, "isPlaying/Zeitprobe", player.isPlaying):
        return
    player_state["last_position_diagnostic"] = now
    position = event.get("position")
    if not isinstance(position, dict):
        position = {}
    anchor_ms = position.get("position_ms")
    soloist_speed = position.get("speed")
    estimated_position_ms = _estimated_soloist_position_ms(position)
    try:
        kodi_time = _observe_player_call(player_state, "getTime/Zeitprobe", player.getTime)
        kodi_total = _observe_player_call(
            player_state, "getTotalTime/Zeitprobe", player.getTotalTime
        )
        can_seek = _player_can_seek()
        _player_debug_log(
            player_state,
            "Player-Zeitprobe: Soloist-Anker={} ms, geschätzt={} ms (Tempo {}), "
            "Kodi={:.3f}/{:.3f} s, Kodi-suchbar={}".format(
                anchor_ms,
                estimated_position_ms,
                soloist_speed,
                kodi_time,
                kodi_total,
                "unbekannt" if can_seek is None else str(can_seek).lower(),
            )
        )
    except Exception as error:
        _player_debug_log(
            player_state,
            "Player-Zeitprobe fehlgeschlagen ({})".format(type(error).__name__),
        )


def _playback_attempted(event, state, previous_status, previous_active):
    """Identify a new Soloist play/track request without reacting to position ticks."""
    status = state.get("status")
    if status not in ("playing", "buffering") or not state.get("is_active"):
        return False
    if event.get("type") == "track_changed":
        return True
    if (
        event.get("type") in ("playback_changed", "playback_state")
        and previous_status not in ("playing", "buffering")
    ):
        return True
    return (
        event.get("type") == "device_changed"
        and previous_active is False
    )


def _flush_pending_info_tag(player_state):
    """Apply the latest tag only to the AV-confirmed stream, with bounded retries."""
    item = player_state.get("pending_info_tag")
    queue_bridge = player_state.get("queue_bridge")
    if queue_bridge and queue_bridge.metadata_busy():
        return
    if item is None or not player_state.get("owned") or not player_state.get("av_ready"):
        return
    attempts = player_state.get("info_tag_attempts", 0)
    if attempts >= 3 or time.monotonic() < player_state.get("info_tag_retry_at", 0):
        return
    player = player_state["player"]
    revision = player_state.get("info_tag_revision")
    operation_started = time.monotonic()
    generation = player_state.get("source_generation", 0)
    metadata_path = player_state.get("metadata_item_path")
    stage = "Quellenprüfung"
    try:
        if not player.isPlaying() or player.getPlayingFile() != player_state.get("playback_url"):
            return
        player_state["info_tag_attempts"] = attempts + 1
        # Kodi matches GUI_MSG_UPDATE_ITEM against GetPath/original_listitem_url,
        # while getPlayingFile() returns GetDynPath (the resolved TCP source).
        # SetPath on this fresh tag item does not replace the player's DynPath.
        path_started = time.monotonic()
        stage = "Pfadsetzen"
        item.setPath(player_state.get("metadata_item_path") or player_state["playback_url"])
        path_ms = (time.monotonic() - path_started) * 1000
        stage = "GUI-Update"
        _player_debug_log(player_state, "Kodi-InfoTag-Aufruf beginnt.")
        update_started = time.monotonic()
        player.updateInfoTag(item)
        _player_debug_log(player_state,
            "Kodi-Metadatenübergabe: Pfadsetzen={:.1f}ms GUI-Update={:.1f}ms.".format(
                path_ms,
                (time.monotonic() - update_started) * 1000,
            ))
    except RuntimeError as error:
        player_state["info_tag_attempts"] = attempts + 1
        player_state["info_tag_retry_at"] = time.monotonic() + 1.0
        _player_debug_log(
            player_state,
            "Kodi-InfoTag noch nicht übernommen (Versuch {}/3, {}); "
            "neuestes Tag bleibt vorgemerkt. Phase={} Dauer_bis_Fehler={:.1f}ms.".format(
                attempts + 1, type(error).__name__, stage,
                (time.monotonic() - operation_started) * 1000),
        )
        return
    if (generation != player_state.get("source_generation", 0)
            or metadata_path != player_state.get("metadata_item_path")
            or revision != player_state.get("info_tag_revision")
            or not player_state.get("owned") or not player_state.get("av_ready")):
        _player_debug_log(player_state,
            "Kodi-InfoTag-Übergabe durch Leserwechsel überholt; keine Übernahmebestätigung.")
        return False
    player_state["applied_info_tag_revision"] = revision
    # A newer event must not be removed if a callback replaced the pending tag.
    if player_state.get("pending_info_tag") is item:
        player_state["pending_info_tag"] = None
    _player_debug_log(player_state,
        "Kodi-InfoTag-Update an das aktuelle Item gesendet; "
        "sichtbare Übernahme wird durch die Anzeigeprobe geprüft.")
    return True


def _queue_info_tag(player_state, item, artist_mbids=None, artist_fanart=""):
    artist_mbids = artist_mbids or {}
    revision = music_item_revision(
        player_state.get("playback", {}).get("item"), artist_mbids, artist_fanart)
    if (player_state.get("applied_info_tag_revision") == revision
            and player_state.get("av_ready") and player_state.get("owned")):
        player_state["pending_info_tag"] = None
        player_state["info_tag_revision"] = revision
        return True
    player_state["pending_info_tag"] = item
    if player_state.get("info_tag_revision") != revision:
        player_state["info_tag_attempts"] = 0
        player_state["info_tag_retry_at"] = 0
        player_state["info_tag_revision"] = revision
    return _flush_pending_info_tag(player_state)


def _clear_own_leftover_playlist(player_state):
    """Empty Kodi's music playlist if it only holds rows of this add-on.

    After an add-on update or restart old rows stay in the playlist. Kodi
    then appends the new stream behind them but keeps reporting the old
    position, so the native queue never matches and stays at two rows
    (LibreELEC/Odroid C2, 0.3.93). Never touches foreign rows and never
    clears while Kodi plays something.
    """
    player = player_state.get("player")
    try:
        if player is not None and player.isPlaying():
            return False
        playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
        paths = [playlist[index].getPath() for index in range(playlist.size())]
    except RuntimeError:
        return False
    prefix = "plugin://{}/".format(ADDON_ID)
    if not paths or not all(path.startswith(prefix) for path in paths):
        return False
    playlist.clear()
    _player_debug_log(player_state, "Kodi-Playlist: {} alte eigene Zeile(n) vor dem Start "
                      "entfernt.".format(len(paths)))
    return True


def _open_soloist_stream(player_state, url, item, artist_mbids=None, artist_fanart=""):
    """Request Kodi's VideoPlayer without changing global player settings.

    PAPlayer's codec initialization probes seeking on the direct FFmpeg
    input and can reset/reopen a nonseekable TCP source. Player.Open exposes
    a supported per-request player selection. The Python resolver supplies
    initial tags and the installed FFmpegDirect adapter; later tag revisions
    wait for the exact source's onAVStarted confirmation.
    """
    window = xbmcgui.Window(WINDOW_ID)
    previous_key = player_state.get("stream_request_key")
    if previous_key:
        window.clearProperty(previous_key)
        window.clearProperty(previous_key + ".ready")
    request_id = uuid.uuid4().hex
    key = ADDON_ID + ".stream." + request_id
    artist_mbids = artist_mbids or {}
    track = player_state.get("playback", {}).get("item")
    payload = json.dumps({"url": url, "item": track, "artist_mbids": artist_mbids,
                          "artist_fanart": artist_fanart})
    if len(payload.encode("utf-8")) > 262144:
        raise RuntimeError("Soloist-Startmetadaten überschreiten die Übergabegrenze")
    window.setProperty(key, payload)
    player_state["stream_request_key"] = key
    initial_revision = music_item_revision(track, artist_mbids, artist_fanart)
    _clear_own_leftover_playlist(player_state)
    plugin_url = "plugin://{}/?request={}".format(ADDON_ID, request_id)
    player_state["metadata_item_path"] = plugin_url
    request = {
        "jsonrpc": "2.0", "id": 1, "method": "Player.Open",
        "params": {
            "item": {"file": plugin_url},
            "options": {"playername": "VideoPlayer", "resume": False},
        },
    }
    player_state["owned"] = True
    player_state["av_ready"] = False
    player_state["info_tag_revision"] = initial_revision
    player_state["resolved_metadata_revision"] = initial_revision
    player_state["applied_info_tag_revision"] = None
    player_state["kodi_paused"] = False
    player_state["pending_info_tag"] = item
    player_state["info_tag_attempts"] = 0
    player_state["info_tag_retry_at"] = 0
    if player_state.get("pending_audio_recovery") is None:
        player_state["pending_audio_recovery"] = {
            "requested_at": time.monotonic(),
            "track_identity": _item_identity_key(
                (player_state.get("playback") or {}).get("item")
            ),
            "reason": "start",
        }
    _player_debug_log(player_state, "Kodi-Öffnungsanforderung beginnt.")
    rpc_started = time.monotonic()
    try:
        response = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
        _player_debug_log(player_state, "Kodi-Öffnungsanforderung: {:.1f}ms.".format(
            (time.monotonic() - rpc_started) * 1000))
        if not isinstance(response, dict) or response.get("result") != "OK":
            error = response.get("error") if isinstance(response, dict) else None
            code = error.get("code") if isinstance(error, dict) else "unbekannt"
            _safe_log(
                "Kodi hat Player.Open mit VideoPlayer abgelehnt (Code {}).".format(code),
                level=xbmc.LOGERROR,
            )
            raise RuntimeError("Kodi Player.Open abgelehnt (Code {})".format(code))
    except Exception as error:
        _player_debug_log(player_state, "Kodi-Öffnungsanforderung fehlgeschlagen nach {:.1f}ms ({}).".format(
            (time.monotonic() - rpc_started) * 1000, type(error).__name__))
        window.clearProperty(key)
        window.clearProperty(key + ".ready")
        player_state["stream_request_key"] = None
        player_state["owned"] = False
        player_state["av_ready"] = False
        player_state["pending_info_tag"] = None
        player_state["pending_audio_recovery"] = None
        _safe_log(
            "Kodi-Start mit VideoPlayer konnte nicht angefordert werden ({}).".format(
                type(error).__name__
            ),
            level=xbmc.LOGERROR,
        )
        raise
    _player_debug_log(
        player_state,
        "Kodi hat Player.Open für den FFmpegDirect-Resolver mit VideoPlayer angenommen; "
        "echte Live-Quelle und Startmetadaten werden vor dem Audiostart aufgelöst.",
    )


def _recover_stalled_kodi_stream(audio, player_state, playback):
    """Reopen Kodi's stream only after confirming the source is still delivering PCM."""
    now = time.monotonic()
    attempts = [
        attempt
        for attempt in player_state.get("audio_recovery_attempts", [])
        if now - attempt < 300.0
    ]
    player_state["audio_recovery_attempts"] = attempts
    if len(attempts) >= 2:
        if not player_state.get("audio_recovery_exhausted_logged"):
            _player_debug_log(
                player_state,
                "Kodi-Audiostream blieb nach zwei Wiederöffnungen stehen; "
                "keine weitere automatische Unterbrechung in diesem Zeitfenster.",
            )
            player_state["audio_recovery_exhausted_logged"] = True
        return
    last_attempt = player_state.get("audio_recovery_last_attempt", 0.0)
    if now - last_attempt < 30.0:
        return

    url = audio.playback_url
    artist_mbids = _artist_mbids_for_item(
        player_state.get("musicbrainz_resolver"), playback.get("item"))
    artist_fanart = _artist_fanart_for_item(player_state, playback.get("item"), artist_mbids)
    item = kodi_music_item(
        {"item": playback.get("item")}, url, xbmcgui.ListItem,
        artist_mbids_by_uri=artist_mbids, artist_fanart=artist_fanart,
        diagnostic_logger=player_state.get("debug_log"),
    )
    if not url or item is None:
        return

    player = player_state["player"]
    player_state["audio_recovery_last_attempt"] = now
    attempts.append(now)
    player_state["audio_recovery_exhausted_logged"] = False
    _player_debug_log(
        player_state,
        "Kodi-Audiostream wird nach bestätigtem Stillstand kontrolliert "
        "wieder geöffnet; Soloist meldet weiter Wiedergabe und RTP liefert Daten.",
    )
    try:
        audio.close_tcp_clients("Kontrollierte Wiederöffnung nach Kodi-Stillstand")
        player.suppress_next("stop")
        player.stop()
        deadline = time.monotonic() + 1.5
        while player.isPlaying() and time.monotonic() < deadline:
            xbmc.sleep(100)
        if player.isPlaying():
            raise RuntimeError("Kodi-Player stoppte vor Wiederöffnung nicht")
        player_state["owned"] = True
        player_state["pending_audio_recovery"] = {
            "requested_at": time.monotonic(),
            "track_identity": _item_identity_key(playback.get("item")),
        }
        _open_soloist_stream(player_state, url, item, artist_mbids, artist_fanart)
        player_state["kodi_stall_samples"] = 0
        _player_debug_log(
            player_state,
            "Kodi-Wiederöffnung angefordert; Erfolg wird erst nach onAVStarted bestätigt.",
        )
    except Exception as error:
        player_state["pending_audio_recovery"] = None
        player_state["owned"] = False
        player_state["av_ready"] = False
        _player_debug_log(
            player_state,
            "Automatische Kodi-Audiowiederöffnung fehlgeschlagen ({}).".format(
                type(error).__name__
            ),
        )


def _reattach_after_kodi_error(audio, player_state, websocket, musicbrainz_resolver=None):
    """Refresh Soloist state, then reattach a failed Kodi player if still active."""
    requested_at = player_state.get("kodi_error_reconnect_requested_at")
    if requested_at is None:
        return

    if not player_state.get("kodi_error_state_confirmed"):
        state_request_at = player_state.get("kodi_error_state_request_at")
        attempts = player_state.get("kodi_error_state_request_attempts", 0)
        now = time.monotonic()
        if state_request_at is not None and now - state_request_at < 5.0:
            return
        if attempts >= 2:
            player_state["kodi_error_reconnect_requested_at"] = None
            _player_debug_log(
                player_state,
                "Kodi-Wiederanbindung nach Playerfehler abgebrochen; "
                "Soloist hat auf zwei get_state-Anfragen keinen frischen "
                "Wiedergabestatus geliefert.",
            )
            xbmcgui.Dialog().notification(
                "Soloist",
                "Wiedergabestatus nicht erreichbar",
                xbmcgui.NOTIFICATION_ERROR,
                5000,
                False,
            )
            return
        if not websocket.is_connected():
            return
        if websocket.send_command("get_state"):
            player_state["kodi_error_state_request_at"] = now
            player_state["kodi_error_state_request_attempts"] = attempts + 1
            _player_debug_log(
                player_state,
                "Kodi-Wiederanbindung wartet auf frischen Soloist-Status "
                "(get_state-Anfrage {}).".format(attempts + 1),
            )
        return

    playback = player_state.get("playback") or {}
    if (
        player_state.get("manual_stop")
        or playback.get("status") not in ("playing", "buffering")
        or playback.get("is_active") is not True
        or not playback.get("item")
    ):
        player_state["kodi_error_reconnect_requested_at"] = None
        _player_debug_log(
            player_state,
            "Kodi-Wiederanbindung nach Playerfehler verworfen; "
            "Soloist meldet keine aktive Wiedergabe mehr.",
        )
        return

    player = player_state["player"]
    if player.isPlaying():
        try:
            current_file = player.getPlayingFile()
        except Exception:
            current_file = None
        if current_file == audio.playback_url:
            player_state["owned"] = True
            player_state["kodi_error_reconnect_requested_at"] = None
            _player_debug_log(
                player_state,
                "Kodi-Player ist wieder aktiv; keine zweite Quelle geöffnet.",
            )
        else:
            player_state["kodi_error_reconnect_requested_at"] = None
            _player_debug_log(
                player_state,
                "Kodi-Wiederanbindung nach Playerfehler abgebrochen; "
                "eine andere Kodi-Quelle spielt.",
            )
        return

    now = time.monotonic()
    attempts = [
        attempt
        for attempt in player_state.get("audio_recovery_attempts", [])
        if now - attempt < 300.0
    ]
    player_state["audio_recovery_attempts"] = attempts
    if len(attempts) >= 2:
        player_state["kodi_error_reconnect_requested_at"] = None
        _player_debug_log(
            player_state,
            "Kodi-Wiederanbindung nach Playerfehler wegen des Limits "
            "von zwei Versuchen in fünf Minuten ausgelassen.",
        )
        xbmcgui.Dialog().notification(
            "Soloist",
            "Kodi-Audiostream konnte nicht wiederhergestellt werden",
            xbmcgui.NOTIFICATION_ERROR,
            5000,
            False,
        )
        return

    url = audio.playback_url
    artist_mbids = _artist_mbids_for_item(musicbrainz_resolver, playback.get("item"))
    artist_fanart = _artist_fanart_for_item(player_state, playback.get("item"), artist_mbids)
    item = kodi_music_item(
        {"item": playback.get("item")}, url, xbmcgui.ListItem,
        artist_mbids_by_uri=artist_mbids, artist_fanart=artist_fanart,
        diagnostic_logger=player_state.get("debug_log"),
    )
    if not url or item is None:
        player_state["kodi_error_reconnect_requested_at"] = None
        _player_debug_log(
            player_state,
            "Kodi-Wiederanbindung nach Playerfehler fehlgeschlagen; "
            "Quelle oder ListItem fehlt.",
        )
        return

    attempts.append(now)
    player_state["audio_recovery_attempts"] = attempts
    player_state["audio_recovery_last_attempt"] = now
    player_state["pending_audio_recovery"] = {
        "requested_at": now,
        "track_identity": _item_identity_key(playback.get("item")),
        "cause": "player_error",
    }
    player_state["owned"] = True
    player_state["kodi_error_reconnect_requested_at"] = None
    _player_debug_log(
        player_state,
        "Kodi-Quelle nach Playerfehler wird aus dem letzten aktiven "
        "Soloist-Status neu geöffnet.",
    )
    try:
        _open_soloist_stream(player_state, url, item, artist_mbids, artist_fanart)
    except Exception as error:
        player_state["owned"] = False
        player_state["av_ready"] = False
        player_state["pending_audio_recovery"] = None
        _player_debug_log(
            player_state,
            "Kodi-Wiederanbindung nach Playerfehler konnte nicht angefordert "
            "werden ({}).".format(type(error).__name__),
        )


def _item_identity_key(item):
    if not isinstance(item, dict):
        return None
    decorations = item.get("decorations")
    if not isinstance(decorations, dict):
        return None
    identity = decorations.get("identity")
    if not isinstance(identity, dict):
        return None
    raw_identity = identity.get("uri") or identity.get("name")
    if not isinstance(raw_identity, str) or not raw_identity:
        return None
    return hashlib.sha256(raw_identity.encode("utf-8")).hexdigest()[:10]


def _diagnostic_track_label(item):
    """Return bounded title/artist text for opt-in playback diagnostics."""
    if not isinstance(item, dict):
        return "Titel=unbekannt Interpret=unbekannt"
    decorations = item.get("decorations")
    if not isinstance(decorations, dict):
        decorations = {}
    identity = decorations.get("identity")
    if not isinstance(identity, dict):
        identity = {}
    title = identity.get("name")
    if isinstance(title, str):
        title = " ".join(title.split())[:120]
    else:
        title = ""
    artists = creator_artists(item)
    artist_names = ", ".join(artist["name"] for artist in artists[:4])
    artist_names = " ".join(artist_names.split())[:120]
    return "Titel={} Interpret={}".format(
        title or "unbekannt", artist_names or "unbekannt"
    )


def _log_audio_flow_diagnostic(audio, player_state, websocket):
    """Check recovery conditions and optionally log the detailed audio path."""
    queue_bridge = player_state.get("queue_bridge")
    if queue_bridge and queue_bridge.busy():
        return
    enabled = player_state.get("debug_logging_enabled")
    debug_enabled = bool(callable(enabled) and enabled())
    playback = player_state.get("playback", {})
    if not isinstance(playback, dict) or playback.get("status") not in (
        "playing", "buffering"
    ):
        return
    now = time.monotonic()
    if now - player_state.get("last_audio_flow_diagnostic", 0.0) < AUDIO_FLOW_DIAGNOSTIC_INTERVAL:
        return
    player_state["last_audio_flow_diagnostic"] = now

    player = player_state["player"]
    kodi_playing = False
    kodi_source = "unbekannt"
    kodi_time = None
    current_file = None
    try:
        kodi_playing = _observe_player_call(
            player_state, "isPlaying/Audiofluss", player.isPlaying
        )
        if kodi_playing:
            current_file = _observe_player_call(
                player_state, "getPlayingFile/Audiofluss", player.getPlayingFile
            )
            if current_file == player_state.get("playback_url"):
                kodi_source = "soloist"
            elif isinstance(current_file, str) and current_file.startswith("pvr://"):
                kodi_source = "pvr"
            elif current_file:
                kodi_source = "andere"
            kodi_time = float(_observe_player_call(
                player_state, "getTime/Audiofluss", player.getTime
            ))
        else:
            kodi_source = "keine"
    except Exception as error:
        kodi_source = "abfrage-fehler-{}".format(type(error).__name__)

    position = playback.get("position")
    if not isinstance(position, dict):
        position = {}
    audio_snapshot = (
        audio.diagnostic_snapshot()
        if debug_enabled
        else "PulseAudio-Detaildiagnose=deaktiviert"
    )
    transport_state = audio.recovery_snapshot()
    _check_buffering_health(
        playback,
        player_state,
        websocket,
        transport_state,
        kodi_playing and current_file == player_state.get("playback_url"),
        time.monotonic(),
    )
    socket_snapshot = (
        websocket.diagnostic_snapshot()
        if debug_enabled
        else "WebSocket-Detaildiagnose=deaktiviert"
    )
    track_label = _diagnostic_track_label(playback.get("item"))
    track_identity = _item_identity_key(playback.get("item")) or "unbekannt"
    previous = player_state.get("last_audio_flow_sample")
    position_ms = position.get("position_ms")
    speed = position.get("speed")
    estimated_ms = _estimated_soloist_position_ms(position)
    now = time.monotonic()
    interval = now - previous["at"] if previous else None
    same_track = previous and previous.get("track_identity") == track_identity
    kodi_delta = (
        kodi_time - previous["kodi_time"]
        if same_track and kodi_time is not None and previous.get("kodi_time") is not None
        else None
    )
    soloist_delta = (
        estimated_ms - previous["soloist_ms"]
        if same_track and estimated_ms is not None and previous.get("soloist_ms") is not None
        else None
    )
    if (
        kodi_playing
        and not player_state.get("kodi_paused", False)
        and isinstance(speed, (int, float))
        and speed > 0
        and kodi_delta is not None
        and interval is not None
        and interval >= 4.0
    ):
        if 0 <= kodi_delta <= 0.1:
            player_state["kodi_stall_samples"] = player_state.get("kodi_stall_samples", 0) + 1
        else:
            player_state["kodi_stall_samples"] = 0
    else:
        player_state["kodi_stall_samples"] = 0
    stall_samples = player_state.get("kodi_stall_samples", 0)
    stall_marker = " KODI-UHR-STILLSTAND" if stall_samples >= 3 else ""
    zero_pcm_progressed = bool(
        previous
        and transport_state["zero_packets"] > previous.get("zero_packets", 0)
    )
    pcm_silence = bool(
        playback.get("status") == "playing"
        and playback.get("is_active") is True
        and isinstance(speed, (int, float))
        and speed > 0
        and interval is not None
        and interval >= 4.0
        and soloist_delta is not None
        and soloist_delta >= max(2000.0, interval * 500.0)
        and transport_state["connections"] > 0
        and transport_state["packet_age_ms"] is not None
        and transport_state["packet_age_ms"] <= 1500
        and zero_pcm_progressed
        and transport_state["zero_pcm_run_ms"] >= 15000
    )
    # A complete RTP outage is different from a stream of zero-valued PCM:
    # there are no packets to classify as silence, so the earlier detector
    # would never attempt recovery. Require an established packet stream,
    # advancing Soloist position, an owned Kodi stream and a long packet gap.
    rtp_stalled = bool(
        playback.get("status") == "playing"
        and playback.get("is_active") is True
        and isinstance(speed, (int, float))
        and speed > 0
        and interval is not None
        and interval >= 4.0
        and soloist_delta is not None
        and soloist_delta >= max(2000.0, interval * 500.0)
        and transport_state["connections"] > 0
        and transport_state["packet_age_ms"] is not None
        and transport_state["packet_age_ms"] >= 10000
        and transport_state["nonzero_packets"] > 0
    )
    pcm_marker = " PCM_NULLSIGNAL_BEI_FORTSCHRITT" if pcm_silence else ""
    rtp_marker = " RTP-PAKETSTILLSTAND" if rtp_stalled else ""
    owns_current_kodi_source = bool(
        kodi_playing
        and kodi_source == "soloist"
        and current_file == player_state.get("playback_url")
        and player_state.get("owned")
    )
    _check_buffering_health(playback, player_state, websocket, transport_state,
                            owns_current_kodi_source, now)
    pending = player_state.get("zero_pcm_recovery_pending")
    if pending is not None:
        still_active = bool(
            owns_current_kodi_source
            and playback.get("status") == "playing"
            and playback.get("is_active") is True
            and websocket.is_connected()
        )
        if not still_active:
            player_state["zero_pcm_recovery_pending"] = None
            player_state["zero_pcm_recovery_nonzero_samples"] = 0
            _player_debug_log(
                player_state,
                "Prüfung der PulseAudio-Wiederherstellung beendet, da Soloist oder "
                "Kodi den aktiven Stream inzwischen verlassen hat.",
            )
        else:
            nonzero_recent = bool(
                transport_state["nonzero_pcm_age_ms"] is not None
                and transport_state["nonzero_pcm_age_ms"] <= 1500
            )
            no_full_zero_packet_since_sample = bool(
                previous
                and transport_state["zero_packets"]
                == previous.get("zero_packets")
            )
            if nonzero_recent and no_full_zero_packet_since_sample:
                recovered_samples = player_state.get(
                    "zero_pcm_recovery_nonzero_samples", 0
                ) + 1
                player_state["zero_pcm_recovery_nonzero_samples"] = recovered_samples
            else:
                player_state["zero_pcm_recovery_nonzero_samples"] = 0

            if player_state.get("zero_pcm_recovery_nonzero_samples", 0) >= 2:
                player_state["zero_pcm_recovery_pending"] = None
                player_state["zero_pcm_recovery_nonzero_samples"] = 0
                _player_debug_log(
                    player_state,
                    "PulseAudio-Wiederherstellung bestätigt: Kodi empfing in zwei "
                    "aufeinanderfolgenden Diagnoseproben Nichtnull-PCM ohne Nullpaket dazwischen.",
                )
                _safe_log(
                    "PulseAudio-Wiederherstellung bestätigt; Nichtnull-Audio ist "
                    "wieder am Kodi-Stream angekommen.",
                    level=xbmc.LOGINFO,
                )
            elif now - pending.get("requested_at", now) >= 30.0:
                player_state["zero_pcm_recovery_pending"] = None
                player_state["zero_pcm_recovery_nonzero_samples"] = 0
                _player_debug_log(
                    player_state,
                    "PulseAudio-Sink-Neustart hat innerhalb von 30 s keinen "
                    "anhaltenden Nichtnull-PCM-Eingang zurückgebracht; "
                    "Soloist-Renderer bleibt als Fehlerquelle bestehen.",
                )
                _safe_log(
                    "PulseAudio-Wiederherstellung brachte innerhalb von 30 s "
                    "keinen anhaltenden Nichtnull-Audiostrom zurück.",
                    level=xbmc.LOGERROR,
                )
                xbmcgui.Dialog().notification(
                    "Soloist",
                    "Kein Ton; Audioausgabe konnte nicht wiederhergestellt werden",
                    xbmcgui.NOTIFICATION_ERROR,
                    5000,
                    False,
                )
    prior_audio_was_present = transport_state["nonzero_pcm_age_ms"] is not None
    audio_loss_recoverable = bool(
        (pcm_silence or rtp_stalled)
        and not player_state.get("kodi_paused", False)
        and owns_current_kodi_source
        and websocket.is_connected()
        and prior_audio_was_present
    )
    if pending is None and audio_loss_recoverable:
        recovery = audio.request_zero_pcm_recovery()
        if recovery == "started":
            player_state["zero_pcm_recovery_pending"] = {
                "requested_at": now,
                "track_identity": track_identity,
            }
            player_state["zero_pcm_recovery_nonzero_samples"] = 0
            _player_debug_log(
                player_state,
                "Audioverlust bei fortschreitender Soloist-Position erkannt ({}); "
                "kontrollierter Neustart nur des virtuellen PulseAudio-Sinks angefordert.".format(
                    "RTP-Paketstillstand seit {} ms".format(
                        transport_state["packet_age_ms"]
                    )
                    if rtp_stalled
                    else "Null-PCM seit {} ms".format(
                        transport_state["zero_pcm_run_ms"]
                    )
                ),
            )
            _safe_log(
                "Audioverlust erkannt; kontrollierte PulseAudio-Wiederherstellung "
                "angefordert ({}).".format(
                    "RTP-Paketstillstand seit {} ms".format(
                        transport_state["packet_age_ms"]
                    )
                    if rtp_stalled
                    else "Null-PCM seit {} ms".format(
                        transport_state["zero_pcm_run_ms"]
                    )
                ),
                level=xbmc.LOGINFO,
            )
        elif recovery == "cooldown" and not player_state.get(
            "zero_pcm_recovery_cooldown_logged"
        ):
            player_state["zero_pcm_recovery_cooldown_logged"] = True
            _player_debug_log(
                player_state,
                "PulseAudio-Sink-Neustart wegen Sicherheitsabstand übersprungen; "
                "Null-PCM besteht weiter.",
            )
    player_state["last_audio_flow_sample"] = {
        "at": now,
        "kodi_time": kodi_time,
        "soloist_ms": estimated_ms,
        "track_identity": track_identity,
        "tcp_bytes_sent": transport_state["sent_bytes"],
        "tcp_dropped_bytes": transport_state["dropped_bytes"],
        "zero_packets": transport_state["zero_packets"],
        "packet_age_ms": transport_state["packet_age_ms"],
    }
    source_progressed = bool(
        previous
        and (
            transport_state["sent_bytes"] > previous.get("tcp_bytes_sent", 0)
            or transport_state["dropped_bytes"]
            > previous.get("tcp_dropped_bytes", 0)
        )
    )
    if (
        stall_samples >= 3
        and not player_state.get("kodi_paused", False)
        and kodi_playing
        and kodi_source == "soloist"
        and current_file == player_state.get("playback_url")
        and playback.get("status") == "playing"
        and playback.get("is_active") is True
        and isinstance(speed, (int, float))
        and speed > 0
        and transport_state["connections"] > 0
        and transport_state["packet_age_ms"] is not None
        and transport_state["packet_age_ms"] <= 1500
        and transport_state["nonzero_pcm_age_ms"] is not None
        and transport_state["nonzero_pcm_age_ms"] <= 1500
        and source_progressed
    ):
        _recover_stalled_kodi_stream(audio, player_state, playback)
    anomaly = ", ".join(filter(None, (
        stall_marker.strip(), pcm_marker.strip(), rtp_marker.strip(),
        "Soloist={}".format(playback.get("status")) if playback.get("status") != "playing" else "",
        "Kodi-Quelle={}".format(kodi_source) if kodi_source != "soloist" else "",
        "Kodi-Uhr_steht={}/3".format(stall_samples) if 0 < stall_samples < 3 else "",
        "AV_unbestätigt" if not player_state.get("av_ready") else "",
        "Tag_ausstehend" if player_state.get("pending_info_tag") is not None else "",
    ))) or None
    last_logged = player_state.get("last_audio_flow_log") or {}
    since_log = now - last_logged.get("at", float("-inf"))
    if anomaly:
        log_due = (not last_logged.get("anomaly")
                   or since_log >= AUDIO_FLOW_LOG_ANOMALY_INTERVAL)
    else:
        log_due = (bool(last_logged.get("anomaly"))
                   or last_logged.get("track") != track_identity
                   or since_log >= AUDIO_FLOW_LOG_HEALTHY_INTERVAL)
    if debug_enabled and not log_due:
        player_state["last_audio_flow_log"] = dict(last_logged, anomaly=anomaly)
    if debug_enabled and log_due:
        if anomaly and not last_logged.get("anomaly"):
            _player_debug_log(player_state, "Audiofluss AUFFÄLLIG: {}.".format(anomaly))
        elif not anomaly and last_logged.get("anomaly"):
            _player_debug_log(player_state, "Audiofluss wieder normal (zuvor: {}).".format(
                last_logged["anomaly"]))
        player_state["last_audio_flow_log"] = {
            "at": now, "track": track_identity, "anomaly": anomaly}
        try:
            labels = ["MusicPlayer.Title", "MusicPlayer.Artist", "Player.Art(fanart)",
                      "Window(Visualisation).Property(ArtistSlideshow.Image)",
                      "MusicPlayer.Duration", "Player.Duration", "Player.Time", "Player.Progress"]
            display_started = time.monotonic()
            response = json.loads(xbmc.executeJSONRPC(json.dumps({
                "jsonrpc": "2.0", "id": 1, "method": "XBMC.GetInfoLabels",
                "params": {"labels": labels},
            })))
            values = response.get("result") if isinstance(response, dict) else None
            if not isinstance(values, dict) or any(not isinstance(values.get(key), str) for key in labels):
                raise ValueError("Incomplete Kodi display response")
            title = " ".join(values[labels[0]].split())[:120]
            artist = " ".join(values[labels[1]].split())[:120]
            fanart = bool(values[labels[2]])
            slideshow = bool(values[labels[3]])
            music_duration, player_duration, player_time, player_progress = (
                " ".join(values[key].split())[:40] or "unbekannt" for key in labels[4:]
            )
            display_ms = (time.monotonic() - display_started) * 1000
            _player_debug_log(
                player_state,
                "Kodi-Anzeigeprobe: Titel={} Interpret={} Fanart_vorhanden={} "
                "ArtistSlideshow_Bild_vorhanden={} Musikdauer={} Playerdauer={} "
                "Playerzeit={} Fortschritt={} AV_bestätigt={} Tag_ausstehend={} Abfrage={:.1f}ms.".format(
                    title or "leer", artist or "leer", fanart, slideshow,
                    music_duration, player_duration, player_time, player_progress,
                    bool(player_state.get("av_ready")),
                    player_state.get("pending_info_tag") is not None, display_ms,
                ),
            )
        except (RuntimeError, ValueError, TypeError) as error:
            _player_debug_log(player_state, "Kodi-Anzeigeprobe nicht verfügbar ({}).".format(
                type(error).__name__))
        _player_debug_log(
            player_state,
            "Audioflussprobe: Track={} {}; Soloist={} aktiv={} Position={}ms "
        "geschätzt={}ms Δ={}ms Tempo={}; Kodi-Player={} Quelle={} Zeit={}s Δ={}s "
            "Messintervall={}s Stillstandproben={}/3{}; {}; {}; {}.".format(
            track_identity,
            track_label,
            playback.get("status"),
            str(playback.get("is_active")).lower(),
            position_ms,
            estimated_ms,
            "unbekannt" if soloist_delta is None else int(soloist_delta),
            speed,
            ("pausiert" if player_state.get("kodi_paused", False)
             else "läuft" if kodi_playing else "steht"),
            kodi_source,
            "unbekannt" if kodi_time is None else "{:.3f}".format(kodi_time),
            "unbekannt" if kodi_delta is None else "{:.3f}".format(kodi_delta),
            "unbekannt" if interval is None else "{:.1f}".format(interval),
            stall_samples,
            stall_marker + pcm_marker + rtp_marker,
            socket_snapshot,
            audio_snapshot,
            (player_state["process_output_diagnostics"]()
             if callable(player_state.get("process_output_diagnostics"))
             else "SDK-Ausgabe: Diagnose nicht verfügbar"),
            ),
        )


def _log_queue_failure(player_state, error, phase):
    # No exception text, URLs, frame locals or command payloads: the exact code
    # location distinguishes a transient player read from a failed mutation.
    frames = traceback.extract_tb(error.__traceback__)
    location = ("{}:{}".format(os.path.basename(frames[-1].filename), frames[-1].lineno)
                if frames else "unbekannt")
    bridge = player_state.get("queue_bridge")
    pending = bridge.pending if bridge else None
    _player_debug_log(player_state,
        "Native Queue: {} {} Stelle={} Steuerphase={} Folgeaktionen={} AV={}.".format(
            phase, type(error).__name__, location,
            pending.get("phase") if pending else "keine", len(bridge.actions) if bridge else 0,
            bool(player_state.get("av_ready"))))


class SoloistKodiPlayer(xbmc.Player):
    def __init__(self, websocket, player_state):
        super().__init__()
        self.websocket = websocket
        self.player_state = player_state
        self.suppressed_callbacks = {}

    def suppress_next(self, callback_name):
        self.suppressed_callbacks[callback_name] = time.monotonic()

    def _consume_suppressed(self, callback_name):
        suppressed_at = self.suppressed_callbacks.pop(callback_name, None)
        if suppressed_at is None:
            return False
        if time.monotonic() - suppressed_at <= 10.0:
            return True
        _player_debug_log(
            self.player_state,
            "Veraltete interne Callback-Unterdrückung {} verworfen.".format(
                callback_name
            ),
        )
        return False

    def _log_callback(self, callback_name, detail=""):
        enabled = self.player_state.get("debug_logging_enabled")
        if not callable(enabled) or not enabled():
            return
        try:
            is_playing = _observe_player_call(
                self.player_state, "isPlaying/Callback", self.isPlaying
            )
            source = (_observe_player_call(
                self.player_state, "getPlayingFile/Callback", self.getPlayingFile
            ) if is_playing else "keine")
            player_time = (_observe_player_call(
                self.player_state, "getTime/Callback", self.getTime
            ) if is_playing else None)
        except Exception as error:
            is_playing = "unbekannt"
            source = "abfrage-fehler-{}".format(type(error).__name__)
            player_time = None
        source_kind = (
            "soloist" if source == self.player_state.get("playback_url")
            else "pvr" if isinstance(source, str) and source.startswith("pvr://")
            else "andere" if source not in (None, "keine")
            else "keine"
        )
        snapshot = getattr(self.websocket, "diagnostic_snapshot", None)
        socket_state = snapshot() if callable(snapshot) else "WebSocket-Telemetrie=unbekannt"
        _player_debug_log(
            self.player_state,
            "Kodi-Callback {}: Player={} Quelle={} Zeit={}s {}; {}".format(
                callback_name,
                "läuft" if is_playing is True else is_playing,
                source_kind,
                "unbekannt" if player_time is None else "{:.3f}".format(player_time),
                detail,
                socket_state,
            ).strip(),
        )

    def onPlayBackStarted(self):
        if self.player_state.get("owned"):
            self.player_state["kodi_paused"] = False
            self.player_state["av_ready"] = False
        queue_bridge = self.player_state.get("queue_bridge")
        if queue_bridge and self.player_state.get("owned"):
            generation = self.player_state.get("source_generation", 0) + 1
            self.player_state["source_generation"] = generation
            queue_bridge.callback("started", generation)
        self._log_callback("started")

    def onPlayBackEnded(self):
        self._log_callback("ended")
        queue_bridge = self.player_state.get("queue_bridge")
        if queue_bridge:
            queue_bridge.callback("ended", self._handle_stream_end)
            return
        self._handle_stream_end()

    def _handle_stream_end(self):
        if (
            self.player_state.get("paused_stream_detached")
            and self.player_state.get("pause_stop_expected")
        ):
            _player_debug_log(self.player_state, "Erwartetes Streamende bei Soloist-Pause.")
            return
        if not self.player_state.get("owned"):
            return
        try:
            kodi_still_playing = self.isPlaying()
        except Exception:
            kodi_still_playing = True
        if kodi_still_playing:
            return
        self.player_state["owned"] = False
        self.player_state["av_ready"] = False
        self.player_state["kodi_paused"] = False
        self.player_state["pending_info_tag"] = None
        self.player_state["kodi_error_reconnect_requested_at"] = time.monotonic()
        self.player_state["kodi_error_state_confirmed"] = False
        self.player_state["kodi_error_state_request_at"] = None
        self.player_state["kodi_error_state_request_attempts"] = 0
        _player_debug_log(
            self.player_state,
            "Kodi-Player endete während Soloist weiterlaufen kann; Besitz freigegeben, "
            "vor einer Wiederöffnung wird frischer Soloist-Status abgefragt.",
        )

    def onPlayBackError(self):
        self._log_callback("error")
        queue_bridge = self.player_state.get("queue_bridge")
        if queue_bridge:
            queue_bridge.callback("cancel", "Kodi-Playerfehler")
        if (
            self.player_state.get("paused_stream_detached")
            and self.player_state.get("pause_stop_expected")
        ):
            _player_debug_log(self.player_state, "Player meldet Abschluss des Pausenstreams.")
            return
        try:
            kodi_still_playing = self.isPlaying()
        except Exception:
            kodi_still_playing = True

        # Kodi can reject/terminate the TCP PCM source without changing
        # Soloist's upstream playback state. Release ownership so the next
        # authoritative Soloist playback event can attach the stream again.
        if self.player_state.get("owned") and not kodi_still_playing:
            self.player_state["owned"] = False
            self.player_state["av_ready"] = False
            self.player_state["pending_info_tag"] = None
            self.player_state["kodi_error_reconnect_requested_at"] = time.monotonic()
            self.player_state["kodi_error_state_confirmed"] = False
            self.player_state["kodi_error_state_request_at"] = None
            self.player_state["kodi_error_state_request_attempts"] = 0
            _player_debug_log(
                self.player_state,
                "Kodi-Playerfehler hat den Soloist-Player beendet; "
                "frage vor einer Wiederanbindung den aktuellen Soloist-Status ab.",
            )
        if self.player_state.get("pending_audio_recovery") is not None:
            self.player_state["pending_audio_recovery"] = None
            _player_debug_log(
                self.player_state,
                "Kodi meldet einen Playerfehler bei der Audio-Wiederöffnung.",
            )
            xbmcgui.Dialog().notification(
                "Soloist",
                "Kodi konnte den Audiostream nicht öffnen",
                xbmcgui.NOTIFICATION_ERROR,
                4000,
                False,
            )

    def onPlayBackSpeedChanged(self, speed):
        self._log_callback("speed_changed", "Tempo={}".format(speed))

    def onAVStarted(self):
        self._log_callback("av_started")
        source_known = True
        try:
            current_file = self.getPlayingFile()
        except Exception as error:
            current_file = None
            source_known = False
            _player_debug_log(
                self.player_state,
                "Kodi-AV-Quelle konnte nicht ermittelt werden ({}).".format(
                    type(error).__name__
                ),
            )
        soloist_file = self.player_state.get("playback_url")
        pending_recovery = self.player_state.get("pending_audio_recovery")
        if pending_recovery is not None and source_known:
            if current_file == soloist_file:
                self.player_state["pending_audio_recovery"] = None
                _player_debug_log(
                    self.player_state,
                    "Kodi bestätigt nach der Wiederöffnung onAVStarted für den Soloist-Stream.",
                )
                if pending_recovery.get("reason") not in ("resume", "start"):
                    xbmcgui.Dialog().notification(
                        "Soloist",
                        "Kodi hat den Audiostream erneut geöffnet",
                        xbmcgui.NOTIFICATION_INFO,
                        3000,
                        False,
                    )
            else:
                self.player_state["pending_audio_recovery"] = None
                _player_debug_log(
                    self.player_state,
                    "Wiederöffnung wurde durch eine andere Kodi-Quelle abgelöst.",
                )
        if (
            self.player_state["owned"]
            and current_file
            and soloist_file
            and current_file != soloist_file
        ):
            paused = self.websocket.send_command("pause")
            self.player_state["owned"] = False
            self.player_state["av_ready"] = False
            self.player_state["pending_info_tag"] = None
            self.player_state["manual_stop"] = paused
            queue_bridge = self.player_state.get("queue_bridge")
            if queue_bridge:
                queue_bridge.callback("cancel", "Andere Kodi-Quelle")
            _player_debug_log(
                self.player_state,
                "Fremde Kodi-Quelle gestartet; Soloist-Pause vorgemerkt={}.".format(
                    str(paused).lower()
                ),
            )
            return
        _player_debug_log(
            self.player_state,
            "Kodi-AV-Quelle erkannt: {}.".format(
                "Soloist" if current_file == soloist_file else "andere oder unbekannt"
            ),
        )
        self.player_state["av_ready"] = bool(
            soloist_file and current_file == soloist_file
        )
        key = self.player_state.get("stream_request_key")
        receipt = xbmcgui.Window(WINDOW_ID).getProperty(key + ".ready") if key else ""
        if self.player_state["av_ready"]:
            initial_revision = self.player_state.pop("resolved_metadata_revision", None)
            if initial_revision is not None and receipt == initial_revision:
                self.player_state["applied_info_tag_revision"] = initial_revision
                if self.player_state.get("info_tag_revision") == initial_revision:
                    self.player_state["pending_info_tag"] = None
                    _player_debug_log(self.player_state,
                        "Startmetadaten durch den bestätigten Plugin-Stream übernommen.")
        key = self.player_state.pop("stream_request_key", None)
        if key:
            xbmcgui.Window(WINDOW_ID).clearProperty(key)
            xbmcgui.Window(WINDOW_ID).clearProperty(key + ".ready")
        queue_bridge = self.player_state.get("queue_bridge")
        if queue_bridge:
            queue_bridge.callback("av_started", current_file)
        else:
            _flush_pending_info_tag(self.player_state)

    def _user_action(self, callback_name, command, **fields):
        if self._consume_suppressed(callback_name):
            _player_debug_log(
                self.player_state,
                "Kodi-Playercallback {} wurde intern unterdrückt.".format(callback_name)
            )
            return False
        if self.player_state["owned"]:
            queued = self.websocket.send_command(command, **fields)
            _player_debug_log(
                self.player_state,
                "Kodi-Playercallback {} an Soloist vorgemerkt={}.".format(
                    callback_name, str(queued).lower()
                )
            )
            return bool(queued)
        _player_debug_log(
            self.player_state,
            "Kodi-Playercallback {} ohne Add-on-Playerbesitz.".format(callback_name)
        )
        return False

    def onPlayBackPaused(self):
        queue_bridge = self.player_state.get("queue_bridge")
        if queue_bridge:
            queue_bridge.callback("cancel", "Kodi-Pause")
        if self.player_state.get("owned"):
            self.player_state["kodi_paused"] = True
        self._log_callback("paused")
        self._user_action("pause", "pause")

    def onPlayBackResumed(self):
        queue_bridge = self.player_state.get("queue_bridge")
        if queue_bridge:
            queue_bridge.callback("cancel", "Kodi-Fortsetzen während Übergabe")
        if self.player_state.get("owned"):
            self.player_state["kodi_paused"] = False
        self._log_callback("resumed")
        self._user_action("resume", "play")

    def onPlayBackStopped(self):
        queue_bridge = self.player_state.get("queue_bridge")
        if queue_bridge:
            queue_bridge.callback("cancel", "Kodi-Stopp")
        self.player_state["kodi_paused"] = False
        self._log_callback("stopped")
        if (
            self.player_state.get("paused_stream_detached")
            and self.player_state.get("pause_stop_expected")
        ):
            self._consume_suppressed("stop")
            self.player_state["owned"] = False
            self.player_state["av_ready"] = False
            self.player_state["pause_stop_confirmed"] = True
            self.player_state["pause_stop_expected"] = False
            _player_debug_log(self.player_state, "Pausenstream in Kodi gestoppt.")
            return
        if self._consume_suppressed("stop"):
            return
        if self._user_action("stop", "pause"):
            self.player_state["manual_stop"] = True
        self.player_state["owned"] = False
        self.player_state["av_ready"] = False

    def onPlayBackSeek(self, time, seek_offset):
        # Kodi delivers both arguments in milliseconds, relative to its stream.
        # Only the delta can be applied to the independent Soloist song clock.
        self._log_callback(
            "seek", "Streamziel={}ms Offset={}ms".format(time, seek_offset)
        )
        queue_bridge = self.player_state.get("queue_bridge")
        if queue_bridge and queue_bridge.busy():
            _player_debug_log(self.player_state,
                "Kodi-Suchaktion während Titelwechsel oder kurzer Beruhigungszeit nicht weitergegeben.")
            return
        if not self.player_state["owned"] or not self.player_state.get("av_ready"):
            return
        expected_source = self.player_state.get("playback_url")
        try:
            current_source = _observe_player_call(
                self.player_state, "getPlayingFile/Seek", self.getPlayingFile
            )
        except RuntimeError:
            return  # Playback can finish between the callback and this read.
        if not expected_source or current_source != expected_source:
            return
        position = _estimated_soloist_position_ms(
            (self.player_state.get("playback") or {}).get("position")
        )
        if (
            position is None or isinstance(seek_offset, bool)
            or not isinstance(seek_offset, (int, float)) or not math.isfinite(seek_offset)
        ):
            _player_debug_log(
                self.player_state,
                "Kodi-Suchaktion nicht weitergegeben: Soloist-Position oder Offset unbekannt.",
            )
            return
        target_ms = max(0, position + int(seek_offset))
        queued = self.websocket.send_command("seek", position_ms=target_ms)
        _player_debug_log(
            self.player_state,
            "Kodi-Suchaktion: Soloist-Ziel={}ms Offset={}ms vorgemerkt={}.".format(
                target_ms, seek_offset, str(queued).lower()
            ),
        )


def _stop_owned_player(player_state):
    if not player_state["owned"]:
        return "not_owned"
    player = player_state["player"]
    try:
        is_playing = player.isPlaying()
    except Exception as error:
        _player_debug_log(
            player_state,
            "Kodi-Playerstatus vor Stopp nicht lesbar; stop wird zur Sicherheit "
            "nicht aufgerufen ({}).".format(type(error).__name__),
        )
        return "failed"
    if not is_playing:
        player_state["owned"] = False
        player_state["av_ready"] = False
        player_state["pending_info_tag"] = None
        _player_debug_log(
            player_state,
            "Kodi-Playerstopp übersprungen: Player steht bereits; "
            "kein Kodi-Playeraufruf erforderlich.",
        )
        return "not_playing"
    try:
        current_file = player.getPlayingFile()
    except Exception as error:
        _player_debug_log(
            player_state,
            "Kodi-Quelle vor Stopp nicht lesbar; fremde Wiedergabe bleibt "
            "unangetastet ({}).".format(type(error).__name__),
        )
        return "failed"
    if current_file != player_state.get("playback_url"):
        player_state["owned"] = False
        player_state["av_ready"] = False
        player_state["pending_info_tag"] = None
        _player_debug_log(
            player_state,
            "Kodi-Playerstopp übersprungen: Kodi spielt eine andere Quelle; "
            "diese bleibt unangetastet.",
        )
        return "other_source"
    player_state["owned"] = False
    player_state["av_ready"] = False
    player_state["pending_info_tag"] = None
    player.suppress_next("stop")
    player.stop()
    return "stopped"


def _release_owned_player_async(player_state):
    """Stop our playback without waiting for Kodi's main thread.

    xbmc.Player().stop() blocks until Kodi's main loop handles it. When Kodi
    stops the service (exit, disable, update) that loop waits for the
    service itself: both wait until Kodi kills the script after 5 s and can
    hang (Odroid C2, 0.3.94). Closing the TCP clients already ends the
    stream; a queued, non-blocking stop is only a safety net.
    """
    if not player_state.get("owned"):
        return "not_owned"
    player_state["owned"] = False
    player_state["av_ready"] = False
    player_state["pending_info_tag"] = None
    player = player_state.get("player")
    try:
        ours = (player is not None and player.isPlaying()
                and player.getPlayingFile() == player_state.get("playback_url"))
    except RuntimeError:
        ours = False
    if ours:
        if hasattr(player, "suppress_next"):
            player.suppress_next("stop")
        xbmc.executebuiltin("PlayerControl(Stop)")
        return "stop_queued"
    return "not_playing"


def _stop_owned_player_and_wait(player_state, timeout=3.0):
    stop_result = _stop_owned_player(player_state)
    if stop_result == "failed":
        return False
    if stop_result != "stopped":
        return True
    player = player_state["player"]
    deadline = time.monotonic() + max(0.0, float(timeout))
    while time.monotonic() < deadline:
        if not player.isPlaying():
            return True
        xbmc.sleep(100)
    return not player.isPlaying()


def _shutdown_step(name, callback, api_key):
    """Run one shutdown action without skipping the remaining cleanup on failure."""
    _safe_log("Kodi-Shutdown: {} beginnt.".format(name), api_key, xbmc.LOGDEBUG)
    started = time.monotonic()
    try:
        result = callback()
    except Exception as error:
        _safe_log(
            "Kodi-Shutdown: {} fehlgeschlagen ({}).".format(
                name, type(error).__name__
            ),
            api_key,
            xbmc.LOGERROR,
        )
        return False
    else:
        elapsed = time.monotonic() - started
        _safe_log("Kodi-Shutdown: {} abgeschlossen ({:.1f}s).".format(name, elapsed), api_key,
                  xbmc.LOGINFO if elapsed >= 0.5 else xbmc.LOGDEBUG)
        return result is not False


def _control_request(websocket, process, control, playback):
    if not process.is_running():
        return "not_running"
    if control == "toggle":
        status = playback.get("status") if isinstance(playback, dict) else None
        command = "pause" if status in ("playing", "buffering") else "play"
    else:
        command = {"previous": "skip_prev", "next": "skip_next"}.get(control)
    if command is None:
        return "invalid_command"
    return "control_queued" if websocket.send_command(command) else "command_failed"


def _command_state_matches(pending, state, event_type):
    command = pending.get("command")
    status = state.get("status")
    if event_type != "command_result":
        if command in ("pause", "play") and event_type not in (
            "playback_changed",
            "playback_state",
            "position_sync",
        ):
            return False
        if command in ("skip_next", "skip_prev") and event_type not in (
            "track_changed",
            "playback_state",
        ):
            return False
    if command == "pause":
        return status == "paused" or (
            event_type == "position_sync"
            and isinstance(state.get("position"), dict)
            and state["position"].get("speed") == 0.0
        )
    if command == "play":
        return status in ("playing", "buffering") and state.get("is_active") is True
    if command in ("skip_next", "skip_prev"):
        if event_type == "track_changed":
            return True
        current_track = _item_identity_key(state.get("item"))
        if current_track and current_track != pending.get("track_before"):
            return True
        changed_at = state.get("last_track_changed_at")
        accepted_at = pending.get("accepted_at")
        return (
            isinstance(changed_at, (int, float))
            and isinstance(accepted_at, (int, float))
            and -1.0 <= accepted_at - changed_at <= 3.0
        )
    return False


def _record_command_acceptance(event, player_state):
    command = event.get("command")
    if command not in ("pause", "play", "skip_next", "skip_prev"):
        return
    state = dict(player_state.get("playback") or {})
    state["last_track_changed_at"] = player_state.get("last_track_changed_at")
    pending = {
        "command": command,
        "accepted_at": time.monotonic(),
        "track_before": _item_identity_key(state.get("item")),
    }
    if _command_state_matches(pending, state, "command_result"):
        _player_debug_log(
            player_state,
            "Soloist-Befehl {} angenommen; passender Wiedergabestatus ist "
            "bereits beobachtet.".format(command),
        )
        return
    pending_commands = player_state.setdefault("pending_command_confirmations", [])
    pending_commands.append(pending)
    if len(pending_commands) > 16:
        expired = pending_commands.pop(0)
        _player_debug_log(
            player_state,
            "Statusbestätigung für Befehl {} wegen zu vieler offener "
            "Bestätigungen verworfen.".format(expired["command"]),
        )


def _confirm_playback_command(event, player_state):
    pending_commands = player_state.get("pending_command_confirmations", [])
    state = dict(player_state.get("playback") or {})
    state["last_track_changed_at"] = player_state.get("last_track_changed_at")
    remaining = []
    for pending in pending_commands:
        if _command_state_matches(pending, state, event.get("type")):
            _player_debug_log(
                player_state,
                "Soloist-Befehl {}: passender Status nach Annahme beobachtet "
                "(Ereignis {}).".format(pending["command"], event.get("type")),
            )
        else:
            remaining.append(pending)
    player_state["pending_command_confirmations"] = remaining


def _expire_playback_command_confirmations(player_state, now=None):
    now = time.monotonic() if now is None else now
    remaining = []
    for pending in player_state.get("pending_command_confirmations", []):
        if now - pending.get("accepted_at", now) >= COMMAND_CONFIRMATION_TIMEOUT:
            _player_debug_log(
                player_state,
                "Soloist-Befehl {} wurde angenommen, aber innerhalb von {} s "
                "wurde kein passender Wiedergabestatus beobachtet; es erfolgt "
                "keine automatische Wiederholung.".format(
                    pending["command"], int(COMMAND_CONFIRMATION_TIMEOUT)
                ),
            )
        else:
            remaining.append(pending)
    player_state["pending_command_confirmations"] = remaining


# Soloist refuses values below 100 MB ("must be 0 (no limit) or >= 100").
CACHE_SIZE_CHOICES = (100, 250, 500, 1000, 2000, 0)  # 0 = unlimited
DEFAULT_CACHE_SIZE_MB = 100


CACHE_TRIM_INTERVAL = 60.0
CACHE_TRIM_KEEP_SECONDS = 600.0   # current and prefetched tracks stay
# Soloist stores one track per file: cache/cache/<xx>/<sha1>.file (N2+ listing,
# 30.11.2026: 12 such files, 0.8-52 MB, nothing else). Only those are trimmed.
CACHE_TRIM_SUFFIX = ".file"


def _trim_soloist_cache(data_path, limit_mb, now=None):
    """Keep Soloist's cache under limit_mb; Soloist ignores --cache-size.

    Measured on the N2+ (0.3.97): with --cache-size 100 the cache grew to
    270 MB in 20 minutes of Lossless. Deletes the oldest track files not
    touched in the last 10 minutes. Returns (bytes before, freed).
    Only Soloist's track files (*.file) are deleted; anything else stays.
    """
    if not limit_mb:
        return 0, 0
    cache_dir = os.path.realpath(os.path.join(data_path, "soloist", "cache"))
    if not os.path.isdir(cache_dir):
        return 0, 0
    now = time.time() if now is None else now
    files, total = [], 0
    for root, _, names in os.walk(cache_dir, followlinks=False):
        for name in names:
            path = os.path.join(root, name)
            try:
                info = os.lstat(path)
            except OSError:
                continue
            if not os.path.isfile(path) or os.path.islink(path):
                continue
            total += info.st_size
            files.append((info.st_mtime, info.st_size, path))
    limit = int(limit_mb) * 1048576
    if total <= limit:
        return total, 0
    freed = 0
    for mtime, size, path in sorted(files):
        if total - freed <= limit:
            break
        if not path.endswith(CACHE_TRIM_SUFFIX) or now - mtime < CACHE_TRIM_KEEP_SECONDS:
            continue
        try:
            os.unlink(path)
            freed += size
        except OSError:
            pass
    return total, freed


def _clear_soloist_cache(data_path):
    """Delete the contents of Soloist's cache folder; returns bytes freed.

    Only the add-on's own cache folder is touched, while Soloist is stopped.
    """
    cache_dir = os.path.realpath(os.path.join(data_path, "soloist", "cache"))
    if not os.path.isdir(cache_dir):
        return 0
    freed = 0
    for name in os.listdir(cache_dir):
        path = os.path.join(cache_dir, name)
        if os.path.dirname(os.path.realpath(path)) != cache_dir:
            continue  # never follow links out of the cache folder
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                for root, _, files in os.walk(path):
                    for file_name in files:
                        try:
                            freed += os.path.getsize(os.path.join(root, file_name))
                        except OSError:
                            pass
                shutil.rmtree(path)
            else:
                freed += os.path.getsize(path)
                os.unlink(path)
        except OSError:
            pass
    return freed


def _cache_size_mb(addon):
    """Cache limit from the settings; unknown values fall back to the default."""
    try:
        value = addon.getSettingInt("cache_size_mb")
    except (RuntimeError, TypeError, ValueError, AttributeError):
        return DEFAULT_CACHE_SIZE_MB
    return value if value in CACHE_SIZE_CHOICES else DEFAULT_CACHE_SIZE_MB


def _start_soloist(addon, data_path, process, audio, websocket, allow_download=False,
                   updater=None, progress=None):
    """Start Soloist without reporting success before the process exists."""
    api_key = load_api_key(data_path)
    device_name = addon.getSetting("device_name").strip()
    if not api_key or not device_name:
        return "configuration_missing"

    binary_path = os.path.join(data_path, "soloist", "bin", "soloist")
    try:
        platform = detect_platform()
    except UnsupportedPlatformError as error:
        _safe_log("Soloist nicht startbar: {}".format(error), api_key, xbmc.LOGERROR)
        return "unsupported_platform"
    if not process.is_running():
        problem = audio.availability()
        if problem:
            _safe_log("Soloist nicht startbar: PulseAudio {}.".format({
                "missing": "fehlt (kein pactl)", "not_running": "läuft nicht",
                "no_sink": "hat kein Ausgabegerät"}.get(problem, problem)),
                api_key, xbmc.LOGERROR)
            return "pulseaudio_" + problem
    installed = os.path.isfile(binary_path)
    if installed and not binary_matches_platform(binary_path, platform):
        # E.g. a data folder copied from another device: replace on download.
        _safe_log("Installiertes Soloist passt nicht zu diesem System ({}).".format(platform),
                  api_key, xbmc.LOGWARNING)
        installed = False
    if not installed:
        if not allow_download:
            return "binary_missing"
        try:
            binary_path, version = install_soloist(data_path, platform=platform,
                                                   progress=progress)
            _safe_log("Spotify Soloist installiert ({}): {}".format(platform, version), api_key)
        except MissingLibraryError as error:
            _safe_log("Soloist-Installation fehlgeschlagen: {}".format(error),
                      api_key, xbmc.LOGERROR)
            return "library_missing"
        except SoloistRuntimeError as error:
            _safe_log(
                "Soloist-Installation fehlgeschlagen: {}".format(error),
                api_key,
                xbmc.LOGERROR,
            )
            return "install_failed"
        process.binary_path = binary_path
        if updater is not None:
            updater.note_installed(version, platform)
    elif updater is not None and not process.is_running():
        problem = _check_soloist_lifetime(data_path, binary_path, platform, api_key, updater)
        if problem:
            return problem

    if process.is_running():
        return "already_running"

    try:
        audio.setup()
    except AudioSetupError as error:
        _safe_log(
            "PulseAudio-/TCP-Audiopfad konnte nicht eingerichtet werden: {}".format(error),
            api_key,
            xbmc.LOGERROR,
        )
        return "audio_setup_failed"

    try:
        code = process.start(
            device_name,
            api_key,
            audio_sink=audio.sink_name,
            cache_size_mb=_cache_size_mb(addon),
        )
    except Exception:
        audio.cleanup()
        raise
    if code != "started":
        audio.cleanup()
        if code == "start_failed":
            _safe_log("Soloist-Prozess konnte nicht gestartet werden.", api_key, xbmc.LOGERROR)
        return code

    try:
        websocket.start()
    except Exception:
        process.stop()
        audio.cleanup()
        raise
    if not process.is_running():
        websocket.stop()
        process.poll_exit()
        audio.cleanup()
        return "start_failed"
    _safe_log("Soloist-Prozess läuft; Steuerverbindung wird aufgebaut.", api_key)
    return "started"


def _check_soloist_lifetime(data_path, binary_path, platform, api_key, updater):
    """Log the build's expiry; replace an expired build now, a due one in background."""
    try:
        version = installed_version(binary_path, platform)
    except MissingLibraryError as error:
        # E.g. an installation from before 0.3.83 on 64-bit LibreELEC.
        if error.library != "libatomic.so.1":
            _safe_log("Soloist nicht startbar: {}".format(error), api_key, xbmc.LOGERROR)
            return "library_missing"
        try:
            install_libatomic(os.path.dirname(os.path.dirname(binary_path)), platform)
            version = installed_version(binary_path, platform)
        except SoloistRuntimeError as repair_error:
            _safe_log("libatomic konnte nicht nachgeladen werden: {}".format(repair_error),
                      api_key, xbmc.LOGERROR)
            return "library_missing"
        _safe_log("libatomic für Soloist nachgeladen.", api_key)
    except SoloistRuntimeError as error:
        _safe_log("Soloist-Version nicht lesbar: {}".format(error), api_key, xbmc.LOGWARNING)
        return None
    updater.note_installed(version, platform)
    state = updater.state()
    _safe_log("Soloist {}; läuft ab am {} ({}).".format(
        version, expiry_date(version) or "unbekannt", state), api_key)
    if state == "expired":
        try:
            _, version = install_soloist(data_path, platform=platform)
        except SoloistRuntimeError as error:
            _safe_log("Abgelaufenes Soloist konnte nicht aktualisiert werden: {}".format(error),
                      api_key, xbmc.LOGERROR)
            return
        updater.note_installed(version, platform)
        _safe_log("Soloist aktualisiert: {}".format(version), api_key)
    elif state == "due":
        if updater.start():
            _safe_log("Soloist-Aktualisierung im Hintergrund gestartet.", api_key)


def _log_soloist_output(message, process, source_quality):
    """Log a forwarded Soloist line and read the track's source quality from it."""
    try:
        source_quality.feed(message)
    except (ValueError, TypeError):
        pass
    _safe_log(message, process.api_key)


class _LiveAddon:
    """Kodi returns a long-lived Addon object's settings as of its creation.

    The service keeps running, so a toggle in the add-on settings would
    only take effect after a restart (0.3.88: volume option switched off
    but still active). Re-create the Addon object after Kodi reports a
    settings change.
    """

    def __init__(self, factory=None):
        self._factory = factory or xbmcaddon.Addon
        self._addon = self._factory()
        self._stale = False

    def mark_stale(self):
        self._stale = True

    def __getattr__(self, name):
        if self._stale:
            self._addon = self._factory()
            self._stale = False
        return getattr(self._addon, name)


class _SettingsMonitor(xbmc.Monitor):
    def __init__(self, on_settings_changed):
        super().__init__()
        self._on_settings_changed = on_settings_changed

    def onSettingsChanged(self):
        self._on_settings_changed()


def _shutdown_soloist(process, websocket, audio, player_state, reason="Soloist-Stopp"):
    """Stop Soloist and reset playback state (menu stop and update restart)."""
    audio.close_tcp_clients(reason)
    code = process.stop()
    websocket.stop()
    _stop_owned_player(player_state)
    player_state["playback"] = {}
    player_state["last_status"] = None
    player_state["manual_stop"] = False
    player_state["paused_stream_detached"] = False
    player_state["pause_stop_expected"] = False
    player_state["pending_audio_recovery"] = None
    audio.cleanup()
    player_state["connection_notice_deadline"] = None
    player_state["connection_failure_notified"] = False
    player_state["connection_was_ready"] = False
    return code


def _soloist_idle(process, player_state):
    """True when restarting Soloist interrupts nothing the user hears or controls."""
    bridge = player_state.get("queue_bridge")
    playback = player_state.get("playback") or {}
    # Idle, or Spotify plays on another device (this one is not active).
    inactive = (player_state.get("last_status") in (None, "idle")
                or playback.get("is_active") is False)
    return (not player_state.get("owned") and inactive
            and not (bridge is not None and bridge.busy()))


def _service_soloist_update(addon, data_path, process, audio, websocket, player_state):
    """Finish background updates: restart Soloist on the new build when safe."""
    updater = player_state.get("soloist_updater")
    if updater is None:
        return
    if process.is_running():
        updater.tick()
    result = updater.take_result()
    if result is not None:
        ok, detail = result
        if ok:
            _safe_log("Neues Soloist geladen: {}".format(detail), process.api_key)
        else:
            _safe_log("Soloist-Aktualisierung fehlgeschlagen: {}".format(detail),
                      process.api_key, xbmc.LOGERROR)
            if player_state.pop("restart_after_update", False):
                _notify(addon, 32066, xbmcgui.NOTIFICATION_ERROR)
    expired_restart = player_state.get("restart_after_update") and not updater.busy()
    if not (updater.restart_pending or expired_restart):
        return
    if not process.is_running() and not expired_restart:
        # Stopped on purpose: the new build is used at the next start.
        updater.restart_pending = False
        return
    if process.is_running():
        if not _soloist_idle(process, player_state):
            return
        _safe_log("Soloist wird für die neue Version neu gestartet.", process.api_key)
        _shutdown_soloist(process, websocket, audio, player_state,
                          "Soloist-Neustart für neue Version")
    updater.restart_pending = False
    player_state.pop("restart_after_update", None)
    code = _start_soloist(addon, data_path, process, audio, websocket, updater=updater)
    if code == "started":
        player_state["playback_url"] = audio.playback_url
        player_state["connection_notice_deadline"] = time.monotonic() + CONNECTION_NOTICE_TIMEOUT
    _safe_log("Soloist-Neustart nach Aktualisierung: {}".format(code), process.api_key)


def _error_summary(error):
    """Type, message and code location of an exception for one log line."""
    frames = traceback.extract_tb(error.__traceback__)
    where = " bei {}:{} {}()".format(os.path.basename(frames[-1].filename),
                                     frames[-1].lineno, frames[-1].name) if frames else ""
    message = str(error).replace("\n", " ")[:200]
    return "{}{}{}".format(type(error).__name__, " ({})".format(message) if message else "", where)


def _download_progress(window, request_id):
    """Publish download progress for the menu's progress dialog (whole percent)."""
    last = {}

    def report(stage, done, total):
        percent = min(100, done * 100 // total) if total > 0 else 0
        state = (stage, percent, done // (1024 * 1024))
        if state == last.get("state"):
            return
        last["state"] = state
        window.setProperty(PROGRESS_PROPERTY, json.dumps({
            "request_id": request_id, "stage": stage, "percent": percent,
            "done": done, "total": total}))
    return report


def _handle_command(command, addon, data_path, process, window, audio, websocket, player_state):
    request_id = command.get("request_id")
    action = command.get("action")
    queue_bridge = player_state.get("queue_bridge")
    if queue_bridge and action in ("stop", "prepare_update", "clear_cache"):
        queue_bridge.close()
    if action == "clear_cache":
        was_running = process.is_running()
        if was_running:
            _shutdown_soloist(process, websocket, audio, player_state,
                              "Soloist-Stopp zum Leeren des Caches")
        freed = _clear_soloist_cache(data_path)
        _safe_log("Soloist-Cache geleert: {:.1f} MB freigegeben.".format(freed / 1048576.0),
                  process.api_key)
        if was_running:
            code = _start_soloist(addon, data_path, process, audio, websocket,
                                  updater=player_state.get("soloist_updater"))
            if code == "started":
                player_state["playback_url"] = audio.playback_url
        _result(window, request_id, "cache_cleared:{}".format(int(freed // 1048576)))
        return
    if action == "stop":
        code = _shutdown_soloist(process, websocket, audio, player_state,
                                 "Soloist-Stopp über Add-on-Menü")
        _result(window, request_id, code)
        return
    if action == "prepare_update":
        if not request_id:
            _result(window, request_id, "invalid_command")
            return
        player_state["update_request_id"] = request_id
        _result(window, request_id, "stopping_for_update")
        _safe_log("Kodi-Updatevorbereitung angefordert; Dienst fährt kontrolliert herunter.", process.api_key)
        return
    if action == "status":
        if process.is_running():
            code = "ready" if websocket.is_connected() else "running_disconnected"
        elif not load_api_key(data_path) or not addon.getSetting("device_name").strip():
            code = "configuration_missing"
        elif not os.path.isfile(os.path.join(data_path, "soloist", "bin", "soloist")):
            code = "binary_missing"
        else:
            code = "not_running"
        _result(window, request_id, code)
        return
    if action == "control":
        if queue_bridge and queue_bridge.busy():
            if (command.get("control") == "toggle"
                    and player_state.get("playback", {}).get("status") in ("playing", "buffering")):
                queue_bridge.cancel("Pause über Add-on-Menü")
            else:
                _result(window, request_id, "command_failed")
                return
        code = _control_request(
            websocket,
            process,
            command.get("control"),
            player_state["playback"],
        )
        _result(window, request_id, code)
        return
    if action != "start":
        _result(window, request_id, "invalid_command")
        return
    code = _start_soloist(
        addon,
        data_path,
        process,
        audio,
        websocket,
        allow_download=bool(command.get("allow_download")),
        updater=player_state.get("soloist_updater"),
        progress=_download_progress(window, request_id),
    )
    window.clearProperty(PROGRESS_PROPERTY)
    _safe_log("Soloist-Start über Add-on-Menü: {}".format(code), load_api_key(data_path))
    if code in ("started", "already_running"):
        if code == "started":
            player_state["paused_stream_detached"] = False
            player_state["pause_stop_expected"] = False
            player_state["pending_audio_recovery"] = None
        player_state["playback_url"] = audio.playback_url
        player_state["connection_notice_deadline"] = (
            time.monotonic() + CONNECTION_NOTICE_TIMEOUT
        )
        player_state["connection_failure_notified"] = False
        player_state["connection_was_ready"] = websocket.is_connected()
    _result(window, request_id, code)


def _artist_mbids_for_item(resolver, item):
    if resolver is None:
        return {}
    artist_mbids = {}
    for artist in creator_artists(item):
        mbid = resolver.lookup_or_queue(artist["uri"], artist["name"])
        if mbid:
            artist_mbids[artist["uri"]] = mbid
    return artist_mbids


def _artist_fanart_for_item(player_state, item, artist_mbids=None):
    resolver = player_state.get("library_artwork")
    artists = creator_artists(item)
    if resolver is None or not artists:
        return ""
    # Use the primary track artist, never a guessed album or previous artist.
    artist = artists[0]
    return resolver.lookup_or_queue(
        artist["uri"], artist["name"], (artist_mbids or {}).get(artist["uri"])) or ""


def _refresh_library_artwork(audio, player_state, musicbrainz_resolver):
    """Apply cached art for the current item only; database reads run elsewhere."""
    if (player_state.get("library_artwork") is None or not player_state.get("owned")
            or not player_state.get("av_ready")):
        return
    bridge = player_state.get("queue_bridge")
    if bridge and (bridge.busy() or bridge.metadata_busy()):
        return
    item = player_state.get("playback", {}).get("item")
    artist_mbids = _artist_mbids_for_item(musicbrainz_resolver, item)
    fanart = _artist_fanart_for_item(player_state, item, artist_mbids)
    revision = music_item_revision(item, artist_mbids, fanart)
    if player_state.get("info_tag_revision") == revision:
        return
    tag = kodi_music_item({"item": item}, audio.playback_url, xbmcgui.ListItem,
                          artist_mbids_by_uri=artist_mbids, artist_fanart=fanart)
    if tag is not None:
        _queue_info_tag(player_state, tag, artist_mbids, fanart)
        if bridge:
            bridge.dirty = True
        _player_debug_log(player_state,
            "Kodi-Datenbank-Fanart nachgeführt; Bild_vorhanden={}.".format(bool(fanart)))


def _apply_musicbrainz_result(result, resolver, audio, player_state):
    if result is None:
        return
    artist_uri, mbid = result
    if not mbid or not player_state.get("owned"):
        return
    item = player_state.get("playback", {}).get("item")
    if not any(artist["uri"] == artist_uri for artist in creator_artists(item)):
        return
    artist_mbids = _artist_mbids_for_item(resolver, item)
    artist_fanart = _artist_fanart_for_item(player_state, item, artist_mbids)
    list_item = kodi_music_item(
        {"item": item},
        audio.playback_url,
        xbmcgui.ListItem,
        artist_mbids_by_uri=artist_mbids, artist_fanart=artist_fanart,
        diagnostic_logger=player_state.get("debug_log"),
    )
    if list_item is None:
        return
    _queue_info_tag(player_state, list_item, artist_mbids, artist_fanart)


def _adopt_playlist_stream(audio, player_state):
    """Own the live stream Kodi opens for a playlist row chosen while stopped.

    Kodi itself opens the selected row through the plugin resolver, so no
    Player.Open is issued here; only the add-on's pause/stop state is undone.
    """
    audio.set_playback_enabled(True)
    player_state.update(
        paused_stream_detached=False, pause_stop_expected=False, manual_stop=False,
        kodi_paused=False, owned=True, av_ready=False, pending_audio_recovery=None,
        kodi_error_reconnect_requested_at=None,
    )
    _player_debug_log(
        player_state,
        "Playlist-Auswahl aus gestoppter Wiedergabe: Live-Stream übernommen, "
        "Kodi öffnet den gewählten Eintrag selbst.",
    )


def _resume_detached_stream(audio, player_state, musicbrainz_resolver=None):
    """Reopen at the live edge only after the old Kodi player has stopped."""
    if not player_state.get("paused_stream_detached"):
        return
    if not player_state.get("pause_stop_confirmed"):
        requested_at = player_state.get("pause_stop_requested_at", time.monotonic())
        if time.monotonic() - requested_at < 3.0:
            return
        if not player_state["player"].isPlaying():
            player_state["pause_stop_confirmed"] = True
            player_state["pause_stop_expected"] = False
            _player_debug_log(
                player_state,
                "Stoppcallback fehlt; Kodi bestätigt nach Statusabfrage "
                "einen stehenden Player. Fortsetzen ist wieder zulässig.",
            )
        elif not player_state.get("pause_stop_timeout_logged"):
            player_state["pause_stop_timeout_logged"] = True
            _player_debug_log(
                player_state,
                "Kodi bestätigt den Pausenstopp nicht innerhalb von 3 s; "
                "kein neuer Audiostream wird darübergelegt.",
            )
        if not player_state.get("pause_stop_confirmed"):
            return
    state = player_state.get("playback") or {}
    bridge = player_state.get("queue_bridge")
    if (
        state.get("status") != "playing"
        or state.get("is_active") is not True
        or not state.get("item")
        or player_state.get("manual_stop")
        or player_state["player"].isPlaying()
        or (bridge is not None and bridge.busy())
    ):
        return
    artist_mbids = _artist_mbids_for_item(musicbrainz_resolver, state["item"])
    artist_fanart = _artist_fanart_for_item(player_state, state["item"], artist_mbids)
    item = kodi_music_item(
        {"item": state["item"]}, audio.playback_url, xbmcgui.ListItem,
        artist_mbids_by_uri=artist_mbids, artist_fanart=artist_fanart,
        diagnostic_logger=player_state.get("debug_log"),
    )
    if item is None:
        return
    audio.set_playback_enabled(True)
    player_state["paused_stream_detached"] = False
    player_state["pause_stop_expected"] = False
    player_state["kodi_paused"] = False
    player_state["owned"] = True
    player_state["pending_info_tag"] = item
    player_state["pending_audio_recovery"] = {
        "requested_at": time.monotonic(),
        "track_identity": _item_identity_key(state["item"]),
        "reason": "resume",
    }
    _player_debug_log(
        player_state,
        "Soloist setzt fort: neuer PCM-Stream nach bestätigtem Kodi-Stopp; "
        "Startbestätigung durch onAVStarted steht aus.",
    )
    try:
        _open_soloist_stream(player_state, audio.playback_url, item, artist_mbids, artist_fanart)
    except Exception as error:
        player_state["owned"] = False
        player_state["av_ready"] = False
        player_state["pending_audio_recovery"] = None
        player_state["kodi_error_reconnect_requested_at"] = time.monotonic()
        player_state["kodi_error_state_confirmed"] = False
        player_state["kodi_error_state_request_at"] = None
        player_state["kodi_error_state_request_attempts"] = 0
        _player_debug_log(
            player_state,
            "Pausenstream konnte nicht neu geöffnet werden ({}); "
            "bestehende begrenzte Recovery fragt frischen Soloist-Status ab.".format(
                type(error).__name__
            ),
        )


def _handle_playback_event(
    event, audio, player_state, addon, musicbrainz_resolver=None, websocket=None
):
    if (
        event.get("type") == "playback_state"
        and player_state.get("kodi_error_reconnect_requested_at") is not None
        and player_state.get("kodi_error_state_request_at") is not None
    ):
        player_state["kodi_error_state_confirmed"] = True
        _player_debug_log(
            player_state,
            "Frischer Soloist-playback_state nach Kodi-Playerfehler empfangen.",
        )
    player_state["playback"] = playback_snapshot(event, player_state["playback"])
    state = player_state["playback"]
    if event.get("type") == "track_changed" and player_state.get("source_quality") is not None:
        player_state["source_quality"].on_track_changed()
    _mark_buffering_state_snapshot(event, state, player_state, time.monotonic())
    queue_bridge = player_state.get("queue_bridge")
    if queue_bridge and queue_bridge.handle_event(event):
        return
    previous_status = player_state["last_status"]
    previous_active = player_state.get("last_active")
    position = state.get("position")
    if not isinstance(position, dict):
        position = {}
    if (
        state.get("status") != previous_status
        or state.get("is_active") != previous_active
        or event.get("type") in ("track_changed", "device_changed", "auth_state")
    ):
        snapshot = getattr(websocket, "diagnostic_snapshot", None)
        socket_state = snapshot() if callable(snapshot) else "WebSocket-Telemetrie=unbekannt"
        _player_debug_log(
            player_state,
            "Soloist-Ereignis type={} status={} aktiv={} position_ms={} tempo={}; {}.".format(
                event.get("type"),
                state.get("status"),
                state.get("is_active"),
                position.get("position_ms"),
                position.get("speed"),
                socket_state,
            )
        )
    player_state["last_status"] = state.get("status")
    player_state["last_active"] = state.get("is_active")
    if state.get("status") in ("paused", "idle") or state.get("is_active") is False:
        player_state["last_blocked_track_key"] = None
        player_state["last_blocked_notification_at"] = None
    item = state.get("item") or {}
    if player_state["manual_stop"] and state.get("status") in ("playing", "buffering"):
        resumed = (
            previous_status in ("paused", "idle")
            or event.get("type") == "playback_changed"
            or (
                event.get("type") == "device_changed"
                and state.get("is_active") is True
                and previous_active is False
            )
        )
        if not resumed:
            return
        player_state["manual_stop"] = False
    if event.get("type") == "auth_state" and not event.get("logged_in"):
        _stop_owned_player(player_state)
        return

    try:
        _log_position_diagnostic(event, player_state)
    except Exception as error:
        _safe_log(
            "Player-Zeitprobe übersprungen ({})".format(type(error).__name__),
            level=xbmc.LOGDEBUG,
        )

    enabled = player_state.get("debug_logging_enabled")
    buffer_snapshot = getattr(audio, "buffer_snapshot", None)
    if (
        callable(enabled) and enabled()
        and callable(buffer_snapshot)
        and event.get("type") in (
            "position_sync", "volume_changed", "playback_changed", "track_changed"
        )
    ):
        sequence = player_state.get("audio_marker_sequence", 0) + 1
        player_state["audio_marker_sequence"] = sequence
        marker_position = position.get("position_ms")
        marker_speed = position.get("speed")
        volume = event.get("volume")
        if not isinstance(marker_position, (int, float)) or not math.isfinite(marker_position):
            marker_position = "unbekannt"
        if not isinstance(marker_speed, (int, float)) or not math.isfinite(marker_speed):
            marker_speed = "unbekannt"
        if not isinstance(volume, (int, float)) or not math.isfinite(volume):
            volume = "unbekannt"
        _player_debug_log(
            player_state,
            "Audio-Ereignismarke={} Typ={} Position={}ms Tempo={} Lautstärke={} "
            "Status={} Kodi_pausiert={}; {}".format(
                sequence, event.get("type"), marker_position,
                marker_speed, volume, state.get("status"),
                player_state.get("kodi_paused", False), buffer_snapshot(),
            ),
        )

    if state.get("status") == "paused" and player_state["owned"]:
        # Pause is an end of this live PCM response, not a time-shift point.
        # Mark the transition before closing sockets: EOF callbacks can race
        # the explicit Kodi stop and must not start error recovery.
        player_state["paused_stream_detached"] = True
        player_state["pause_stop_confirmed"] = False
        player_state["pause_stop_expected"] = True
        player_state["pause_stop_requested_at"] = time.monotonic()
        player_state["pause_stop_timeout_logged"] = False
        player_state["pending_audio_recovery"] = None
        player_state["kodi_error_reconnect_requested_at"] = None
        audio.set_playback_enabled(False)
        try:
            stop_result = _stop_owned_player(player_state)
        except Exception as error:
            stop_result = "fehlgeschlagen-{}".format(type(error).__name__)
        if stop_result in ("not_playing", "other_source", "not_owned"):
            player_state["pause_stop_confirmed"] = True
            player_state["pause_stop_expected"] = False
        _player_debug_log(
            player_state,
            "Bestätigte Soloist-Pause: TCP gesperrt, Kodi-Stopp={}; "
            "Fortsetzen öffnet einen neuen Live-Stream.".format(stop_result),
        )
        return

    if player_state.get("paused_stream_detached"):
        player = player_state["player"]
        # A foreign player still follows the existing notification/pause path.
        # An old Soloist player awaiting its stop acknowledgement must not be
        # mistaken for a foreign source or cause a pause command upstream.
        if not (
            state.get("status") in ("playing", "buffering")
            and player.isPlaying()
            and player.getPlayingFile() != player_state.get("playback_url")
        ):
            return

    # Position/volume notifications do not change metadata or transport.
    # Keep diagnostics above, but avoid synchronous Kodi GUI updates for them.
    if (
        player_state["owned"]
        and event.get("type") in ("position_sync", "volume_changed")
        and state.get("status") == previous_status
        and state.get("is_active") == previous_active
    ):
        return

    if (
        state.get("status") in ("playing", "buffering")
        and state.get("is_active")
        and state.get("item")
    ):
        if event.get("type") == "track_changed":
            player_state["last_track_changed_at"] = time.monotonic()
            _player_debug_log(
                player_state,
                "Soloist-Trackwechsel: {} status={} position_ms={} tempo={}.".format(
                    _diagnostic_track_label(state.get("item")),
                    state.get("status"),
                    position.get("position_ms"),
                    position.get("speed"),
                ),
            )
        metadata_event = (
            event
            if event.get("type") in ("playback_state", "track_changed")
            else state
        )
        artist_mbids = _artist_mbids_for_item(musicbrainz_resolver, state.get("item"))
        artist_fanart = _artist_fanart_for_item(player_state, state.get("item"), artist_mbids)
        list_item = kodi_music_item(
            metadata_event,
            audio.playback_url,
            xbmcgui.ListItem,
            artist_mbids_by_uri=artist_mbids, artist_fanart=artist_fanart,
            diagnostic_logger=player_state.get("debug_log"),
        )
        if list_item is None:
            return
        if player_state["owned"]:
            player_is_playing = player_state["player"].isPlaying()
            applied = _queue_info_tag(player_state, list_item, artist_mbids, artist_fanart)
            if event.get("type") == "track_changed":
                _player_debug_log(
                    player_state,
                    "Kodi-InfoTag {}: Track={} {}.".format(
                        "Update gesendet" if applied else "vorgemerkt",
                        _item_identity_key(state.get("item")) or "unbekannt",
                        _diagnostic_track_label(state.get("item")),
                    ),
                )
            if (
                state.get("status") == "playing"
                and player_is_playing
                and player_state.get("kodi_paused", False)
            ):
                player_state["player"].suppress_next("resume")
                player_state["kodi_paused"] = False
                player_state["player"].pause()
        elif not player_state["player"].isPlaying():
            if player_state.get("kodi_error_reconnect_requested_at") is not None:
                player_state["pending_info_tag"] = list_item
                _player_debug_log(
                    player_state,
                    "Kodi-Start nach Playerfehler wartet auf den angeforderten "
                    "frischen Soloist-Status.",
                )
            else:
                _open_soloist_stream(player_state, audio.playback_url, list_item, artist_mbids, artist_fanart)
        else:
            _safe_log("Kodi spielt bereits; bestehende Wiedergabe bleibt unberührt")
            if (
                player_state.get("kodi_error_reconnect_requested_at") is not None
                and _playback_attempted(event, state, previous_status, previous_active)
            ):
                _player_debug_log(
                    player_state,
                    "Recovery nach Kodi-Playerfehler wird nicht auf eine "
                    "laufende andere Kodi-Quelle gelegt.",
                )
            elif _playback_attempted(
                event, state, previous_status, previous_active
            ):
                track_key = _item_identity_key(item)
                last_notification_at = player_state.get(
                    "last_blocked_notification_at"
                )
                no_key_recently_notified = (
                    track_key is None
                    and last_notification_at is not None
                    and time.monotonic() - last_notification_at < 10.0
                )
                same_track_already_notified = (
                    track_key is not None
                    and track_key == player_state.get("last_blocked_track_key")
                )
                if not no_key_recently_notified and not same_track_already_notified:
                    pause_queued = bool(
                        websocket is not None and websocket.send_command("pause")
                    )
                    player_state["last_blocked_track_key"] = track_key
                    player_state["last_blocked_notification_at"] = time.monotonic()
                    notification_shown = _notify(
                        addon,
                        32054,
                        xbmcgui.NOTIFICATION_WARNING,
                        display_time=8000,
                        sound=False,
                    )
                    _player_debug_log(
                        player_state,
                        "Soloist-Start bei belegtem Kodi-Player nicht übernommen; "
                        "Pause an Soloist vorgemerkt={}, Meldung {}.".format(
                            str(pause_queued).lower(),
                            "angezeigt" if notification_shown else "deaktiviert",
                        ),
                    )
    elif (
        (state.get("status") == "idle" or state.get("is_active") is False)
        and player_state["owned"]
    ):
        _stop_owned_player(player_state)


def run_service():
    """Prepare private runtime paths, handle Kodi menu requests, and stop cleanly."""
    addon = _LiveAddon()
    monitor = _SettingsMonitor(addon.mark_stale)
    _set_info_logging(lambda: addon.getSettingBool("audio_diagnostics"))

    data_path = xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    if not xbmcvfs.exists(data_path) and not xbmcvfs.mkdirs(data_path):
        _safe_log("Add-on-Profilverzeichnis konnte nicht angelegt werden", level=xbmc.LOGERROR)
        return

    soloist_root = os.path.join(data_path, "soloist")
    source_quality = SourceQuality()
    process = SoloistProcess(
        os.path.join(soloist_root, "bin", "soloist"),
        os.path.join(soloist_root, "data"),
        os.path.join(soloist_root, "cache"),
        lambda message: _log_soloist_output(message, process, source_quality),
    )
    websocket = SoloistWebSocket(
        os.path.join(soloist_root, "data"),
        lambda message: _safe_log(message, process.api_key),
    )
    # MusicBrainz asks for "name/version (contact)" in the User-Agent.
    user_agent = "Kodi-Soloist-Native/{} (https://github.com/blauesgruen/service.soloist)".format(
        addon.getAddonInfo("version") or "0")
    musicbrainz_resolver = MusicBrainzResolver(
        os.path.join(data_path, "musicbrainz_artist_cache.json"),
        user_agent,
        lambda message: _safe_log(message, level=xbmc.LOGDEBUG),
    )
    audio = ProcessPulseRtpAudio(data_path, lambda message: _safe_log(message, process.api_key))
    window = xbmcgui.Window(WINDOW_ID)
    window.clearProperty(UPDATE_READY_PROPERTY)
    player_state = {
        "player": None,
        "owned": False,
        "av_ready": False,
        "playback_url": audio.playback_url,
        "manual_stop": False,
        "playback": {},
        "pending_command_confirmations": [],
        "last_status": None,
        "last_active": None,
        "pending_info_tag": None,
        "kodi_error_reconnect_requested_at": None,
        "kodi_error_state_confirmed": False,
        "kodi_error_state_request_at": None,
        "kodi_error_state_request_attempts": 0,
        "audio_recovery_attempts": [],
        "zero_pcm_recovery_pending": None,
        "zero_pcm_recovery_nonzero_samples": 0,
        "last_track_changed_at": None,
        "last_position_diagnostic": 0.0,
        "last_audio_flow_diagnostic": 0.0,
        "last_audio_flow_sample": None,
        "kodi_stall_samples": 0,
        "last_blocked_track_key": None,
        "last_blocked_notification_at": None,
        "connection_notice_deadline": None,
        "connection_failure_notified": False,
        "connection_was_ready": False,
        "update_request_id": None,
    }
    library_artwork = LibraryArtworkResolver(
        xbmc.executeJSONRPC, lambda message: _safe_log(message, level=xbmc.LOGDEBUG))
    player_state["library_artwork"] = library_artwork
    player_state["musicbrainz_resolver"] = musicbrainz_resolver
    fanart = FanartResolver(
        os.path.join(data_path, "fanart_artist_cache.json"),
        lambda: addon.getSetting("fanart_api_key"), user_agent,
        lambda message: _safe_log(message, level=xbmc.LOGINFO))
    player_state["fanart"] = fanart
    wikidata = WikidataPhotoResolver(
        os.path.join(data_path, "wikidata_artist_cache.json"), user_agent,
        lambda message: _safe_log(message, level=xbmc.LOGINFO))
    player_state["wikidata"] = wikidata
    artist_info = ArtistInfoResolver(
        os.path.join(data_path, "artist_info_cache.json"), user_agent,
        lambda message: _safe_log(message, level=xbmc.LOGINFO))
    player_state["artist_info"] = artist_info
    library_album_art = LibraryAlbumArtResolver(
        xbmc.executeJSONRPC, lambda message: _safe_log(message, level=xbmc.LOGINFO))
    player_state["library_album_art"] = library_album_art
    # New cache file: misses of the former title search (0.3.107-0.3.110) are dropped.
    release_groups = ArtistReleaseGroupsResolver(
        os.path.join(data_path, "musicbrainz_releasegroups_cache.json"), user_agent,
        lambda message: _safe_log(message, level=xbmc.LOGINFO))
    player_state["release_groups"] = release_groups
    player_state["process_output_diagnostics"] = process.output_diagnostics
    player_state["player"] = SoloistKodiPlayer(websocket, player_state)
    player_state["debug_logging_enabled"] = lambda: addon.getSettingBool(
        "audio_diagnostics"
    )
    player_state["debug_log"] = lambda message: _debug_log(
        addon, message, process.api_key
    )
    queue_bridge = SoloistQueueBridge(
        websocket, player_state, player_state["debug_log"],
        lambda: xbmcgui.Dialog().notification(
            addon.getLocalizedString(32000), addon.getLocalizedString(32060),
            xbmcgui.NOTIFICATION_INFO, 4000, False),
        lambda item: _artist_mbids_for_item(musicbrainz_resolver, item),
        notify_busy=lambda: _notify(addon, 32061),
        artist_fanart=lambda item, mbids: _artist_fanart_for_item(player_state, item, mbids),
        adopt_stream=lambda: _adopt_playlist_stream(audio, player_state),
        notify_unavailable=lambda: _notify(addon, 32062),
    )
    player_state["queue_bridge"] = queue_bridge
    player_state["source_quality"] = source_quality
    player_state["soloist_updater"] = SoloistUpdater(
        data_path, lambda message: _safe_log(message, process.api_key))
    _safe_log("Kodi-Service gestartet; Soloist-Autostart wartet kurz.")

    try:
        startup_deadline = time.monotonic() + STARTUP_DELAY_SECONDS
        while time.monotonic() < startup_deadline:
            if monitor.waitForAbort(min(0.25, startup_deadline - time.monotonic())):
                return
        try:
            startup_result = _start_soloist(addon, data_path, process, audio, websocket,
                                            updater=player_state["soloist_updater"])
            player_state["playback_url"] = audio.playback_url
        except Exception as error:
            startup_result = "start_failed"
            _safe_log(
                "Automatischer Soloist-Start fehlgeschlagen ({})".format(
                    type(error).__name__
                ),
                load_api_key(data_path),
                xbmc.LOGERROR,
            )
        if startup_result in ("started", "already_running"):
            player_state["connection_notice_deadline"] = (
                time.monotonic() + CONNECTION_NOTICE_TIMEOUT
            )
            _safe_log("Automatischer Soloist-Start: {}".format(startup_result))
        else:
            player_state["connection_notice_deadline"] = None
            player_state["connection_failure_notified"] = False
            _notify(addon, {
                "configuration_missing": 32042,
                "binary_missing": 32043,
                "audio_setup_failed": 32035,
                "install_failed": 32023,
                "unsupported_platform": 32063,
                "library_missing": 32064,
                "pulseaudio_missing": 32070,
                "pulseaudio_not_running": 32071,
                "pulseaudio_no_sink": 32072,
                "start_failed": 32024,
            }.get(startup_result, 32024), xbmcgui.NOTIFICATION_ERROR)
            _safe_log("Automatischer Soloist-Start nicht möglich: {}".format(startup_result))
        while not monitor.waitForAbort(queue_bridge.loop_interval()):
            for publish_name, publish in (
                    ("Zeitanzeige", lambda: _publish_time_properties(window, player_state)),
                    ("Qualität", lambda: _publish_quality_properties(
                        window, player_state, getattr(audio, "sample_bytes", 2) * 8)),
                    ("Künstlerbilder", lambda: _publish_artist_properties(window, player_state)),
                    ("CD-Art", lambda: _publish_album_properties(window, player_state)),
                    ("Bandinfo", lambda: _publish_artist_info_properties(window, player_state))):
                try:
                    publish()
                except Exception as error:
                    message = "Soloist-{} nicht aktualisiert: {}".format(
                        publish_name, _error_summary(error))
                    if message != player_state.get("publish_error_" + publish_name):
                        player_state["publish_error_" + publish_name] = message
                        _player_debug_log(player_state, message)
            try:
                queue_bridge.poll_request()
            except (RuntimeError, ValueError, TypeError, KeyError, IndexError) as error:
                _log_queue_failure(player_state, error, "Anfragefehler")
                queue_bridge.cancel("Anfragefehler", notify=True)
            try:
                audio.check_health()
            except AudioSetupError as error:
                _safe_log("Audioprozess ausgefallen: {}".format(error),
                          process.api_key, xbmc.LOGERROR)
                if player_state.get("owned"):
                    websocket.send_command("pause")
                _handle_command({"action": "stop"}, addon, data_path, process,
                                window, audio, websocket, player_state)
                xbmcgui.Dialog().notification(
                    addon.getLocalizedString(32000), addon.getLocalizedString(32059),
                    xbmcgui.NOTIFICATION_ERROR, 5000, False,
                )
                continue  # The service stays available for a deliberate restart.
            pending_recovery = player_state.get("pending_audio_recovery")
            if (
                isinstance(pending_recovery, dict)
                and time.monotonic() - pending_recovery.get("requested_at", 0.0) >= 12.0
            ):
                player_state["pending_audio_recovery"] = None
                _player_debug_log(
                    player_state,
                    "Kodi hat onAVStarted für die Wiederöffnung innerhalb von 12 s "
                    "nicht gemeldet.",
                )
                xbmcgui.Dialog().notification(
                    "Soloist",
                    "Kodi bestätigt den Streamstart nicht",
                    xbmcgui.NOTIFICATION_ERROR,
                    4000,
                    False,
                )
            exit_code = process.poll_exit()
            if exit_code is not None:
                websocket.stop()
                _stop_owned_player(player_state)
                player_state["playback"] = {}
                player_state["last_status"] = None
                player_state["paused_stream_detached"] = False
                player_state["pause_stop_expected"] = False
                player_state["pending_audio_recovery"] = None
                audio.cleanup()
                player_state["connection_notice_deadline"] = None
                last_expired = player_state.get("last_expired_restart")
                expired_again = (last_expired is not None
                                 and time.monotonic() - last_expired < EXPIRED_RESTART_PAUSE)
                if exit_code == EXPIRED_EXIT_CODE and expired_again:
                    _safe_log("Soloist erneut abgelaufen; kein weiterer Neustart.",
                              process.api_key, xbmc.LOGERROR)
                    _notify(addon, 32066, xbmcgui.NOTIFICATION_ERROR)
                elif exit_code == EXPIRED_EXIT_CODE:
                    # Spotify's 90-day limit: fetch the current build and restart.
                    player_state["last_expired_restart"] = time.monotonic()
                    _safe_log("Soloist-Build abgelaufen (Exit-Code 10); lade aktuelle Version.",
                              process.api_key, xbmc.LOGWARNING)
                    player_state["restart_after_update"] = True
                    player_state["soloist_updater"].start(force=True)
                    _notify(addon, 32065)
                else:
                    _notify(addon, 32044, xbmcgui.NOTIFICATION_ERROR)
            _service_soloist_update(addon, data_path, process, audio, websocket, player_state)
            if (process.is_running() and time.monotonic()
                    >= player_state.get("cache_trim_at", 0.0)):
                player_state["cache_trim_at"] = time.monotonic() + CACHE_TRIM_INTERVAL
                try:
                    before, freed = _trim_soloist_cache(data_path, _cache_size_mb(addon))
                    if freed:
                        _safe_log("Soloist-Cache auf Grenze gekürzt: {:.0f} MB -> {:.0f} MB.".format(
                            before / 1048576.0, (before - freed) / 1048576.0), process.api_key)
                except Exception as error:
                    _safe_log("Soloist-Cache nicht gekürzt ({}).".format(type(error).__name__),
                              level=xbmc.LOGDEBUG)
            connected = process.is_running() and websocket.is_connected()
            was_connected = player_state.get("connection_was_ready", False)
            if connected and not was_connected:
                _player_debug_log(
                    player_state, "Soloist-WebSocket-Steuerverbindung hergestellt."
                )
                _notify(addon, 32045)
                player_state["connection_failure_notified"] = False
                player_state["connection_notice_deadline"] = None
            elif was_connected and not connected and process.is_running():
                _player_debug_log(
                    player_state, "Soloist-WebSocket-Steuerverbindung getrennt."
                )
                _notify(addon, 32046, xbmcgui.NOTIFICATION_ERROR)
            player_state["connection_was_ready"] = connected
            deadline = player_state.get("connection_notice_deadline")
            if (
                process.is_running()
                and not connected
                and deadline is not None
                and time.monotonic() >= deadline
                and not player_state.get("connection_failure_notified")
            ):
                _notify(addon, 32047, xbmcgui.NOTIFICATION_ERROR)
                player_state["connection_failure_notified"] = True
            raw_command = window.getProperty(COMMAND_PROPERTY)
            if raw_command:
                window.clearProperty(COMMAND_PROPERTY)
                request_id = None
                api_key = None
                try:
                    command = json.loads(raw_command)
                    if not isinstance(command, dict):
                        raise ValueError("command must be an object")
                    request_id = command.get("request_id")
                    _handle_command(
                        command,
                        addon,
                        data_path,
                        process,
                        window,
                        audio,
                        websocket,
                        player_state,
                    )
                    if player_state.get("update_request_id"):
                        break
                except Exception as error:
                    api_key = load_api_key(data_path)
                    _safe_log(
                        "Kodi-Befehl fehlgeschlagen ({})".format(type(error).__name__),
                        api_key,
                        xbmc.LOGERROR,
                    )
                    _result(window, request_id, "command_failed")
            while True:
                event = websocket.get_event()
                if event is None:
                    break
                try:
                    if event.get("type") == "command_result":
                        command_name = event.get("command")
                        if isinstance(command_name, str):
                            _player_debug_log(
                                player_state,
                                "Soloist-WebSocket hat den Befehl {} angenommen "
                                "und dispatcht; Zustandswechsel ist damit noch "
                                "nicht bestätigt.".format(command_name),
                            )
                            if not queue_bridge.accept_result(command_name):
                                _record_command_acceptance(event, player_state)
                        continue
                    if event.get("type") == "error":
                        error_detail = event.get("message")
                        if isinstance(error_detail, str):
                            error_detail = "".join(
                                char if char.isprintable() else " "
                                for char in error_detail
                            )
                            error_detail = " ".join(error_detail.split())[:180]
                        else:
                            error_detail = ""
                        _player_debug_log(
                            player_state,
                            "Soloist-WebSocket hat eine Fehlerantwort gesendet; "
                            "der Befehl ist nicht bestätigt.{}".format(
                                " Grund={}".format(error_detail)
                                if error_detail
                                else ""
                            ),
                        )
                        continue
                    _handle_playback_event(
                        event,
                        audio,
                        player_state,
                        addon,
                        musicbrainz_resolver,
                        websocket,
                    )
                    _confirm_playback_command(event, player_state)
                except Exception as error:
                    _safe_log(
                        "Soloist-Ereignis ignoriert ({})".format(type(error).__name__),
                        level=xbmc.LOGERROR,
                    )
            try:
                queue_bridge.poll_request()
            except (RuntimeError, ValueError, TypeError, KeyError, IndexError) as error:
                _log_queue_failure(player_state, error, "Prüfungsfehler")
                queue_bridge.cancel("Queue-Prüfung fehlgeschlagen", notify=True)
            _expire_playback_command_confirmations(player_state)
            try:
                if not queue_bridge.busy():
                    _resume_detached_stream(audio, player_state, musicbrainz_resolver)
                    _reattach_after_kodi_error(
                        audio, player_state, websocket, musicbrainz_resolver
                    )
            except Exception as error:
                player_state["kodi_error_reconnect_requested_at"] = None
                player_state["owned"] = False
                player_state["av_ready"] = False
                _safe_log(
                    "Kodi-Wiederanbindung nach Playerfehler fehlgeschlagen ({})".format(
                        type(error).__name__
                    ),
                    level=xbmc.LOGERROR,
                )
            while not queue_bridge.busy():
                result = musicbrainz_resolver.get_result()
                if result is None:
                    break
                try:
                    _apply_musicbrainz_result(
                        result,
                        musicbrainz_resolver,
                        audio,
                        player_state,
                    )
                except Exception as error:
                    _safe_log(
                        "MusicBrainz-Ergebnis ignoriert ({})".format(
                            type(error).__name__
                        ),
                        level=xbmc.LOGERROR,
                    )
            try:
                queue_bridge.sync()
            except PlaylistMoved as error:
                # Kodi moved during our edit (e.g. Next): transient, try again.
                queue_bridge.mutation = None
                queue_bridge.dirty = True
                queue_bridge.log("Native Queue: Bearbeitung übersprungen, Kodi-Playlist "
                                 "bewegt sich ({}).".format(_error_summary(error)))
            except Exception as error:
                queue_bridge.disable("Kodi-Playlistfehler {}".format(_error_summary(error)))
            try:
                _refresh_library_artwork(audio, player_state, musicbrainz_resolver)
                _flush_pending_info_tag(player_state)
                _log_audio_flow_diagnostic(audio, player_state, websocket)
            except Exception as error:
                _player_debug_log(
                    player_state,
                    "Audioflussprobe übersprungen ({}).".format(
                        type(error).__name__
                    ),
                )
            process.forward_output()  # Independent of audio/GUI diagnostics failing.
    finally:
        queue_bridge.close()
        key = player_state.pop("stream_request_key", None)
        if key:
            window.clearProperty(key)
            window.clearProperty(key + ".ready")
        shutdown_api_key = process.api_key
        update_request_id = player_state.get("update_request_id")
        # Kodi stopping the service (exit, disable, update) allows only 5 s.
        audio.fast_shutdown = not update_request_id
        _safe_log("Kodi-Shutdown: PCM-Verbindung wird vor dem Playerstopp getrennt.", shutdown_api_key)
        tcp_clients_closed = _shutdown_step(
            "Kodi-PCM-Verbindungen schließen",
            audio.close_tcp_clients,
            shutdown_api_key,
        )
        player_stopped = _shutdown_step(
            "Kodi-Player stoppen",
            lambda: (
                _stop_owned_player_and_wait(player_state)
                if update_request_id
                else _release_owned_player_async(player_state)
            ),
            shutdown_api_key,
        )
        soloist_stopped = _shutdown_step(
            "Soloist-Prozess beenden",
            lambda: process.stop(timeout=5.0 if update_request_id else 0.5),
            shutdown_api_key,
        )
        audio_cleaned = _shutdown_step("Audio-Ressourcen bereinigen", audio.cleanup, shutdown_api_key)
        websocket_stopped = _shutdown_step(
            "WebSocket beenden",
            lambda: websocket.stop(timeout=3.0 if update_request_id else 0.25),
            shutdown_api_key,
        )
        resolver_closed = _shutdown_step(
            "MusicBrainz-Resolver schließen",
            musicbrainz_resolver.close,
            shutdown_api_key,
        )
        artwork_closed = _shutdown_step(
            "Kodi-Künstlerbilder-Abfrage schließen", library_artwork.close, shutdown_api_key)
        _shutdown_step("fanart.tv-Abfrage schließen", fanart.close, shutdown_api_key)
        _shutdown_step("Wikidata-Abfrage schließen", wikidata.close, shutdown_api_key)
        _shutdown_step("Bandinfo-Abfrage schließen", artist_info.close, shutdown_api_key)
        _shutdown_step("Album-Abfragen schließen",
                       lambda: (library_album_art.close(), release_groups.close()),
                       shutdown_api_key)
        if update_request_id:
            if all((tcp_clients_closed, player_stopped, soloist_stopped, audio_cleaned,
                    websocket_stopped, resolver_closed, artwork_closed)):
                window.setProperty(UPDATE_READY_PROPERTY, update_request_id)
                _safe_log("Kodi-Updatevorbereitung abgeschlossen; Wiedergabe beendet.", shutdown_api_key)
            else:
                _safe_log(
                    "Kodi-Updatevorbereitung fehlgeschlagen; Update nicht starten.",
                    shutdown_api_key,
                    xbmc.LOGERROR,
                )
        for name in (TIME_PROPERTY_NAMES + QUALITY_PROPERTY_NAMES + ARTIST_PROPERTY_NAMES
                     + ALBUM_PROPERTY_NAMES + INFO_PROPERTY_NAMES
                     + tuple("ArtistImage{}".format(n + 1) for n in range(MAX_ARTIST_PHOTOS))
                     + ("ArtistImageCount", "ArtistImagesRev")):
            window.clearProperty(TIME_PROPERTY_PREFIX + name)
        _safe_log("Kodi-Shutdown erkannt")


if __name__ == "__main__":
    run_service()
