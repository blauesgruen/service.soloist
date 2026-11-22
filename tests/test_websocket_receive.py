"""Focused receive framing tests for the local Soloist WebSocket client."""

import select
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "service.soloist.native"))

from soloist_websocket import SoloistWebSocket


class ScriptedSocket:
    def __init__(self, reads=()):
        self.reads = list(reads)
        self.sent = []

    def recv(self, _size):
        if not self.reads:
            raise AssertionError("unexpected recv")
        result = self.reads.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result

    def sendall(self, payload):
        self.sent.append(payload)


class WebSocketReceiveTests(unittest.TestCase):
    def test_idle_timeout_before_first_header_byte_is_retryable(self):
        connection = ScriptedSocket([socket.timeout()])
        with self.assertRaises(socket.timeout):
            SoloistWebSocket._receive_message(connection)

    def test_split_header_and_payload_are_accumulated(self):
        connection = ScriptedSocket([b"\x81", b"\x03", b"a", b"bc"])
        self.assertEqual((0x1, b"abc"), SoloistWebSocket._receive_message(connection))

    def test_timeout_after_first_header_byte_is_connection_error(self):
        connection = ScriptedSocket([b"\x81", socket.timeout()])
        with self.assertRaisesRegex(ConnectionError, "part of it"):
            SoloistWebSocket._receive_message(connection)

    def test_timeout_in_extended_length_is_connection_error(self):
        connection = ScriptedSocket([b"\x82", b"\xFE", b"\x00", socket.timeout()])
        with self.assertRaisesRegex(ConnectionError, "part of it"):
            SoloistWebSocket._receive_message(connection)

    def test_extended_length_frame_is_received_completely(self):
        payload = b"x" * 126
        connection = ScriptedSocket([b"\x82", b"\x7E", b"\x00", b"\x7E", payload])
        self.assertEqual((0x2, payload), SoloistWebSocket._receive_message(connection))

    def test_timeout_in_payload_is_connection_error(self):
        connection = ScriptedSocket([b"\x81", b"\x02", b"x", socket.timeout()])
        with self.assertRaisesRegex(ConnectionError, "part of it"):
            SoloistWebSocket._receive_message(connection)

    def test_fragmented_message_with_continuation_is_joined(self):
        connection = ScriptedSocket([
            b"\x01", b"\x02", b"he",
            b"\x80", b"\x03", b"llo",
        ])
        self.assertEqual((0x1, b"hello"), SoloistWebSocket._receive_message(connection))

    def test_interleaved_pong_in_fragmented_message_reaches_handler(self):
        connection = ScriptedSocket([
            b"\x01", b"\x01", b"h",
            b"\x8A", b"\x05", b"nonce",
            b"\x80", b"\x01", b"i",
        ])
        observed = []
        result = SoloistWebSocket._receive_message(
            connection,
            continuation_frame_handler=lambda opcode, payload: observed.append(
                (opcode, payload)
            ),
        )
        self.assertEqual((0x1, b"hi"), result)
        self.assertIn((0xA, b"nonce"), observed)

    def test_timeout_waiting_for_continuation_reconnects(self):
        connection = ScriptedSocket([b"\x01", b"\x01", b"h", socket.timeout()])
        with self.assertRaisesRegex(ConnectionError, "continuation timed out"):
            SoloistWebSocket._receive_message(connection)

    @staticmethod
    def decode_client_frame(frame):
        first, second = frame[:2]
        length = second & 0x7F
        offset = 2
        if length == 126:
            length = int.from_bytes(frame[offset:offset + 2], "big")
            offset += 2
        elif length == 127:
            length = int.from_bytes(frame[offset:offset + 8], "big")
            offset += 8
        mask = frame[offset:offset + 4]
        offset += 4
        payload = frame[offset:offset + length]
        payload = bytes(value ^ mask[index % 4] for index, value in enumerate(payload))
        return first & 0x0F, payload, bool(second & 0x80)

    def test_idle_for_ten_seconds_sends_one_masked_ping(self):
        connection = ScriptedSocket()
        with patch("soloist_websocket.os.urandom", side_effect=[b"12345678", b"mask"]):
            pending, sent_at = SoloistWebSocket._heartbeat_tick(
                connection, 100.0, None, None, now=110.0
            )
            pending, sent_at = SoloistWebSocket._heartbeat_tick(
                connection, 100.0, pending, sent_at, now=111.0
            )
        self.assertEqual(b"12345678", pending)
        self.assertEqual(110.0, sent_at)
        self.assertEqual(1, len(connection.sent))
        self.assertEqual(
            (0x9, b"12345678", True),
            self.decode_client_frame(connection.sent[0]),
        )

    def test_matching_pong_clears_pending_ping(self):
        self.assertEqual(
            (None, None),
            SoloistWebSocket._heartbeat_frame_received(0xA, b"nonce", b"nonce", 10.0, now=14.9),
        )

    def test_wrong_pong_does_not_clear_pending_ping(self):
        self.assertEqual(
            (b"nonce", 10.0),
            SoloistWebSocket._heartbeat_frame_received(0xA, b"other", b"nonce", 10.0, now=12.0),
        )

    def test_expired_pong_deadline_raises_transportunresponsive_reason(self):
        with self.assertRaisesRegex(ConnectionError, "heartbeat pong timeout"):
            SoloistWebSocket._heartbeat_tick(
                ScriptedSocket(), 0.0, b"nonce", 10.0, now=15.0
            )

    def test_non_pong_frame_does_not_extend_expired_pong_deadline(self):
        with self.assertRaisesRegex(ConnectionError, "heartbeat pong timeout"):
            SoloistWebSocket._heartbeat_frame_received(
                0x0, b"more-data", b"nonce", 10.0, now=15.0
            )

    def test_incoming_ping_is_answered_with_masked_pong(self):
        connection = ScriptedSocket()
        with patch("soloist_websocket.os.urandom", return_value=b"mask"):
            SoloistWebSocket._reply_to_ping(connection, b"peer-nonce")
        self.assertEqual(
            (0xA, b"peer-nonce", True),
            self.decode_client_frame(connection.sent[0]),
        )

    def test_socketpair_fragmented_header_and_payload(self):
        receiver, sender = socket.socketpair()
        receiver.settimeout(1)

        def send_parts():
            for part in (b"\x81", b"\x05", b"hel", b"lo"):
                sender.sendall(part)

        sender_thread = threading.Thread(target=send_parts)
        try:
            sender_thread.start()
            self.assertEqual((0x1, b"hello"), SoloistWebSocket._receive_message(receiver))
            sender_thread.join(timeout=1)
        finally:
            sender.close()
            receiver.close()

    def test_socketpair_timeout_after_partial_frame_requires_reconnect(self):
        receiver, sender = socket.socketpair()
        receiver.settimeout(0.05)
        try:
            sender.sendall(b"\x81")
            with self.assertRaisesRegex(ConnectionError, "part of it"):
                SoloistWebSocket._receive_message(receiver)
        finally:
            sender.close()
            receiver.close()

    def test_queued_command_wakes_idle_socket_wait(self):
        client = SoloistWebSocket("unused", lambda _message: None)
        receiver, sender = socket.socketpair()
        entered_select = threading.Event()
        result = []
        real_select = select.select

        def observe_blocking_select(*args):
            entered_select.set()
            return real_select(*args)

        try:
            client._open_command_wakeup()
            client.connection_ready.set()
            with patch(
                "soloist_websocket.select.select",
                side_effect=observe_blocking_select,
            ):
                waiter = threading.Thread(
                    target=lambda: result.append(
                        client._wait_for_socket_or_command(receiver, 10.0)
                    ),
                    daemon=True,
                )
                waiter.start()
                self.assertTrue(entered_select.wait(1.0))
                self.assertTrue(client.send_command("play"))
                waiter.join(timeout=1.0)
            self.assertFalse(waiter.is_alive())
            self.assertEqual([False], result)
            self.assertFalse(client.commands.empty())
            with self.assertRaises(BlockingIOError):
                client._command_wakeup.recv(1)
        finally:
            client.stop()
            sender.close()
            receiver.close()

    def test_command_wakeup_precedes_simultaneously_readable_frame(self):
        client = SoloistWebSocket("unused", lambda _message: None)
        receiver, sender = socket.socketpair()
        try:
            client._open_command_wakeup()
            client.connection_ready.set()
            sender.sendall(b"frame")
            self.assertTrue(client.send_command("pause"))
            self.assertFalse(client._wait_for_socket_or_command(receiver, 1.0))
            self.assertEqual(b"frame", receiver.recv(5))
            self.assertFalse(client.commands.empty())
        finally:
            client.stop()
            sender.close()
            receiver.close()

    def test_stop_wakes_idle_socket_wait(self):
        client = SoloistWebSocket("unused", lambda _message: None)
        receiver, sender = socket.socketpair()
        entered_select = threading.Event()
        result = []
        real_select = select.select

        def observe_blocking_select(*args):
            entered_select.set()
            return real_select(*args)

        try:
            client._open_command_wakeup()
            with patch(
                "soloist_websocket.select.select",
                side_effect=observe_blocking_select,
            ):
                waiter = threading.Thread(
                    target=lambda: result.append(
                        client._wait_for_socket_or_command(receiver, 10.0)
                    ),
                    daemon=True,
                )
                waiter.start()
                self.assertTrue(entered_select.wait(1.0))
                client.stop()
                waiter.join(timeout=1.0)
            self.assertFalse(waiter.is_alive())
            self.assertEqual([False], result)
        finally:
            client.stop()
            sender.close()
            receiver.close()

    def test_idle_wait_blocks_again_after_wakeup_is_drained(self):
        client = SoloistWebSocket("unused", lambda _message: None)
        receiver, sender = socket.socketpair()
        try:
            client._open_command_wakeup()
            client._wake_command_receiver()
            self.assertFalse(client._wait_for_socket_or_command(receiver, 0.01))
            with self.assertRaises(BlockingIOError):
                client._command_wakeup.recv(1)

            with patch("soloist_websocket.select.select", wraps=select.select) as wait:
                self.assertFalse(client._wait_for_socket_or_command(receiver, 0.01))
            wait.assert_called_once()
            self.assertEqual(0.01, wait.call_args.args[3])
        finally:
            client.stop()
            sender.close()
            receiver.close()

    def test_broken_command_wakeup_is_logged(self):
        logs = []
        client = SoloistWebSocket("unused", logs.append)
        client._open_command_wakeup()
        client.connection_ready.set()
        client._command_wakeup_writer.close()
        try:
            self.assertTrue(client.send_command("play"))
            self.assertTrue(any("Command-Wakeup fehlgeschlagen" in line for line in logs))
        finally:
            client.stop()

    def test_start_stop_start_recreates_and_closes_wakeup_pair(self):
        client = SoloistWebSocket("unused", lambda _message: None)
        run_started = threading.Event()

        def wait_for_stop():
            run_started.set()
            client.stop_event.wait(5.0)

        with patch.object(client, "_run", side_effect=wait_for_stop):
            client.start()
            self.assertTrue(run_started.wait(1.0))
            first_wakeup = client._command_wakeup
            self.assertTrue(client.stop())
            self.assertEqual(-1, first_wakeup.fileno())

            run_started.clear()
            client.start()
            self.assertTrue(run_started.wait(1.0))
            second_wakeup = client._command_wakeup
            self.assertIsNot(first_wakeup, second_wakeup)
            self.assertTrue(client.stop())
            self.assertEqual(-1, second_wakeup.fileno())

    def test_timed_out_stop_keeps_wakeup_open_until_thread_exits(self):
        client = SoloistWebSocket("unused", lambda _message: None)
        run_started = threading.Event()
        release_thread = threading.Event()

        def blocked_run():
            run_started.set()
            release_thread.wait(5.0)

        try:
            with patch.object(client, "_run", side_effect=blocked_run):
                client.start()
                self.assertTrue(run_started.wait(1.0))
                wakeup = client._command_wakeup
                self.assertFalse(client.stop(timeout=0.01))
                self.assertGreaterEqual(wakeup.fileno(), 0)
                release_thread.set()
                client.thread.join(timeout=1.0)
                self.assertTrue(client.stop())
                self.assertEqual(-1, wakeup.fileno())
        finally:
            release_thread.set()
            client.stop()


if __name__ == "__main__":
    unittest.main()
