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
import urllib.request
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "stubs"))
sys.path.insert(0, str(ROOT / "service.soloist.native"))

from credentials import delete_api_key, key_path, load_api_key, save_api_key
from audio import AudioSetupError, PulseRtpAudio, kodi_music_item, playback_snapshot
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
    _record_command_acceptance,
    _resume_detached_stream,
)
import xbmc


def make_elf(machine=183):
    header = bytearray(64)
    header[:4] = b"\x7fELF"
    header[4] = 2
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
            binary_path, version = install_soloist(data_dir, opener=opener, runner=runner)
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
        self.assertEqual("audio/wav", item.mime_type)
        self.assertFalse(item.content_lookup)
        self.assertEqual("Title", item.music_info_tag.values["title"])
        self.assertEqual("Artist", item.music_info_tag.values["artist"])
        self.assertEqual("Album", item.music_info_tag.values["album"])
        self.assertEqual("Album Artist", item.music_info_tag.values["albumartist"])
        self.assertNotIn("duration", item.music_info_tag.values)
        self.assertEqual("explicit", item.music_info_tag.values["comment"])
        self.assertEqual("song", item.music_info_tag.values["mediatype"])
        self.assertEqual("https://i.scdn.co/image/xlarge", item.art["thumb"])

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
        state = {"owned": True, "manual_stop": False}
        player = SoloistKodiPlayer(websocket, state)
        player.onPlayBackPaused()
        player.suppress_next("resume")
        player.onPlayBackResumed()
        player.onPlayBackSeek(12, 1000)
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
            SimpleNamespace(playback_url="http://127.0.0.1:40000/soloist.wav"),
            state,
            None,
        )
        self.assertEqual(1, len(player.played))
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
            SimpleNamespace(playback_url="http://127.0.0.1:40000/soloist.wav"),
            state,
            None,
        )
        self.assertEqual([], player.played)
        self.assertTrue(state["manual_stop"])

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

            def updateInfoTag(self, list_item):
                self.updated.append(list_item)

        player = FakePlayer()
        state = {
            "player": player,
            "owned": True,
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
            SimpleNamespace(playback_url="http://127.0.0.1:40000/soloist.wav"),
            state,
            None,
        )
        self.assertEqual(0, player.stops)
        self.assertEqual([], player.played)
        self.assertEqual(1, len(player.updated))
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
            SimpleNamespace(playback_url="http://127.0.0.1:40000/soloist.wav"),
            state,
            None,
        )
        self.assertEqual([], player.updated)
        self.assertIsNotNone(state["pending_info_tag"])

        player.playing = True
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

    def test_pcm_is_copied_to_each_http_client_queue(self):
        audio = PulseRtpAudio.__new__(PulseRtpAudio)
        audio._playback_enabled = True
        audio._http_condition = threading.Condition()
        audio._http_client_queues = {
            object(): {"queue": collections.deque(), "bytes": 0},
            object(): {"queue": collections.deque(), "bytes": 0},
        }
        audio._rtp_lock = threading.Lock()
        audio._rtp_stats = {"http_dropped_bytes": 0}

        audio._queue_pcm(b"pcm-frame")

        states = list(audio._http_client_queues.values())
        self.assertEqual([b"pcm-frame"], list(states[0]["queue"]))
        self.assertEqual([b"pcm-frame"], list(states[1]["queue"]))
        self.assertEqual([9, 9], [state["bytes"] for state in states])

    def test_paused_audio_discards_pcm_and_rejects_new_http_readers(self):
        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None)
            queue = {"queue": collections.deque([b"old"]), "bytes": 3}
            audio._http_client_queues[object()] = queue
            audio.set_playback_enabled(False)
            audio._queue_pcm(b"pause-pcm")
            self.assertEqual([], list(queue["queue"]))
            self.assertEqual(0, queue["bytes"])

            class NoBodyConnection:
                def setsockopt(self, *args):
                    pass

                def settimeout(self, *args):
                    pass

                def sendall(self, data):
                    raise AssertionError("Paused GET must not send WAV or silence")

            audio._stream_http_audio(NoBodyConnection(), 1)
            self.assertEqual(0, audio._rtp_stats["http_connections"])
            audio.set_playback_enabled(True)
            audio._queue_pcm(b"fresh")
            self.assertEqual([b"fresh"], list(queue["queue"]))

    def test_soloist_pause_closes_stream_before_stop_and_waits_for_callback(self):
        actions = []

        class FakeWebSocket:
            def send_command(self, command, **fields):
                actions.append(("command", command))
                return True

        class FakeAudio:
            playback_url = "http://127.0.0.1:40000/soloist.wav"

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
        self.assertEqual(1, len(player.played))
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
            playback_url="http://127.0.0.1:40000/soloist.wav",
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
        self.assertEqual(1, len(player.played))
        self.assertEqual("Latest", player.played[0][1].music_info_tag.values["title"])

    def test_http_head_probe_returns_audio_metadata_without_opening_stream(self):
        with tempfile.TemporaryDirectory() as data_dir:
            audio = PulseRtpAudio(data_dir, lambda message: None)
            audio._start_http_server()
            try:
                request = urllib.request.Request(
                    audio.playback_url + "?mimetype=audio%2fL16", method="HEAD"
                )
                with urllib.request.urlopen(request, timeout=2) as response:
                    self.assertEqual(200, response.status)
                    self.assertEqual(
                        "audio/wav",
                        response.headers.get("Content-Type"),
                    )
                self.assertEqual(0, audio._rtp_stats["http_connections"])
            finally:
                audio.cleanup()

    def test_rtp_outage_recovery_runs_without_detailed_diagnostics(self):
        class FakePlayer:
            def isPlaying(self):
                return True

            def getPlayingFile(self):
                return "http://127.0.0.1:12345/soloist.wav"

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
            "playback_url": "http://127.0.0.1:12345/soloist.wav",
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
                "http_bytes_sent": 90000,
                "http_dropped_bytes": 0,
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
            audio = PulseRtpAudio(data_dir, lambda message: None, runner=runner)
            audio.sink_name = "soloist_test"
            audio.module_ids = ["10", "11"]
            audio._reset_owned_sink()

        self.assertFalse(any("suspend-sink" in call for call in calls))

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
            self.assertTrue(playback_url.startswith("http://127.0.0.1:"))
            self.assertTrue(playback_url.endswith("/soloist.wav"))
            audio.cleanup()

        unloads = [call[-1] for call in calls if len(call) > 2 and call[1] == "unload-module"]
        self.assertEqual(["11", "10"], unloads)
        self.assertNotIn(["pactl", "set-default-sink", "soloist_native"], calls)


if __name__ == "__main__":
    unittest.main()
