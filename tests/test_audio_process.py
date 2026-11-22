"""Focused contract tests for the standalone audio worker and parent bridge."""

import json
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service.soloist.native"))

import audio_bridge
import audio_worker
from audio import AudioSetupError


class WorkerContractTests(unittest.TestCase):
    def test_missing_python_interpreter_fails_without_fallback(self):
        with mock.patch.object(audio_bridge.os.path, "isfile", return_value=False), \
                mock.patch.object(audio_bridge.os, "access", return_value=False), \
                mock.patch.object(audio_bridge.subprocess, "Popen") as popen:
            with self.assertRaises(AudioSetupError):
                audio_bridge.AudioBridgeProcess(30000, lambda message: None)
        popen.assert_not_called()

    def test_worker_rejects_invalid_port_and_command_types(self):
        for argv in (
            ["audio_worker.py", "--rtp-port", "true"],
            ["audio_worker.py", "--rtp-port", "1023"],
            ["audio_worker.py", "--rtp-port", "65535"],
        ):
            with self.assertRaises(ValueError):
                audio_worker._parse_port(argv)

        invalid_commands = (
            b'{"id":true,"op":"close"}',
            b'{"id":1,"op":"playback","enabled":0}',
            b'{"id":1,"op":"playback","enabled":false,"reason":3}',
            b'{"id":1,"op":"unknown"}',
        )
        for command in invalid_commands:
            with self.assertRaises(ValueError):
                audio_worker._parse_command(command)

    def test_playback_gate_then_close_acknowledges_after_owner_calls(self):
        class FakeOwner:
            # The worker announces its stream URL in the ready record.
            playback_url = "tcp://127.0.0.1:0"

            def __init__(self, events):
                self.events = events
                self.queue = [b"pcm"]

            def set_playback_enabled(self, enabled):
                self.events.append(("playback", enabled))
                if not enabled:
                    self.queue.clear()

            def close_tcp_clients(self, reason):
                self.events.append(("close", reason, tuple(self.queue)))
                return 2

        events = []
        owner = FakeOwner(events)
        commands = iter((
            b'{"id":1,"op":"playback","enabled":false}\n',
            b'{"id":2,"op":"close","reason":"pause"}\n',
            b"",
        ))
        records = []

        def read(_fd, _limit):
            return next(commands)

        def select_ready(*_args):
            return ([0], [], [])

        def write_record(record):
            if record.get("type") == "reply":
                events.append(("ack", record["id"]))
            records.append(record)

        with mock.patch.object(audio_worker.select, "select", side_effect=select_ready), \
                mock.patch.object(audio_worker.os, "read", side_effect=read), \
                mock.patch.object(audio_worker, "_write_record", side_effect=write_record):
            audio_worker._run_commands(owner, 30000)

        self.assertEqual(
            [
                ("playback", False),
                ("ack", 1),
                ("close", "pause", ()),
                ("ack", 2),
            ],
            events,
        )
        self.assertEqual([True, True], [record["ok"] for record in records if record["type"] == "reply"])
        self.assertEqual({"closed": 2}, records[-1]["result"])

    def test_snapshot_keeps_timestamp_stats_and_recovery_separate(self):
        class FakeOwner:
            _rtp_lock = threading.Lock()
            _rtp_stats = {"received": 12, "last_packet_at": 123.0}

            def buffer_snapshot(self):
                return "readers=1"

            def recovery_snapshot(self):
                return {"packet_age_ms": 4, "sent_bytes": 80}

        record = audio_worker._snapshot(FakeOwner())
        self.assertEqual("snapshot", record["type"])
        self.assertIsInstance(record["at"], float)
        self.assertEqual({"received": 12, "last_packet_at": 123.0}, record["stats"])
        self.assertEqual({"packet_age_ms": 4, "sent_bytes": 80}, record["recovery"])
        self.assertEqual("readers=1", record["buffer"])


class ParentRpcTests(unittest.TestCase):
    @staticmethod
    def _bare_bridge():
        bridge = object.__new__(audio_bridge.AudioBridgeProcess)
        bridge.process = mock.Mock()
        bridge.process.poll.return_value = None
        bridge.process.stdin.fileno.return_value = 10
        bridge._request_lock = threading.Lock()
        bridge._lock = threading.Lock()
        bridge._pending = {}
        bridge._sequence = 0
        bridge.error = None
        return bridge

    def test_request_returns_matching_reply_event(self):
        bridge = self._bare_bridge()

        def write(_fd, data):
            request = json.loads(data.decode("utf-8"))
            pending = bridge._pending[request["id"]]
            pending["reply"] = {
                "type": "reply", "id": request["id"], "ok": True,
                "result": {"enabled": False},
            }
            pending["event"].set()
            return len(data)

        with mock.patch.object(audio_bridge.os, "write", side_effect=write):
            result = bridge.request("playback", enabled=False)
        self.assertEqual({"enabled": False}, result)
        bridge.process.terminate.assert_not_called()

    def test_missing_reply_times_out_and_terminates_fail_closed(self):
        bridge = self._bare_bridge()
        with mock.patch.object(audio_bridge, "COMMAND_TIMEOUT", 0.001), \
                mock.patch.object(audio_bridge.os, "write", side_effect=lambda _fd, data: len(data)):
            with self.assertRaises(AudioSetupError):
                bridge.request("playback", enabled=False)
        bridge.process.terminate.assert_called_once_with()
        self.assertIsNotNone(bridge.error)


if __name__ == "__main__":
    unittest.main()
