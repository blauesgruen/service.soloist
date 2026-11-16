"""Kodi service entry point and owner of the Soloist child process."""

import json
import math
import os
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from credentials import load_api_key
from audio import AudioSetupError
from audio import PulseRtpAudio
from runtime import install_soloist
from runtime import SoloistRuntimeError
from audio import kodi_music_item
from audio import playback_snapshot
from audio import creator_artists
from musicbrainz import MusicBrainzResolver
from soloist_process import SoloistProcess
from soloist_websocket import SoloistWebSocket


ADDON_ID = "service.soloist.native"
COMMAND_PROPERTY = "service.soloist.native.command"
RESULT_PROPERTY = "service.soloist.native.result"
WINDOW_ID = 10000
POSITION_DIAGNOSTIC_INTERVAL = 15.0
STARTUP_DELAY_SECONDS = 5.0
CONNECTION_NOTICE_TIMEOUT = 15.0


def _safe_log(message, api_key=None, level=xbmc.LOGINFO):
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


def _notify(addon, message_id, icon=xbmcgui.NOTIFICATION_INFO):
    if addon.getSettingBool("show_startup_notification"):
        xbmcgui.Dialog().notification(
            addon.getLocalizedString(32000), addon.getLocalizedString(message_id), icon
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


def _log_position_diagnostic(event, player_state):
    """Log a rate-limited, read-only comparison of Soloist and Kodi clocks."""
    if event.get("type") != "position_sync" or not player_state.get("owned"):
        return
    now = time.monotonic()
    if (
        now - player_state.get("last_position_diagnostic", 0.0)
        < POSITION_DIAGNOSTIC_INTERVAL
    ):
        return
    player = player_state["player"]
    if not player.isPlaying():
        return
    player_state["last_position_diagnostic"] = now
    position = event.get("position")
    if not isinstance(position, dict):
        position = {}
    anchor_ms = position.get("position_ms")
    timestamp_ms = position.get("timestamp_ms")
    soloist_speed = position.get("speed")
    estimated_position_ms = anchor_ms
    if (
        isinstance(anchor_ms, (int, float))
        and isinstance(timestamp_ms, (int, float))
        and isinstance(soloist_speed, (int, float))
        and math.isfinite(anchor_ms)
        and math.isfinite(timestamp_ms)
        and math.isfinite(soloist_speed)
    ):
        elapsed_ms = max(0.0, time.time() * 1000.0 - timestamp_ms)
        estimated_position_ms = int(anchor_ms + elapsed_ms * soloist_speed)
    try:
        kodi_time = player.getTime()
        kodi_total = player.getTotalTime()
        can_seek = _player_can_seek()
        _safe_log(
            "Player-Zeitprobe: Soloist-Anker={} ms, geschätzt={} ms (Tempo {}), "
            "Kodi={:.3f}/{:.3f} s, Kodi-suchbar={}".format(
                anchor_ms,
                estimated_position_ms,
                soloist_speed,
                kodi_time,
                kodi_total,
                "unbekannt" if can_seek is None else str(can_seek).lower(),
            ),
            level=xbmc.LOGDEBUG,
        )
    except Exception as error:
        _safe_log(
            "Player-Zeitprobe fehlgeschlagen ({})".format(type(error).__name__),
            level=xbmc.LOGDEBUG,
        )


class SoloistKodiPlayer(xbmc.Player):
    def __init__(self, websocket, player_state):
        super().__init__()
        self.websocket = websocket
        self.player_state = player_state
        self.suppressed_callbacks = set()

    def suppress_next(self, callback_name):
        self.suppressed_callbacks.add(callback_name)

    def onAVStarted(self):
        pending_info_tag = self.player_state.pop("pending_info_tag", None)
        if self.player_state["owned"] and pending_info_tag is not None:
            self.updateInfoTag(pending_info_tag)

    def _user_action(self, callback_name, command, **fields):
        if callback_name in self.suppressed_callbacks:
            self.suppressed_callbacks.discard(callback_name)
            return False
        if self.player_state["owned"]:
            self.websocket.send_command(command, **fields)
            return True
        return False

    def onPlayBackPaused(self):
        self._user_action("pause", "pause")

    def onPlayBackResumed(self):
        self._user_action("resume", "play")

    def onPlayBackStopped(self):
        if "stop" in self.suppressed_callbacks:
            self.suppressed_callbacks.discard("stop")
            return
        if self._user_action("stop", "pause"):
            self.player_state["manual_stop"] = True
        self.player_state["owned"] = False

    def onPlayBackSeek(self, time, seek_offset):
        if self.player_state["owned"]:
            self.websocket.send_command("seek", position_ms=max(0, int(time * 1000)))


def _stop_owned_player(player_state):
    if player_state["owned"]:
        player_state["owned"] = False
        player_state["pending_info_tag"] = None
        player_state["player"].suppress_next("stop")
        player_state["player"].stop()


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


def _start_soloist(addon, data_path, process, audio, websocket, allow_download=False):
    """Start Soloist without reporting success before the process exists."""
    api_key = load_api_key(data_path)
    device_name = addon.getSetting("device_name").strip()
    if not api_key or not device_name:
        return "configuration_missing"

    binary_path = os.path.join(data_path, "soloist", "bin", "soloist")
    if not os.path.isfile(binary_path):
        if not allow_download:
            return "binary_missing"
        try:
            binary_path, version = install_soloist(data_path)
            _safe_log("Spotify Soloist installiert: {}".format(version), api_key)
        except SoloistRuntimeError as error:
            _safe_log(
                "Soloist-Installation fehlgeschlagen: {}".format(error),
                api_key,
                xbmc.LOGERROR,
            )
            return "install_failed"
        process.binary_path = binary_path

    if process.is_running():
        return "already_running"

    try:
        audio.setup()
    except AudioSetupError as error:
        _safe_log(
            "PulseAudio-RTP konnte nicht eingerichtet werden: {}".format(error),
            api_key,
            xbmc.LOGERROR,
        )
        return "audio_setup_failed"

    try:
        code = process.start(device_name, api_key, audio_sink=audio.sink_name)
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


def _handle_command(command, addon, data_path, process, window, audio, websocket, player_state):
    request_id = command.get("request_id")
    action = command.get("action")
    if action == "stop":
        code = process.stop()
        websocket.stop()
        _stop_owned_player(player_state)
        player_state["playback"] = {}
        player_state["last_status"] = None
        player_state["manual_stop"] = False
        audio.cleanup()
        player_state["connection_notice_deadline"] = None
        player_state["connection_failure_notified"] = False
        player_state["connection_was_ready"] = False
        _result(window, request_id, code)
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
    )
    if code in ("started", "already_running"):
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
    list_item = kodi_music_item(
        {"item": item},
        audio.sdp_path,
        xbmcgui.ListItem,
        artist_mbids_by_uri=artist_mbids,
    )
    if list_item is None:
        return
    player = player_state["player"]
    if player.isPlaying():
        player.updateInfoTag(list_item)
        player_state["pending_info_tag"] = None
    else:
        player_state["pending_info_tag"] = list_item


def _handle_playback_event(event, audio, player_state, musicbrainz_resolver=None):
    player_state["playback"] = playback_snapshot(event, player_state["playback"])
    state = player_state["playback"]
    previous_status = player_state["last_status"]
    previous_active = player_state.get("last_active")
    player_state["last_status"] = state.get("status")
    player_state["last_active"] = state.get("is_active")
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

    if (
        state.get("status") in ("playing", "buffering")
        and state.get("is_active")
        and state.get("item")
    ):
        metadata_event = (
            event
            if event.get("type") in ("playback_state", "track_changed")
            else state
        )
        artist_mbids = _artist_mbids_for_item(musicbrainz_resolver, state.get("item"))
        list_item = kodi_music_item(
            metadata_event,
            audio.sdp_path,
            xbmcgui.ListItem,
            artist_mbids_by_uri=artist_mbids,
        )
        if list_item is None:
            return
        if player_state["owned"]:
            player_is_playing = player_state["player"].isPlaying()
            if player_is_playing:
                player_state["player"].updateInfoTag(list_item)
                player_state["pending_info_tag"] = None
            else:
                player_state["pending_info_tag"] = list_item
            if previous_status == "paused" and not player_state["player"].isPlaying():
                player_state["player"].suppress_next("resume")
                player_state["player"].pause()
        elif not player_state["player"].isPlaying():
            player_state["player"].play(audio.sdp_path, list_item)
            player_state["owned"] = True
        else:
            _safe_log("Kodi spielt bereits; bestehende Wiedergabe bleibt unberührt")
    elif state.get("status") == "paused" and player_state["owned"]:
        if previous_status != "paused" and player_state["player"].isPlaying():
            player_state["player"].suppress_next("pause")
            player_state["player"].pause()
    elif (
        (state.get("status") == "idle" or state.get("is_active") is False)
        and player_state["owned"]
    ):
        _stop_owned_player(player_state)


def run_service():
    """Prepare private runtime paths, handle Kodi menu requests, and stop cleanly."""
    addon = xbmcaddon.Addon()
    monitor = xbmc.Monitor()

    data_path = xbmcvfs.translatePath(addon.getAddonInfo("profile"))
    if not xbmcvfs.exists(data_path) and not xbmcvfs.mkdirs(data_path):
        _safe_log("Add-on-Profilverzeichnis konnte nicht angelegt werden", level=xbmc.LOGERROR)
        return

    soloist_root = os.path.join(data_path, "soloist")
    process = SoloistProcess(
        os.path.join(soloist_root, "bin", "soloist"),
        os.path.join(soloist_root, "data"),
        os.path.join(soloist_root, "cache"),
        lambda message: _safe_log(message, process.api_key),
    )
    websocket = SoloistWebSocket(
        os.path.join(soloist_root, "data"),
        lambda message: _safe_log(message, process.api_key),
    )
    musicbrainz_resolver = MusicBrainzResolver(
        os.path.join(data_path, "musicbrainz_artist_cache.json"),
        "Kodi-Soloist-Native/0.3.10 (https://github.com/blauesgruen/service.soloist)",
        lambda message: _safe_log(message, level=xbmc.LOGDEBUG),
    )
    audio = PulseRtpAudio(data_path, lambda message: _safe_log(message, process.api_key))
    window = xbmcgui.Window(WINDOW_ID)
    player_state = {
        "player": None,
        "owned": False,
        "manual_stop": False,
        "playback": {},
        "last_status": None,
        "last_active": None,
        "pending_info_tag": None,
        "last_position_diagnostic": 0.0,
        "connection_notice_deadline": None,
        "connection_failure_notified": False,
        "connection_was_ready": False,
    }
    player_state["player"] = SoloistKodiPlayer(websocket, player_state)
    _safe_log("Kodi-Service gestartet; Soloist-Autostart wartet kurz.")

    try:
        startup_deadline = time.monotonic() + STARTUP_DELAY_SECONDS
        while time.monotonic() < startup_deadline:
            if monitor.waitForAbort(min(0.25, startup_deadline - time.monotonic())):
                return
        try:
            startup_result = _start_soloist(addon, data_path, process, audio, websocket)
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
                "start_failed": 32024,
            }.get(startup_result, 32024), xbmcgui.NOTIFICATION_ERROR)
            _safe_log("Automatischer Soloist-Start nicht möglich: {}".format(startup_result))
        while not monitor.waitForAbort(0.25):
            exit_code = process.poll_exit()
            if exit_code is not None:
                websocket.stop()
                _stop_owned_player(player_state)
                player_state["playback"] = {}
                player_state["last_status"] = None
                audio.cleanup()
                player_state["connection_notice_deadline"] = None
                _notify(addon, 32044, xbmcgui.NOTIFICATION_ERROR)
            connected = process.is_running() and websocket.is_connected()
            was_connected = player_state.get("connection_was_ready", False)
            if connected and not was_connected:
                _notify(addon, 32045)
                player_state["connection_failure_notified"] = False
                player_state["connection_notice_deadline"] = None
            elif was_connected and not connected and process.is_running():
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
                    _handle_playback_event(
                        event,
                        audio,
                        player_state,
                        musicbrainz_resolver,
                    )
                except Exception as error:
                    _safe_log(
                        "Soloist-Ereignis ignoriert ({})".format(type(error).__name__),
                        level=xbmc.LOGERROR,
                    )
            while True:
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
    finally:
        musicbrainz_resolver.close()
        websocket.stop()
        _stop_owned_player(player_state)
        process.stop()
        audio.cleanup()
        _safe_log("Kodi-Shutdown erkannt")


if __name__ == "__main__":
    run_service()
