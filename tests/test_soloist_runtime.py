"""Runtime download, credential storage, and process-ownership tests."""

import io
import collections
import json
import os
import stat
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import socket
import struct
from urllib.parse import urlsplit
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "stubs"))
sys.path.insert(0, str(ROOT / "service.soloist.native"))

from credentials import delete_api_key, key_path, load_api_key, save_api_key
from audio import (
    AudioSetupError, PulseRtpAudio, MATROSKA_HEADER, TCP_BYTES_PER_SECOND,
    TCP_QUEUE_LIMIT, TCP_SILENCE_CHUNK,
    kodi_music_item, playback_snapshot,
)
from runtime import (
    SoloistRuntimeError,
    _extract_binary,
    _validate_aarch64_elf,
    install_soloist,
)
from soloist_process import SoloistProcess
from soloist_websocket import SoloistWebSocket
from service import (
    SoloistKodiPlayer,
    _control_request,
    _confirm_playback_command,
    _expire_playback_command_confirmations,
    _handle_playback_event,
    _item_identity_key,
    _log_audio_flow_diagnostic,
    _player_can_seek,
    _observe_player_call,
    _estimated_soloist_position_ms,
    _record_command_acceptance,
    _resume_detached_stream,
    _open_soloist_stream,
    _queue_info_tag,
    _flush_pending_info_tag,
)
import xbmc
import xbmcgui


def make_elf(machine=183, elf_class=2):
    header = bytearray(64)
    header[:4] = b"\x7fELF"
    header[4] = elf_class
    header[5] = 1
    header[18:20] = machine.to_bytes(2, "little")
    return bytes(header) + b"binary-payload"


def make_archive(binary=None, extra_name=None):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        if extra_name:
            extra = tarfile.TarInfo(extra_name)
            extra.size = 1
            archive.addfile(extra, io.BytesIO(b"x"))
        data = binary or make_elf()
        member = tarfile.TarInfo("soloist")
        member.mode = 0o755
        member.size = len(data)
        archive.addfile(member, io.BytesIO(data))
        changelog = tarfile.TarInfo("CHANGELOG.md")
        changelog.size = 1
        archive.addfile(changelog, io.BytesIO(b"x"))
    return buffer.getvalue()


class FakeResponse(io.BytesIO):
    def geturl(self):
        return "https://soloist-builds.spotifycdn.com/soloist_release_arm64.tar.gz"


class CredentialTests(unittest.TestCase):
    def test_key_is_private_atomic_file_and_can_be_deleted(self):
        with tempfile.TemporaryDirectory() as data_dir:
            save_api_key(data_dir, "test-secret")
            path = key_path(data_dir)
            self.assertEqual("test-secret", load_api_key(data_dir))
            self.assertEqual(0o600, stat.S_IMODE(os.stat(path).st_mode))
            self.assertTrue(delete_api_key(data_dir))
            self.assertIsNone(load_api_key(data_dir))
            self.assertFalse(delete_api_key(data_dir))

    def test_empty_or_multiline_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as data_dir:
            for value in ("", "  ", "key\nother"):
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        save_api_key(data_dir, value)


class RuntimeInstallTests(unittest.TestCase):
    def test_install_validates_architecture_and_replaces_atomically(self):
        archive_bytes = make_archive()

        def opener(request, timeout, context):
            self.assertEqual(
                "https://soloist-builds.spotifycdn.com/soloist_release_arm64.tar.gz",
                request.full_url,
            )
            self.assertGreater(timeout, 0)
            self.assertTrue(context.check_hostname)
            return FakeResponse(archive_bytes)

        def runner(arguments, **kwargs):
            self.assertEqual("--version", arguments[-1])
            return SimpleNamespace(returncode=0, stdout="soloist 1.2.3 (linux/aarch64)")

        with tempfile.TemporaryDirectory() as data_dir:
            binary_path, version = install_soloist(data_dir, opener=opener, runner=runner,
                                                   platform="arm64")
            self.assertTrue(os.path.isfile(binary_path))
            self.assertTrue(os.access(binary_path, os.X_OK))
            self.assertIn("linux/aarch64", version)
            _validate_aarch64_elf(binary_path)

    def test_invalid_download_does_not_replace_existing_binary(self):
        with tempfile.TemporaryDirectory() as data_dir:
            binary_path = os.path.join(data_dir, "soloist", "bin", "soloist")
            os.makedirs(os.path.dirname(binary_path))
            with open(binary_path, "wb") as installed:
                installed.write(b"previous-good-binary")

            with self.assertRaises(SoloistRuntimeError):
                install_soloist(
                    data_dir,
                    opener=lambda *args, **kwargs: FakeResponse(b"not a tar archive"),
                    platform="arm64",
                )

            with open(binary_path, "rb") as installed:
                self.assertEqual(b"previous-good-binary", installed.read())

    def test_archive_path_traversal_and_wrong_architecture_are_rejected(self):
        with tempfile.TemporaryDirectory() as data_dir:
            archive_path = os.path.join(data_dir, "bad.tar.gz")
            candidate_path = os.path.join(data_dir, "candidate")
            with open(archive_path, "wb") as archive_file:
                archive_file.write(make_archive(extra_name="../escape"))
            with self.assertRaises(SoloistRuntimeError):
                _extract_binary(archive_path, candidate_path)

            with open(candidate_path, "wb") as candidate:
                candidate.write(make_elf(machine=62))
            with self.assertRaises(SoloistRuntimeError):
                _validate_aarch64_elf(candidate_path)


class FakeProcess:
    def __init__(self):
        self.stdout = io.StringIO(
            "ERROR: secret leaked secret\n"
            "I Timeline attacher paused due to sink paused and empty timeline\n"
            "I unrelated verbose detail\n"
        )
        self.return_code = None
        self.terminated = False

    def poll(self):
        return self.return_code

    def terminate(self):
        self.terminated = True
        self.return_code = -15

    def wait(self, timeout=None):
        return self.return_code

    def kill(self):
        self.return_code = -9


class ProcessOwnershipTests(unittest.TestCase):
    def test_process_is_started_once_logs_redact_key_and_only_owned_child_stops(self):
        with tempfile.TemporaryDirectory() as data_dir:
            binary_path = os.path.join(data_dir, "soloist")
            with open(binary_path, "wb") as binary:
                binary.write(b"binary")
            os.chmod(binary_path, 0o700)

            started = []
            messages = []
            child = FakeProcess()

            def popen_factory(arguments, **kwargs):
                started.append((arguments, kwargs))
                return child

            manager = SoloistProcess(
                binary_path,
                os.path.join(data_dir, "data"),
                os.path.join(data_dir, "cache"),
                messages.append,
                popen_factory=popen_factory,
            )
            audio_sink = "soloist_native_test"
            self.assertEqual(
                "started",
                manager.start(
                    "Kodi Soloist", "secret", audio_sink=audio_sink
                ),
            )
            self.assertEqual(
                "already_running",
                manager.start("Kodi Soloist", "secret", audio_sink=audio_sink),
            )
            self.assertEqual(1, len(started))
            self.assertIn("127.0.0.1:0", started[0][0])
            self.assertIn("--verbose", started[0][0])
            self.assertEqual(audio_sink, started[0][1]["env"]["PULSE_SINK"])
            self.assertEqual("utf-8", started[0][1]["encoding"])
            self.assertEqual("replace", started[0][1]["errors"])
            manager.output_thread.join(timeout=1)
            self.assertFalse(manager.output_thread.is_alive())
            manager.forward_output()
            self.assertEqual("stopped:-15", manager.stop())
            self.assertTrue(child.terminated)
            self.assertTrue(all("secret" not in message for message in messages))
            self.assertTrue(
                any("sink paused and empty timeline" in message for message in messages)
            )
            self.assertFalse(
                any("unrelated verbose detail" in message for message in messages)
            )


class WebSocketAndKodiMetadataTests(unittest.TestCase):
    def setUp(self):
        xbmc.jsonrpc_calls.clear()

    def test_stream_open_selects_videoplayer_without_claiming_av_started(self):
        item = xbmcgui.ListItem()
        state = {"owned": False, "playback": {}}
        url = "tcp://127.0.0.1:40000?timeout=5000000"
        _open_soloist_stream(state, url, item)
        self.assertEqual(1, len(xbmc.jsonrpc_calls))
        call = xbmc.jsonrpc_calls[0]
        self.assertEqual("Player.Open", call["method"])
        self.assertEqual({"playername": "VideoPlayer", "resume": False},
                         call["params"]["options"])
        self.assertTrue(call["params"]["item"]["file"].startswith(
            "plugin://service.soloist.native/?request="))
        request = json.loads(xbmcgui.window_properties[state["stream_request_key"]])
        self.assertEqual(url, request["url"])
        self.assertTrue(state["owned"])
        self.assertIs(item, state["pending_info_tag"])
        self.assertEqual("start", state["pending_audio_recovery"]["reason"])

    def test_rejected_player_open_does_not_leave_a_fake_owned_stream(self):
        state = {"owned": False, "playback": {}}
        with patch("service.xbmc.executeJSONRPC", return_value=(
            '{"jsonrpc":"2.0","error":{"code":-32602,"message":"Invalid params"},"id":1}'
        )):
            with self.assertRaises(RuntimeError):
                _open_soloist_stream(
                    state, "tcp://127.0.0.1:40000?timeout=5000000", object()
                )
        self.assertFalse(state["owned"])
        self.assertIsNone(state["pending_info_tag"])
        self.assertIsNone(state["pending_audio_recovery"])

    def test_metadata_pending_from_rpc_open_is_applied_on_confirmed_audio_start(self):
        class FakeWebSocket:
            def send_command(self, command, **fields):
                return True

        class FakePlayer(SoloistKodiPlayer):
            def getPlayingFile(self):
                return "tcp://127.0.0.1:40000?timeout=5000000"

        state = {"owned": False, "playback": {},
                 "playback_url": "tcp://127.0.0.1:40000?timeout=5000000"}
        player = FakePlayer(FakeWebSocket(), state)
        state["player"] = player
        item = xbmcgui.ListItem()
        _open_soloist_stream(state, state["playback_url"], item)
        self.assertEqual([], player.updated)
        player.playing = True
        player.onAVStarted()
        self.assertEqual([item], player.updated)
        self.assertIsNone(state["pending_audio_recovery"])

    def test_early_playing_keeps_latest_metadata_until_confirmed_av_start(self):
        source = "tcp://127.0.0.1:40000?timeout=5000000"
        state = {"owned": False, "playback": {}, "playback_url": source}
        player = SoloistKodiPlayer(SimpleNamespace(), state)
        player.playing = True
        player.getPlayingFile = lambda: source
        state["player"] = player
        _open_soloist_stream(state, source, object())
        latest = xbmcgui.ListItem()
        _queue_info_tag(state, latest)
        _flush_pending_info_tag(state)
        self.assertEqual([], player.updated)
        self.assertIs(latest, state["pending_info_tag"])
        player.onAVStarted()
        self.assertEqual([latest], player.updated)
        self.assertTrue(state["av_ready"])
        self.assertIsNone(state["pending_info_tag"])

    def test_metadata_retries_are_bounded_and_never_update_a_foreign_source(self):
        source = "tcp://127.0.0.1:40000?timeout=5000000"
        update = SimpleNamespace(calls=0)

        def reject(item):
            update.calls += 1
            raise RuntimeError("Player not ready")

        player = SimpleNamespace(isPlaying=lambda: True,
                                 getPlayingFile=lambda: source, updateInfoTag=reject)
        item = xbmcgui.ListItem()
        state = {"owned": True, "av_ready": True, "player": player,
                 "playback_url": source}
        with patch("service.time.monotonic", return_value=10):
            _queue_info_tag(state, item)
            _flush_pending_info_tag(state)
        self.assertEqual(1, update.calls)
        with patch("service.time.monotonic", return_value=12):
            _flush_pending_info_tag(state)
        with patch("service.time.monotonic", return_value=14):
            _flush_pending_info_tag(state)
        with patch("service.time.monotonic", return_value=16):
            _flush_pending_info_tag(state)
        self.assertEqual(3, update.calls)
        self.assertIs(item, state["pending_info_tag"])
        player.getPlayingFile = lambda: "pvr://radio/other"
        _queue_info_tag(state, xbmcgui.ListItem())
        self.assertEqual(3, update.calls)

    def test_repeated_identical_metadata_does_not_reset_failed_retry_budget(self):
        source = "tcp://127.0.0.1:40000?timeout=5000000"
        def reject(item):
            raise RuntimeError("Player not ready")

        player = SimpleNamespace(isPlaying=lambda: True, getPlayingFile=lambda: source,
                                 updateInfoTag=reject)
        state = {"owned": True, "av_ready": True, "player": player,
                 "playback_url": source, "playback": {"item": {"uri": "one"}}}
        with patch("service.time.monotonic", return_value=10):
            _queue_info_tag(state, xbmcgui.ListItem())
            for _ in range(5):
                _queue_info_tag(state, xbmcgui.ListItem())
        self.assertEqual(1, state["info_tag_attempts"])
        self.assertEqual(11, state["info_tag_retry_at"])

    def test_plugin_metadata_updates_match_original_item_and_keep_audio_source(self):
        source = "tcp://127.0.0.1:40000?timeout=5000000"
        original = "plugin://service.soloist.native/?request=" + "a" * 32
        displayed = []

        def apply_like_kodi(item):
            if item.path == original:
                displayed.append(item.music_info_tag.values["title"])

        player = SimpleNamespace(isPlaying=lambda: True, getPlayingFile=lambda: source,
                                 updateInfoTag=apply_like_kodi)
        state = {"owned": True, "av_ready": True, "player": player,
                 "playback_url": source, "metadata_item_path": original,
                 "playback": {"item": {"uri": "spotify:track:new"}}}
        item = xbmcgui.ListItem(path=source)
        item.getMusicInfoTag().setTitle("New")
        _queue_info_tag(state, item)
        self.assertEqual(["New"], displayed)
        self.assertEqual(source, player.getPlayingFile())
        self.assertEqual(source, state["playback_url"])
        self.assertIsNone(state["pending_info_tag"])

    def test_metadata_path_is_not_changed_when_a_foreign_source_is_playing(self):
        source = "tcp://127.0.0.1:40000?timeout=5000000"
        updates = []
        player = SimpleNamespace(isPlaying=lambda: True,
                                 getPlayingFile=lambda: "pvr://radio/other",
                                 updateInfoTag=updates.append)
        state = {"owned": True, "av_ready": True, "player": player,
                 "playback_url": source, "metadata_item_path": "plugin://service.soloist.native/"}
        item = xbmcgui.ListItem(path=source)
        _queue_info_tag(state, item)
        self.assertEqual([], updates)
        self.assertEqual(source, item.path)
        self.assertIs(item, state["pending_info_tag"])

    def test_display_probe_batches_labels_and_does_not_log_artwork_urls(self):
        calls = []
        logs = []
        source = "tcp://127.0.0.1:40000?timeout=5000000"
        artwork = "/private/image.jpg?token=not-for-log"

        def rpc(raw):
            request = json.loads(raw)
            calls.append(request)
            self.assertEqual("XBMC.GetInfoLabels", request["method"])
            labels = request["params"]["labels"]
            return json.dumps({"result": dict(zip(labels, ["Title", "Artist", "", artwork, "02:05", "02:05", "03:00", "144"]))})

        snapshot = {"connections": 1, "packet_age_ms": 0, "nonzero_pcm_age_ms": 0,
                    "nonzero_packets": 1, "zero_packets": 0, "zero_pcm_run_ms": 0,
                    "sent_bytes": 100, "dropped_bytes": 0}
        audio = SimpleNamespace(diagnostic_snapshot=lambda: "audio",
                                recovery_snapshot=lambda: snapshot)
        websocket = SimpleNamespace(diagnostic_snapshot=lambda: "socket")
        state = {"owned": True, "av_ready": True, "playback_url": source,
                 "player": SimpleNamespace(isPlaying=lambda: True, getPlayingFile=lambda: source,
                                           getTime=lambda: 1.0),
                 "playback": {"status": "playing", "is_active": True},
                 "debug_logging_enabled": lambda: True, "debug_log": logs.append,
                 "process_output_diagnostics": lambda: "SDK-Ausgabe: reader_alive=False error=ReaderFailure"}
        with patch("service.xbmc.executeJSONRPC", side_effect=rpc), patch(
            "service.xbmc.getInfoLabel", side_effect=AssertionError("Use the batch API"), create=True
        ):
            _log_audio_flow_diagnostic(audio, state, websocket)
        self.assertEqual(1, len(calls))
        self.assertEqual(8, len(calls[0]["params"]["labels"]))
        self.assertEqual(["MusicPlayer.Duration", "Player.Duration", "Player.Time", "Player.Progress"],
                         calls[0]["params"]["labels"][4:])
        self.assertTrue(any("Musikdauer=02:05 Playerdauer=02:05 Playerzeit=03:00 Fortschritt=144"
                            in line for line in logs))
        self.assertTrue(any("ArtistSlideshow_Bild_vorhanden=True" in line for line in logs))
        self.assertTrue(any("SDK-Ausgabe: reader_alive=False error=ReaderFailure" in line
                            for line in logs))
        self.assertFalse(any(artwork in line for line in logs))

    def test_command_acceptance_is_not_mistaken_for_playback_confirmation(self):
        logs = []
        state = {
            "playback": {"status": "playing", "is_active": True},
            "pending_command_confirmations": [],
            "debug_log": logs.append,
        }
        _record_command_acceptance({"command": "pause"}, state)
        self.assertEqual(1, len(state["pending_command_confirmations"]))

        state["playback"] = {"status": "paused", "is_active": True}
        _confirm_playback_command({"type": "volume_changed"}, state)
        self.assertEqual(1, len(state["pending_command_confirmations"]))
        _confirm_playback_command({"type": "playback_changed"}, state)
        self.assertEqual([], state["pending_command_confirmations"])
        self.assertTrue(any("passender Status" in message for message in logs))

    def test_accepted_command_without_state_change_is_logged_without_retry(self):
        logs = []
        state = {
            "playback": {"status": "paused", "is_active": True},
            "pending_command_confirmations": [],
            "debug_log": logs.append,
        }
        _record_command_acceptance({"command": "play"}, state)
        state["pending_command_confirmations"][0]["accepted_at"] = 10.0
        _expire_playback_command_confirmations(state, now=19.0)
        self.assertEqual([], state["pending_command_confirmations"])
        self.assertTrue(any("keine automatische Wiederholung" in message for message in logs))

    def test_position_estimate_uses_soloist_anchor_and_pause_speed(self):
        with patch("service.time.time", return_value=11):
            self.assertEqual(22000, _estimated_soloist_position_ms(
                {"position_ms": 20000, "timestamp_ms": 9000, "speed": 1}))
            self.assertEqual(20000, _estimated_soloist_position_ms(
                {"position_ms": 20000, "timestamp_ms": 9000, "speed": 0}))
        self.assertIsNone(_estimated_soloist_position_ms({"position_ms": float("nan")}))
        self.assertIsNone(_estimated_soloist_position_ms({"position_ms": True}))

    def test_native_player_observation_preserves_result_and_error(self):
        logs = []
        state = {"debug_log": logs.append}
        marker = object()
        with patch("service.time.monotonic", side_effect=[1, 1.9]):
            self.assertIs(marker, _observe_player_call(state, "getTime", lambda: marker))
        self.assertIn("abgeschlossen=True", logs[-1])
        self.assertIn("900.0ms", logs[-1])
        def fail():
            raise RuntimeError("native failure")
        with patch("service.time.monotonic", side_effect=[2, 2.9]):
            with self.assertRaisesRegex(RuntimeError, "native failure"):
                _observe_player_call(state, "getTime", fail)
        self.assertIn("abgeschlossen=False", logs[-1])

    def test_kodi_seek_uses_relative_song_position_and_rejects_missing_anchor(self):
        commands = []
        websocket = SimpleNamespace(send_command=lambda name, **fields:
                                    commands.append((name, fields)) or True)
        state = {"owned": True, "av_ready": True, "playback_url": "tcp://own",
                 "playback": {"position": {
            "position_ms": 5000, "timestamp_ms": 0, "speed": 0}}}
        player = SoloistKodiPlayer(websocket, state)
        player.getPlayingFile = lambda: "tcp://own"
        player.onPlayBackSeek(3600000, -10000)
        self.assertEqual([("seek", {"position_ms": 0})], commands)
        state["playback"] = {}
        player.onPlayBackSeek(3600000, 10000)
        self.assertEqual(1, len(commands))
        state["owned"] = False
        player.onPlayBackSeek(3600000, 10000)
        self.assertEqual(1, len(commands))

    def test_track_change_discards_old_position_until_next_sync(self):
        old_position = {"position_ms": 180000, "timestamp_ms": 0, "speed": 0}
        previous = {"item": {"uri": "spotify:track:old"}, "position": old_position}
        changed = playback_snapshot(
            {"type": "track_changed", "item": {"uri": "spotify:track:new"}}, previous)
        self.assertNotIn("position", changed)
        self.assertEqual(old_position, previous["position"])
        new_position = {"position_ms": 500, "timestamp_ms": 0, "speed": 0}
        synced = playback_snapshot({"type": "position_sync", "position": new_position}, changed)
        self.assertEqual(new_position, synced["position"])

    def test_kodi_seek_requires_confirmed_current_source(self):
        commands = []
        state = {"owned": True, "av_ready": False, "playback_url": "tcp://own",
                 "playback": {"position": {"position_ms": 5000, "timestamp_ms": 0, "speed": 0}}}
        player = SoloistKodiPlayer(SimpleNamespace(send_command=lambda *args, **kwargs:
                                                   commands.append((args, kwargs))), state)
        player.getPlayingFile = lambda: "pvr://radio"
        player.onPlayBackSeek(10000, 5000)
        state["av_ready"] = True
        player.onPlayBackSeek(10000, 5000)
        self.assertEqual([], commands)
        self.assertIsNone(_estimated_soloist_position_ms(
            {"position_ms": 10 ** 1000, "timestamp_ms": 0, "speed": 0}))

    def test_kodi_seek_capability_probe_is_read_only_and_handles_unknown(self):
        original_execute_json_rpc = xbmc.executeJSONRPC
        requests = []
        try:
            xbmc.executeJSONRPC = lambda request: (
                requests.append(json.loads(request))
                or '{"result":{"canseek":true}}'
            )
            self.assertTrue(_player_can_seek())
            self.assertEqual("Player.GetProperties", requests[0]["method"])
            self.assertEqual(["canseek"], requests[0]["params"]["properties"])

            xbmc.executeJSONRPC = lambda request: '{"result":{"canseek":"yes"}}'
            self.assertIsNone(_player_can_seek())
        finally:
            xbmc.executeJSONRPC = original_execute_json_rpc

    def test_websocket_reassembles_bounded_fragments_and_answers_ping(self):
        class FakeSocket:
            def __init__(self, payload):
                self.payload = bytearray(payload)
                self.sent = []

            def recv(self, size):
                chunk = self.payload[:size]
                del self.payload[:size]
                return bytes(chunk)

            def sendall(self, payload):
                self.sent.append(payload)

        def frame(final, opcode, payload):
            return bytes(((0x80 if final else 0) | opcode, len(payload))) + payload

        data = (
            frame(False, 0x1, b'{"type":')
            + frame(True, 0x9, b"p")
            + frame(True, 0x0, b'"paused"}')
        )
        connection = FakeSocket(data)
        opcode, payload = SoloistWebSocket._receive_message(connection)
        self.assertEqual(0x1, opcode)
        self.assertEqual(b'{"type":"paused"}', payload)
        self.assertEqual(1, len(connection.sent))
        self.assertEqual(0xA, connection.sent[0][0] & 0x0F)

    def test_only_loopback_endpoint_is_accepted(self):
        with tempfile.TemporaryDirectory() as data_dir:
            with open(os.path.join(data_dir, "ws.addr"), "w", encoding="ascii") as address:
                address.write("127.0.0.1")
            with open(os.path.join(data_dir, "ws.port"), "w", encoding="ascii") as port:
                port.write("45678")
            client = SoloistWebSocket(data_dir, lambda message: None)
            self.assertEqual(("127.0.0.1", 45678), client._endpoint())

            with open(os.path.join(data_dir, "ws.addr"), "w", encoding="ascii") as address:
                address.write("0.0.0.0")
            self.assertIsNone(client._endpoint())

    def test_disconnected_control_commands_are_rejected_and_unsent_ones_dropped(self):
        logs = []
        with tempfile.TemporaryDirectory() as data_dir:
            client = SoloistWebSocket(data_dir, logs.append)
            self.assertFalse(client.send_command("pause"))
            self.assertEqual(0, client.commands.qsize())

            client.connection_ready.set()
            self.assertTrue(client.send_command("skip_next"))
            self.assertEqual(1, client._discard_disconnected_commands())
            self.assertFalse(client.is_connected())
            self.assertEqual(0, client.commands.qsize())

        self.assertTrue(any("skip_next" in message and "verworfen" in message for message in logs))

    def test_event_queue_overflow_requests_a_fresh_playback_snapshot(self):
        logs = []
        with tempfile.TemporaryDirectory() as data_dir:
            client = SoloistWebSocket(data_dir, logs.append)
            client.events.maxsize = 1
            client._queue_event({"type": "playback_changed", "status": "paused"})
            client._queue_event(
                {"type": "track_changed", "item": {"uri": "spotify:track:new"}}
            )

            self.assertTrue(client.resync_requested.is_set())
            self.assertEqual("track_changed", client.get_event()["type"])
            client._queue_event({"type": "volume_changed", "volume": 50})
            client.resync_requested.clear()
            client._queue_event({"type": "playback_changed", "status": "playing"})
            self.assertFalse(client.resync_requested.is_set())

        self.assertTrue(any("playback_changed" in message for message in logs))
        self.assertTrue(any("gedrosselt" in message for message in logs))

    def test_inflight_command_send_failure_is_logged_without_replay(self):
        logs = []
        with tempfile.TemporaryDirectory() as data_dir:
            client = SoloistWebSocket(data_dir, logs.append)
            client._log_uncertain_command_send(
                ({"command": "seek", "position_ms": 12345}, 0.0)
            )

        self.assertEqual(1, len(logs))
        self.assertIn("Sendestatus unsicher", logs[0])
        self.assertIn("seek position_ms=12345", logs[0])
        self.assertIn("keine automatische Wiederholung", logs[0])

    def test_playback_events_map_track_and_artist_to_kodi_music_item(self):
        event = {
            "type": "playback_state",
            "status": "playing",
            "item": {
                "decorations": {
                    "identity": {"name": "Title"},
                    "creators": [{"entity": {"decorations": {"identity": {"name": "Artist"}}}}],
                    "parent": {
                        "entity": {
                            "decorations": {
                                "identity": {"name": "Album"},
                                "creators": [{"entity": {"decorations": {"identity": {"name": "Album Artist"}}}}],
                            }
                        }
                    },
                    "playback": {
                        "duration_ms": 125000,
                        "content_ratings": ["explicit"],
                    },
                    "visual_identity": {
                        "cover": [
                            {"url": "https://i.scdn.co/image/small", "size": "small"},
                            {"url": "https://i.scdn.co/image/xlarge", "size": "xlarge"},
                            {"url": "https://i.scdn.co/image/large", "size": "large"},
                        ]
                    },
                }
            },
        }
        from xbmcgui import ListItem

        item = kodi_music_item(event, "/tmp/soloist.sdp", ListItem)
        self.assertEqual("audio/x-matroska", item.mime_type)
        self.assertTrue(item.offscreen)
        self.assertFalse(item.content_lookup)
        self.assertEqual("Title", item.music_info_tag.values["title"])
        self.assertEqual("Artist", item.music_info_tag.values["artist"])
        self.assertEqual("Album", item.music_info_tag.values["album"])
        self.assertEqual("Album Artist", item.music_info_tag.values["albumartist"])
        self.assertNotIn("duration", item.music_info_tag.values)
        self.assertEqual("explicit", item.music_info_tag.values["comment"])
        self.assertEqual("song", item.music_info_tag.values["mediatype"])
        self.assertEqual("https://i.scdn.co/image/xlarge", item.art["thumb"])

    def test_live_metadata_does_not_enable_progress_from_an_unrelated_stream_clock(self):
        from xbmcgui import ListItem
        for duration in (125000, 125999, None, True, "125000", -1, 0,
                         float("nan"), float("inf"), 10 ** 1000):
            event = {"item": {"decorations": {
                "identity": {"name": "Title"}, "playback": {"duration_ms": duration}}}}
            item = kodi_music_item(event, "tcp://127.0.0.1:40000", ListItem)
            self.assertNotIn("duration", item.music_info_tag.values)
            self.assertIs(duration, event["item"]["decorations"]["playback"]["duration_ms"])

    def test_incremental_playback_events_preserve_unmodified_state(self):
        initial = {
            "type": "playback_state",
            "status": "playing",
            "item": {"uri": "spotify:track:one"},
        }
        updated = playback_snapshot({"type": "playback_changed", "status": "paused"}, initial)
        self.assertEqual("paused", updated["status"])
        self.assertEqual({"uri": "spotify:track:one"}, updated["item"])

    def test_kodi_controls_are_sent_and_service_actions_are_suppressed(self):
        class FakeWebSocket:
            def __init__(self):
                self.commands = []

            def send_command(self, command, **fields):
                self.commands.append((command, fields))
                return True

        websocket = FakeWebSocket()
        state = {"owned": True, "av_ready": True, "playback_url": "tcp://own",
                 "manual_stop": False, "playback": {
            "position": {"position_ms": 11000, "timestamp_ms": 0, "speed": 0}
        }}
        player = SoloistKodiPlayer(websocket, state)
        player.onPlayBackPaused()
        player.suppress_next("resume")
        player.onPlayBackResumed()
        player.getPlayingFile = lambda: "tcp://own"
        player.onPlayBackSeek(120000, 1000)
        player.onPlayBackStopped()
        self.assertEqual(
            [("pause", {}), ("seek", {"position_ms": 12000}), ("pause", {})],
            websocket.commands,
        )
        self.assertFalse(state["owned"])
        self.assertTrue(state["manual_stop"])

    def test_manual_stop_allows_new_playback_after_idle(self):
        class FakePlayer:
            def __init__(self):
                self.played = []

            def isPlaying(self):
                return False

            def play(self, path, list_item):
                self.played.append((path, list_item))

        player = FakePlayer()
        state = {
            "player": player,
            "owned": False,
            "manual_stop": True,
            "playback": {
                "status": "idle",
                "is_active": True,
                "item": {"decorations": {"identity": {"name": "Title"}}},
            },
            "last_status": "idle",
            "last_active": True,
        }
        _handle_playback_event(
            {"type": "playback_changed", "status": "playing"},
            SimpleNamespace(playback_url="tcp://127.0.0.1:40000?timeout=5000000"),
            state,
            None,
        )
        self.assertEqual([], player.played)
        opens = [call for call in xbmc.jsonrpc_calls if call["method"] == "Player.Open"]
        self.assertEqual(1, len(opens))
        self.assertEqual("VideoPlayer", opens[0]["params"]["options"]["playername"])
        self.assertEqual("Title", state["pending_info_tag"].music_info_tag.values["title"])
        self.assertTrue(state["owned"])
        self.assertFalse(state["manual_stop"])

    def test_manual_stop_ignores_stale_playing_snapshot(self):
        class FakePlayer:
            def __init__(self):
                self.played = []

            def isPlaying(self):
                return False

            def play(self, path, list_item):
                self.played.append((path, list_item))

        player = FakePlayer()
        state = {
            "player": player,
            "owned": False,
            "manual_stop": True,
            "playback": {
                "status": "playing",
                "is_active": True,
                "item": {"decorations": {"identity": {"name": "Title"}}},
            },
            "last_status": "playing",
            "last_active": True,
        }
        _handle_playback_event(
            {
                "type": "playback_state",
                "status": "playing",
                "is_active": True,
                "item": {"decorations": {"identity": {"name": "Title"}}},
            },
            SimpleNamespace(playback_url="tcp://127.0.0.1:40000?timeout=5000000"),
            state,
            None,
        )
        self.assertEqual([], player.played)
        self.assertTrue(state["manual_stop"])
        self.assertFalse(any(call["method"] == "Player.Open" for call in xbmc.jsonrpc_calls))

    def test_track_change_updates_info_tag_without_reopening_kodi_stream(self):
        class FakePlayer:
            def __init__(self):
                self.playing = True
                self.stops = 0
                self.played = []
                self.updated = []

            def isPlaying(self):
                return self.playing

            def suppress_next(self, callback):
                pass

            def stop(self):
                self.stops += 1
                self.playing = False

            def play(self, path, list_item):
                self.played.append((path, list_item))
                self.playing = True

            def getPlayingFile(self):
                return "tcp://127.0.0.1:40000?timeout=5000000"

            def updateInfoTag(self, list_item):
                self.updated.append(list_item)

        player = FakePlayer()
        state = {
            "player": player,
            "owned": True,
            "av_ready": True,
            "playback_url": "tcp://127.0.0.1:40000?timeout=5000000",
            "manual_stop": False,
            "playback": {
                "status": "playing",
                "is_active": True,
                "item": {"uri": "spotify:track:old", "decorations": {"identity": {"name": "Old"}}},
            },
            "last_status": "playing",
            "last_active": True,
        }
        _handle_playback_event(
            {
                "type": "track_changed",
                "item": {
                    "uri": "spotify:track:new",
                    "decorations": {
                        "identity": {"name": "New"},
                        "creators": [{"entity": {"decorations": {"identity": {"name": "Artist"}}}}],
                    "parent": {
                        "entity": {
                            "decorations": {"identity": {"name": "Album"}}
                        }
                    },
                    "visual_identity": {
                        "cover": [
                            {"url": "https://i.scdn.co/image/cover", "size": "large"}
                        ]
                    },
                    },
                },
            },
            SimpleNamespace(playback_url="tcp://127.0.0.1:40000?timeout=5000000"),
            state,
            None,
        )
        self.assertEqual(0, player.stops)
        self.assertEqual([], player.played)
        self.assertEqual(1, len(player.updated))
        self.assertFalse(any(call["method"] == "Player.Open" for call in xbmc.jsonrpc_calls))
        updated_item = player.updated[0]
        self.assertEqual("New", updated_item.music_info_tag.values["title"])
        self.assertEqual("Artist", updated_item.music_info_tag.values["artist"])
        self.assertEqual("Album", updated_item.music_info_tag.values["album"])
        self.assertEqual("https://i.scdn.co/image/cover", updated_item.art["thumb"])
        self.assertTrue(state["owned"])

    def test_info_tag_update_waits_until_kodi_has_opened_the_stream(self):
        class FakeWebSocket:
            def send_command(self, command, **fields):
                return True

        player_state = {
            "player": None,
            "owned": True,
            "manual_stop": False,
            "playback": {
                "status": "playing",
                "is_active": True,
                "item": {"uri": "spotify:track:one"},
            },
            "last_status": "playing",
            "last_active": True,
            "pending_info_tag": None,
        }
        player = SoloistKodiPlayer(FakeWebSocket(), player_state)
        player_state["player"] = player
        player.playing = False
        state = {
            **player_state,
        }
        _handle_playback_event(
            {
                "type": "playback_state",
                "status": "playing",
                "is_active": True,
                "item": {
                    "uri": "spotify:track:one",
                    "decorations": {
                        "identity": {"name": "Title"},
                        "creators": [{"entity": {"decorations": {"identity": {"name": "Artist"}}}}],
                    },
                },
            },
            SimpleNamespace(playback_url="tcp://127.0.0.1:40000?timeout=5000000"),
            state,
            None,
        )
        self.assertEqual([], player.updated)
        self.assertIsNotNone(state["pending_info_tag"])

        player.playing = True
        state["playback_url"] = "tcp://127.0.0.1:40000?timeout=5000000"
        player.getPlayingFile = lambda: state["playback_url"]
        player.player_state = state
        player.onAVStarted()
        self.assertEqual(1, len(player.updated))

    def test_kodi_control_menu_actions_map_to_soloist_commands(self):
        class FakeWebSocket:
            def __init__(self):
                self.commands = []

            def send_command(self, command):
                self.commands.append(command)
                return True

        class FakeProcess:
            def is_running(self):
                return True

        websocket = FakeWebSocket()
        process = FakeProcess()
        self.assertEqual(
            "control_queued",
            _control_request(websocket, process, "toggle", {"status": "paused"}),
        )
        self.assertEqual(
            "control_queued",
            _control_request(websocket, process, "previous", {}),
        )
        self.assertEqual(
            "control_queued",
            _control_request(websocket, process, "next", {}),
        )
        self.assertEqual(["play", "skip_prev", "skip_next"], websocket.commands)


class AudioPathTests(unittest.TestCase):
    def setUp(self):
        xbmc.jsonrpc_calls.clear()

    def test_stale_soloist_sinks_are_removed_only_when_unused(self):
        calls = []
        first = "soloist_native_1341_434406"
        active = "soloist_native_1716_604037"

        def runner(arguments, **kwargs):
            calls.append(arguments)
            command = arguments[1:]
            if command[:3] == ["--format=json", "list", "sinks"]:
                output = json.dumps([
                    {"index": 1, "name": first},
                    {"index": 2, "name": active},
                    {"index": 3, "name": "spotify_virtual_sink"},
                ])
            elif command[:3] == ["--format=json", "list", "sink-inputs"]:
                output = '[{"index": 8, "sink": 2, "corked": false}]'
            elif command == ["list", "short", "modules"]:
                output = "\n".join([
                    "10\tmodule-null-sink\tsink_name={} rate=48000\t".format(first),
                    "11\tmodule-rtp-send\tsource={}.monitor port=35000\t".format(first),
                    "12\tmodule-null-sink\tsink_name={} rate=48000\t".format(active),
                    "13\tmodule-rtp-send\tsource={}.monitor port=35002\t".format(active),
                    "14\tmodule-null-sink\tsink_name=spotify_virtual_sink\t",
                ])
            elif command[0] == "unload-module":
                output = ""
            else:
                output = ""
            return SimpleNamespace(returncode=0, stdout=output)

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None, runner=runner)
            audio.default_sink = "hardware_output"
            audio._cleanup_stale_owned_sinks()

        unloads = [call[-1] for call in calls if call[1] == "unload-module"]
        self.assertEqual(["11", "10"], unloads)

    def test_dead_soloist_sink_is_removed_even_as_default(self):
        """After Kodi killed the service its sink stayed PulseAudio's default."""
        calls = []
        dead = "soloist_native_748_228495"

        def runner(arguments, **kwargs):
            calls.append(arguments)
            command = arguments[1:]
            if command[:3] == ["--format=json", "list", "sinks"]:
                output = json.dumps([{"index": 7, "name": dead}])
            elif command[:3] == ["--format=json", "list", "sink-inputs"]:
                output = "[]"
            elif command == ["list", "short", "modules"]:
                output = "20\tmodule-null-sink\tsink_name={} rate=44100\t".format(dead)
            elif command == ["get-default-sink"]:
                output = "auto_null"
            else:
                output = ""
            return SimpleNamespace(returncode=0, stdout=output)

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None, runner=runner)
            audio.default_sink = dead
            audio._cleanup_stale_owned_sinks()
        self.assertIn(["pactl", "unload-module", "20"], calls)
        self.assertEqual("auto_null", audio.default_sink)

    def test_pcm_is_copied_to_each_tcp_client_queue(self):
        audio = PulseRtpAudio.__new__(PulseRtpAudio)
        audio._playback_enabled = True
        audio._tcp_condition = threading.Condition()
        audio._tcp_client_queues = {
            object(): {"queue": collections.deque(), "bytes": 0},
            object(): {"queue": collections.deque(), "bytes": 0},
        }
        audio._rtp_lock = threading.Lock()
        audio._rtp_stats = {"tcp_dropped_bytes": 0}

        audio._queue_pcm(b"pcm-frame")

        states = list(audio._tcp_client_queues.values())
        self.assertEqual([b"pcm-frame"], list(states[0]["queue"]))
        self.assertEqual([b"pcm-frame"], list(states[1]["queue"]))
        self.assertEqual([9, 9], [state["bytes"] for state in states])

    def test_paused_audio_discards_pcm_and_rejects_new_tcp_readers(self):
        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None)
            queue = {"queue": collections.deque([b"old"]), "bytes": 3}
            audio._tcp_client_queues[object()] = queue
            audio.set_playback_enabled(False)
            audio._queue_pcm(b"pause-pcm")
            self.assertEqual([], list(queue["queue"]))
            self.assertEqual(0, queue["bytes"])

            class NoBodyConnection:
                def setsockopt(self, *args):
                    pass

                def setblocking(self, *args):
                    pass

                def send(self, data):
                    raise AssertionError("Paused TCP reader must not send container or silence")

            audio._stream_tcp_audio(NoBodyConnection(), 1)
            self.assertEqual(0, audio._rtp_stats["tcp_connections"])
            audio.set_playback_enabled(True)
            audio._queue_pcm(b"fresh")
            self.assertEqual([b"fresh"], list(queue["queue"]))

    def test_tcp_partial_writes_survive_backpressure_without_duplicate_bytes(self):
        class PartialWriter:
            def __init__(self):
                self.steps = [2, BlockingIOError(), BlockingIOError(), 1, 3]
                self.written = bytearray()

            def send(self, data):
                step = self.steps.pop(0)
                if isinstance(step, Exception):
                    raise step
                self.written.extend(data[:step])
                return step

        with tempfile.TemporaryDirectory() as data_dir:
            logs = []
            audio = PulseRtpAudio(data_dir, logs.append)
            writer = PartialWriter()
            clock = [10.0]

            def wait_for_writer(*args):
                clock[0] += 0.6  # exceed the old 0.5 s deadline twice
                return [], [], []

            state = {"request_id": 1, "pending_bytes": 6}
            with patch("audio.select.select", side_effect=wait_for_writer), patch(
                "audio.time.monotonic", side_effect=lambda: clock[0]
            ):
                self.assertTrue(audio._send_pcm(writer, b"abcdef", state))
            self.assertEqual(b"abcdef", writer.written)
            self.assertEqual([], writer.steps)
            self.assertEqual(0, state["pending_bytes"])
            self.assertTrue(any("Verbindung bleibt offen" in line for line in logs))

    def test_tcp_backpressure_wait_can_be_cancelled_by_pause(self):
        class BlockedWriter:
            def send(self, data):
                raise BlockingIOError()

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None)

            def pause_during_wait(*args):
                audio.set_playback_enabled(False)
                return [], [], []

            with patch("audio.select.select", side_effect=pause_during_wait):
                self.assertFalse(audio._send_pcm(
                    BlockedWriter(), b"audio", {"request_id": 1, "pending_bytes": 5}
                ))

    def test_tcp_peer_disconnect_remains_a_real_connection_failure(self):
        class ClosedWriter:
            def send(self, data):
                raise BrokenPipeError()

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None)
            with self.assertRaises(BrokenPipeError):
                audio._send_pcm(
                    ClosedWriter(), b"audio", {"request_id": 1, "pending_bytes": 5}
                )

    def test_soloist_pause_closes_stream_before_stop_and_waits_for_callback(self):
        actions = []

        class FakeWebSocket:
            def send_command(self, command, **fields):
                actions.append(("command", command))
                return True

        class FakeAudio:
            playback_url = "tcp://127.0.0.1:40000?timeout=5000000"

            def set_playback_enabled(self, enabled):
                actions.append(("audio", enabled))

        class FakePlayer(SoloistKodiPlayer):
            def getPlayingFile(self):
                return FakeAudio.playback_url

            def stop(self):
                actions.append(("stop", None))
                self.playing = False

        state = {
            "owned": True, "manual_stop": False,
            "playback_url": FakeAudio.playback_url,
            "playback": {"status": "playing", "is_active": True,
                         "item": {"decorations": {"identity": {"name": "Title"}}}},
            "last_status": "playing", "last_active": True,
        }
        player = FakePlayer(FakeWebSocket(), state)
        state["player"] = player
        player.playing = True
        audio = FakeAudio()
        _handle_playback_event(
            {"type": "playback_changed", "status": "paused"}, audio, state, None
        )
        self.assertEqual([("audio", False), ("stop", None)], actions)
        self.assertFalse(state["owned"])
        self.assertTrue(state["paused_stream_detached"])

        # A quick Spotify resume must wait for Kodi's stop acknowledgement.
        _handle_playback_event(
            {"type": "playback_changed", "status": "playing"}, audio, state, None
        )
        self.assertEqual([], player.played)
        player.onPlayBackEnded()
        player.onPlayBackError()
        self.assertIsNone(state.get("kodi_error_reconnect_requested_at"))
        player.onPlayBackStopped()
        _resume_detached_stream(audio, state)
        self.assertEqual([], player.played)
        opens = [call for call in xbmc.jsonrpc_calls if call["method"] == "Player.Open"]
        self.assertEqual(1, len(opens))
        self.assertEqual(("audio", True), actions[-1])
        self.assertFalse(state["manual_stop"])
        self.assertTrue(state["owned"])
        self.assertFalse(state["paused_stream_detached"])
        self.assertFalse(any(action[0] == "command" for action in actions))

    def test_pause_without_stop_callback_requires_observed_stopped_player(self):
        enabled = []
        player = xbmc.Player()
        state = {
            "player": player, "owned": False, "manual_stop": False,
            "paused_stream_detached": True, "pause_stop_confirmed": False,
            "pause_stop_requested_at": time.monotonic() - 4.0,
            "playback": {"status": "playing", "is_active": True,
                         "item": {"decorations": {"identity": {"name": "Latest"}}}},
        }
        audio = SimpleNamespace(
            playback_url="tcp://127.0.0.1:40000?timeout=5000000",
            set_playback_enabled=enabled.append,
        )
        player.playing = True
        _resume_detached_stream(audio, state)
        self.assertEqual([], player.played)
        self.assertEqual([], enabled)
        self.assertFalse(state["pause_stop_confirmed"])
        player.playing = False
        _resume_detached_stream(audio, state)
        self.assertTrue(state["pause_stop_confirmed"])
        self.assertEqual([True], enabled)
        self.assertEqual([], player.played)
        self.assertEqual(1, len([c for c in xbmc.jsonrpc_calls if c["method"] == "Player.Open"]))
        self.assertEqual("Latest", state["pending_info_tag"].music_info_tag.values["title"])

    def test_matroska_queue_and_silence_keep_their_audio_duration(self):
        self.assertEqual(44100 * 2 * 2, TCP_BYTES_PER_SECOND)  # 44.1 kHz, stereo, 16 bit
        self.assertEqual(TCP_BYTES_PER_SECOND // 2, TCP_QUEUE_LIMIT)
        self.assertEqual(TCP_BYTES_PER_SECOND // 50, len(TCP_SILENCE_CHUNK))
        self.assertFalse(any(TCP_SILENCE_CHUNK))

    def test_tcp_reader_starts_with_matroska_header_without_http_headers(self):
        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None)
            audio._start_tcp_server()
            try:
                source = urlsplit(audio.playback_url)
                self.assertEqual("tcp", source.scheme)
                self.assertEqual("127.0.0.1", source.hostname)
                self.assertEqual("timeout=5000000", source.query)
                with socket.create_connection((source.hostname, source.port), timeout=2) as reader:
                    header = bytearray()
                    while len(header) < len(MATROSKA_HEADER):
                        data = reader.recv(len(MATROSKA_HEADER) - len(header))
                        self.assertTrue(data, "Matroska header must arrive before EOF")
                        header.extend(data)
                    self.assertEqual(MATROSKA_HEADER, header)
                    self.assertEqual(bytes.fromhex("1a45dfa3"), header[:4])
                    self.assertIn(b"A_PCM/INT/LIT", header)
                    audio.set_playback_enabled(False)
                    while reader.recv(4096):
                        pass
            finally:
                audio.cleanup()

    def test_rtp_outage_recovery_runs_without_detailed_diagnostics(self):
        class FakePlayer:
            def isPlaying(self):
                return True

            def getPlayingFile(self):
                return "tcp://127.0.0.1:12345?timeout=5000000"

            def getTime(self):
                return 11.0

        class FakeAudio:
            def __init__(self):
                self.recoveries = 0

            def recovery_snapshot(self):
                return {
                    "connections": 1,
                    "packet_age_ms": 12000,
                    "nonzero_pcm_age_ms": 12000,
                    "nonzero_packets": 50,
                    "zero_packets": 0,
                    "zero_pcm_run_ms": 0,
                    "sent_bytes": 100000,
                    "dropped_bytes": 0,
                }

            def request_zero_pcm_recovery(self):
                self.recoveries += 1
                return "started"

        class FakeWebSocket:
            def is_connected(self):
                return True

        now = time.monotonic()
        item = {"decorations": {"identity": {"uri": "soloist:test-track"}}}
        track_identity = _item_identity_key(item)
        audio = FakeAudio()
        state = {
            "debug_logging_enabled": lambda: False,
            "last_audio_flow_diagnostic": 0.0,
            "player": FakePlayer(),
            "playback_url": "tcp://127.0.0.1:12345?timeout=5000000",
            "owned": True,
            "playback": {
                "status": "playing",
                "is_active": True,
                "item": item,
                "position": {
                    "position_ms": 20000,
                    "timestamp_ms": time.time() * 1000,
                    "speed": 1.0,
                },
            },
            "last_audio_flow_sample": {
                "at": now - 12.0,
                "kodi_time": 11.0,
                "soloist_ms": 10000,
                "track_identity": track_identity,
                "tcp_bytes_sent": 90000,
                "tcp_dropped_bytes": 0,
                "zero_packets": 0,
            },
            "zero_pcm_recovery_pending": None,
            "zero_pcm_recovery_nonzero_samples": 0,
        }

        _log_audio_flow_diagnostic(audio, state, FakeWebSocket())

        self.assertEqual(1, audio.recoveries)
        self.assertIsNotNone(state["zero_pcm_recovery_pending"])

    def test_zero_pcm_recovery_only_cycles_the_addon_owned_active_sink(self):
        calls = []
        logs = []

        def runner(arguments, **kwargs):
            calls.append(arguments)
            command = arguments[1:]
            if command[:3] == ["--format=json", "list", "sinks"]:
                output = '[{"index": 9, "name": "soloist_test"}]'
            elif command[:3] == ["--format=json", "list", "sink-inputs"]:
                output = '[{"index": 4, "sink": 9, "corked": false}]'
            else:
                output = ""
            return SimpleNamespace(returncode=0, stdout=output)

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, logs.append, runner=runner)
            audio.sink_name = "soloist_test"
            audio.module_ids = ["10", "11"]
            audio._reset_owned_sink()

        self.assertIn(
            ["pactl", "suspend-sink", "soloist_test", "1"], calls
        )
        self.assertIn(
            ["pactl", "suspend-sink", "soloist_test", "0"], calls
        )
        self.assertTrue(any("Queue und Track bleiben unangetastet" in line for line in logs))

    def test_zero_pcm_recovery_does_not_cycle_a_corked_sink_input(self):
        calls = []
        logs = []

        def runner(arguments, **kwargs):
            calls.append(arguments)
            command = arguments[1:]
            if command[:3] == ["--format=json", "list", "sinks"]:
                output = '[{"index": 9, "name": "soloist_test"}]'
            elif command[:3] == ["--format=json", "list", "sink-inputs"]:
                output = '[{"index": 4, "sink": 9, "corked": true}]'
            else:
                output = ""
            return SimpleNamespace(returncode=0, stdout=output)

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, logs.append, runner=runner)
            audio.sink_name = "soloist_test"
            audio.module_ids = ["10", "11"]
            audio._reset_owned_sink()

        self.assertFalse(any("suspend-sink" in call for call in calls))
        self.assertTrue(any("Eingang pausiert (corked)" in line for line in logs))
        self.assertTrue(any("Kein Suspend/Resume ausgeführt" in line for line in logs))
        self.assertFalse(any("fehlgeschlagen" in line for line in logs))

    def test_zero_pcm_recovery_always_attempts_to_resume_after_suspend_error(self):
        calls = []
        logs = []

        def runner(arguments, **kwargs):
            calls.append(arguments)
            command = arguments[1:]
            if command[:3] == ["--format=json", "list", "sinks"]:
                output = '[{"index": 9, "name": "soloist_test"}]'
                return SimpleNamespace(returncode=0, stdout=output)
            if command[:3] == ["--format=json", "list", "sink-inputs"]:
                output = '[{"index": 4, "sink": 9, "corked": false}]'
                return SimpleNamespace(returncode=0, stdout=output)
            if command == ["suspend-sink", "soloist_test", "1"]:
                return SimpleNamespace(returncode=1, stdout="could not suspend")
            return SimpleNamespace(returncode=0, stdout="")

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, logs.append, runner=runner)
            audio.sink_name = "soloist_test"
            audio.module_ids = ["10", "11"]
            audio._reset_owned_sink()

        self.assertIn(
            ["pactl", "suspend-sink", "soloist_test", "0"], calls
        )
        self.assertTrue(any("Wiederherstellung fehlgeschlagen" in line for line in logs))

    def test_pactl_failure_includes_bounded_command_diagnostic(self):
        def runner(arguments, **kwargs):
            return SimpleNamespace(
                returncode=1,
                stdout="Failure: " + ("x" * 500),
            )

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None, runner=runner)
            with self.assertRaises(AudioSetupError) as raised:
                audio._pactl("load-module", "module-null-sink", "sink_name=soloist")
        message = str(raised.exception)
        self.assertIn(
            "pactl load-module module-null-sink sink_name=soloist fehlgeschlagen (Exit-Code 1)",
            message,
        )
        self.assertLessEqual(message.count("x"), 240)

    def test_auto_null_default_does_not_create_a_second_selectable_sink(self):
        calls = []
        default_sink = {"name": "auto_null"}
        loaded_modules = []
        audio_holder = {}

        def runner(arguments, **kwargs):
            calls.append(arguments)
            command = arguments[1:]
            if command == ["get-default-sink"]:
                output = default_sink["name"]
            elif command[:3] == ["--format=json", "list", "sinks"]:
                audio = audio_holder["audio"]
                sinks = (
                    [{"index": 1, "name": "auto_null"}]
                    if not loaded_modules
                    else [{"index": 2, "name": audio.sink_name}]
                )
                output = json.dumps(sinks)
            elif command[:3] == ["--format=json", "list", "sink-inputs"]:
                output = "[]"
            elif command[0] == "load-module":
                module_id = str(10 + len(loaded_modules))
                loaded_modules.append(module_id)
                if command[1] == "module-null-sink":
                    sink_name = next(
                        arg.split("=", 1)[1]
                        for arg in command[2:]
                        if arg.startswith("sink_name=")
                    )
                    default_sink["name"] = sink_name
                output = module_id
            elif command[0] == "set-default-sink":
                default_sink["name"] = command[1]
                output = ""
            elif command[0] == "unload-module":
                output = ""
            else:
                output = ""
            return SimpleNamespace(returncode=0, stdout=output)

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None, runner=runner)
            audio_holder["audio"] = audio
            audio.setup()
            self.assertEqual("auto_null", audio.default_sink)
            audio.cleanup()

        self.assertNotIn(["pactl", "set-default-sink", "auto_null"], calls)
        self.assertEqual(
            1,
            sum(
                1
                for call in calls
                if len(call) > 2 and call[1:3] == ["load-module", "module-null-sink"]
            ),
        )
        unloads = [call[-1] for call in calls if len(call) > 2 and call[1] == "unload-module"]
        self.assertEqual(["11", "10"], unloads)

    def test_audio_setup_and_cleanup_only_manage_created_modules(self):
        calls = []

        def runner(arguments, **kwargs):
            calls.append(arguments)
            if arguments[1:] == ["get-default-sink"]:
                output = "librespot"
            elif arguments[1:4] == ["--format=json", "list", "sinks"]:
                output = '[{"index": 1, "name": "librespot"}]'
            elif arguments[1:4] == ["--format=json", "list", "sink-inputs"]:
                output = "[]"
            elif arguments[1] == "load-module":
                output = "10" if arguments[2] == "module-null-sink" else "11"
            else:
                output = ""
            return SimpleNamespace(returncode=0, stdout=output)

        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None, runner=runner)
            playback_url = audio.setup()
            self.assertTrue(playback_url.startswith("tcp://127.0.0.1:"))
            self.assertTrue(playback_url.endswith("?timeout=5000000"))
            audio.cleanup()

        unloads = [call[-1] for call in calls if len(call) > 2 and call[1] == "unload-module"]
        self.assertEqual(["11", "10"], unloads)
        rtp_loads = [
            call for call in calls
            if call[1:3] == ["load-module", "module-rtp-send"]
        ]
        self.assertEqual(1, len(rtp_loads))
        self.assertIn("inhibit_auto_suspend=always", rtp_loads[0])
        self.assertNotIn(["pactl", "set-default-sink", "soloist_native"], calls)


if __name__ == "__main__":
    unittest.main()


class PlatformSelectionTests(unittest.TestCase):
    """Soloist package per system (Spotify offers arm64, arm32, x86_64)."""

    def write(self, directory, data):
        path = os.path.join(directory, "kodi")
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def test_package_follows_the_programs_not_the_kernel(self):
        from runtime import detect_platform
        cases = ((make_elf(183, 2), "arm64"), (make_elf(40, 1), "arm32"),
                 (make_elf(62, 2), "x86_64"))
        with tempfile.TemporaryDirectory() as directory:
            for data, expected in cases:
                with self.subTest(expected=expected):
                    # Kernel reports aarch64 in every case: only the program decides.
                    self.assertEqual(expected, detect_platform(
                        self.write(directory, data), machine="aarch64", pointer_bits=64))

    def test_fallback_without_readable_program(self):
        from runtime import UnsupportedPlatformError, detect_platform
        missing = "/nonexistent/kodi"
        self.assertEqual("arm64", detect_platform(missing, "aarch64", 64))
        self.assertEqual("arm32", detect_platform(missing, "aarch64", 32))
        self.assertEqual("arm32", detect_platform(missing, "armv7l", 32))
        self.assertEqual("x86_64", detect_platform(missing, "x86_64", 64))
        for machine, bits in (("i686", 32), ("riscv64", 64), ("x86_64", 32)):
            with self.subTest(machine=machine):
                with self.assertRaises(UnsupportedPlatformError):
                    detect_platform(missing, machine, bits)

    def test_install_downloads_and_checks_the_selected_package(self):
        for platform, machine, elf_class, version in (
                ("arm32", 40, 1, "soloist 1.4.0.7 (linux/arm)"),
                ("x86_64", 62, 2, "soloist 1.4.0.7 (linux/x86_64)")):
            with self.subTest(platform=platform):
                archive = make_archive(binary=make_elf(machine, elf_class))
                urls = []

                def opener(request, timeout, context):
                    urls.append(request.full_url)
                    return FakeResponse(archive)

                with tempfile.TemporaryDirectory() as data_dir:
                    _, reported = install_soloist(
                        data_dir, opener=opener, platform=platform,
                        runner=lambda *a, **k: SimpleNamespace(returncode=0, stdout=version))
                self.assertEqual(["https://soloist-builds.spotifycdn.com/soloist_release_{}.tar.gz"
                                  .format(platform)], urls)
                self.assertEqual(version, reported)

    def test_wrong_package_for_system_is_rejected(self):
        archive = make_archive(binary=make_elf(183, 2))
        with tempfile.TemporaryDirectory() as data_dir:
            with self.assertRaises(SoloistRuntimeError):
                install_soloist(data_dir, opener=lambda *a, **k: FakeResponse(archive),
                                platform="x86_64",
                                runner=lambda *a, **k: SimpleNamespace(returncode=0, stdout=""))

    @staticmethod
    def offline(*args, **kwargs):
        raise OSError("offline")

    def test_missing_libatomic_is_reported_by_name(self):
        from runtime import MissingLibraryError
        archive = make_archive(binary=make_elf(62, 2))
        output = ("/storage/.kodi/userdata/addon_data/service.soloist.native/soloist/bin/"
                  ".soloist-x: error while loading shared libraries: libatomic.so.1: "
                  "cannot open shared object file: No such file or directory")
        with tempfile.TemporaryDirectory() as data_dir:
            with self.assertRaises(MissingLibraryError) as raised:
                install_soloist(data_dir, opener=lambda *a, **k: FakeResponse(archive),
                                platform="x86_64",
                                runner=lambda *a, **k: SimpleNamespace(returncode=127, stdout=output),
                                library_opener=self.offline)
            self.assertEqual("libatomic.so.1", raised.exception.library)
            self.assertFalse(os.path.exists(os.path.join(data_dir, "soloist", "bin", "soloist")))
