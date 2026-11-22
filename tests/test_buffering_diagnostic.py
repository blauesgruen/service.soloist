"""Focused tests for the bounded buffering health probe."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "stubs"))
sys.path.insert(0, str(ROOT / "service.soloist.native"))

from service import _check_buffering_health, _mark_buffering_state_snapshot


class FakeWebSocket:
    def __init__(self, send_result=True, cursor=10):
        self.send_result = send_result
        self.cursor = cursor
        self.commands = []

    def event_cursor(self):
        return self.cursor

    def send_command(self, command):
        self.commands.append(command)
        return self.send_result


def state(status="buffering", active=True, track="spotify:track:0123456789012345678901",
          speed=0):
    return {
        "status": status,
        "is_active": active,
        "position": {"speed": speed},
        "item": {"decorations": {"identity": {"uri": track}}},
    }


def player_state(**values):
    logs = []
    result = {"kodi_paused": False, "debug_log": logs.append}
    result.update(values)
    return result, logs


class BufferingDiagnosticTests(unittest.TestCase):
    def test_zero_buffering_state_requests_once_after_both_durations(self):
        playback = state()  # Soloist can report buffering with speed zero.
        player, _logs = player_state()
        websocket = FakeWebSocket()
        transport = {"zero_pcm_run_ms": 15000}
        _check_buffering_health(playback, player, websocket, transport, True, 100.0)
        self.assertEqual([], websocket.commands)
        _check_buffering_health(playback, player, websocket, transport, True, 130.0)
        self.assertEqual(["get_state"], websocket.commands)
        probe = player["buffering_probe"]
        self.assertEqual(10, probe["cursor"])
        self.assertEqual(130.0, probe["requested_at"])
        _check_buffering_health(playback, player, websocket, transport, True, 140.0)
        self.assertEqual(["get_state"], websocket.commands)

    def test_probe_waits_five_seconds_then_reports_missing_fresh_snapshot_once(self):
        playback = state()
        player, logs = player_state()
        websocket = FakeWebSocket()
        transport = {"zero_pcm_run_ms": 15000}
        _check_buffering_health(playback, player, websocket, transport, True, 100.0)
        _check_buffering_health(playback, player, websocket, transport, True, 130.0)
        _check_buffering_health(playback, player, websocket, transport, True, 134.9)
        self.assertEqual([], logs)
        _check_buffering_health(playback, player, websocket, transport, True, 135.0)
        self.assertEqual(1, len(logs))
        self.assertIn("kein frischer playback_state", logs[0])
        _check_buffering_health(playback, player, websocket, transport, True, 150.0)
        self.assertEqual(1, len(logs))

    def test_rejects_stale_snapshot_and_accepts_newer_full_state(self):
        playback = state()
        player, _logs = player_state()
        websocket = FakeWebSocket(cursor=10)
        transport = {"zero_pcm_run_ms": 15000}
        _check_buffering_health(playback, player, websocket, transport, True, 100.0)
        _check_buffering_health(playback, player, websocket, transport, True, 130.0)
        probe = player["buffering_probe"]
        _mark_buffering_state_snapshot(
            {"type": "playback_state", "_soloist_event_sequence": 10},
            playback, player, 131.0,
        )
        self.assertIsNone(probe["snapshot_received_at"])
        _mark_buffering_state_snapshot(
            {"type": "playback_state", "_soloist_event_sequence": 11},
            playback, player, 132.0,
        )
        self.assertEqual(132.0, probe["snapshot_received_at"])
        self.assertTrue(any("frischer playback_state" in message for message in _logs))
        _check_buffering_health(playback, player, websocket, transport, True, 140.0)
        self.assertFalse(any("kein frischer" in message for message in _logs))

    def test_guards_reset_probe_for_foreign_inactive_paused_or_nonbuffering(self):
        for playback, owned, paused in (
            (state(), False, False), (state(active=False), True, False),
            (state(), True, True), (state(status="playing"), True, False),
        ):
            player, _logs = player_state(buffering_probe={"track": "old"}, kodi_paused=paused)
            _check_buffering_health(playback, player, FakeWebSocket(),
                                    {"zero_pcm_run_ms": 30000}, owned, 200.0)
            self.assertNotIn("buffering_probe", player)

    def test_track_changed_resets_episode_even_for_same_title_identity(self):
        playback = state()
        player, _logs = player_state()
        websocket = FakeWebSocket()
        transport = {"zero_pcm_run_ms": 30000}
        _check_buffering_health(playback, player, websocket, transport, True, 100.0)
        _check_buffering_health(playback, player, websocket, transport, True, 130.0)
        _mark_buffering_state_snapshot({'type': 'track_changed'}, playback, player, 131.0)
        self.assertNotIn('buffering_probe', player)
        _check_buffering_health(playback, player, websocket, transport, True, 132.0)
        self.assertEqual(132.0, player['buffering_probe']['since'])
        self.assertEqual(['get_state'], websocket.commands)

    def test_failed_send_is_not_reported_as_success_and_is_not_retried(self):
        playback = state()
        player, logs = player_state()
        websocket = FakeWebSocket(send_result=False)
        transport = {"zero_pcm_run_ms": 15000}
        _check_buffering_health(playback, player, websocket, transport, True, 100.0)
        _check_buffering_health(playback, player, websocket, transport, True, 130.0)
        _check_buffering_health(playback, player, websocket, transport, True, 140.0)
        self.assertEqual(["get_state"], websocket.commands)
        self.assertIsNone(player["buffering_probe"]["requested_at"])
        self.assertTrue(player["buffering_probe"]["unanswered_reported"])
        self.assertIn("send_ok=false", logs[0])


if __name__ == "__main__":
    unittest.main()
