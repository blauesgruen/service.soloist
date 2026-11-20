"""Kernel receive metadata must remain optional and preserve the RTP payload."""

import collections
import errno
import socket
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service.soloist.native"))
from audio import PulseRtpAudio, _decode_udp_ancillary


class UdpDiagnosticsTests(unittest.TestCase):
    def test_socket_loss_count_and_kernel_age_are_decoded_independently(self):
        ancillary = [(socket.SOL_SOCKET, 40, struct.pack("=I", 37)),
                     (socket.SOL_SOCKET, 35, struct.pack("@ll", 10, 250000000))]
        self.assertEqual((37, 750, 0), _decode_udp_ancillary(
            ancillary, 40, 35, 11000000000))
        self.assertEqual((None, None, 0), _decode_udp_ancillary([], None, None, 0))

    def test_time64_and_invalid_or_adjusted_timestamps_do_not_corrupt_audio(self):
        self.assertEqual((None, 1, 0), _decode_udp_ancillary(
            [(socket.SOL_SOCKET, 64, struct.pack("=qq", 10, 0))],
            40, 64, 10001000000))
        self.assertEqual((None, None, 2), _decode_udp_ancillary(
            [(socket.SOL_SOCKET, 40, b"x"),
             (socket.SOL_SOCKET, 35, struct.pack("@ll", 20, 0))],
            40, 35, 10000000000))  # clock moved backwards: no invented age

    def test_recvmsg_and_recvfrom_fallback_forward_identical_pcm(self):
        payload = struct.pack(">4h", -32768, 32767, 0, -1)
        packet = struct.pack("!BBHII", 0x80, 96, 1, 320, 99) + payload
        for metadata in (True, False):
            with tempfile.TemporaryDirectory() as data_dir:
                audio = PulseRtpAudio(data_dir, lambda message: None)
                state = {"queue": collections.deque(), "bytes": 0, "dropped_bytes": 0}
                audio._tcp_client_queues[object()] = state

                class Receiver:
                    def recvmsg(self, size, control_size):
                        audio._rtp_stop.set()
                        return (packet,
                                [(socket.SOL_SOCKET, 40, struct.pack("=I", 17)),
                                 (socket.SOL_SOCKET, 35, struct.pack("@ll", 10, 0))],
                                0, ("127.0.0.1", 12345))

                    def recvfrom(self, size):
                        audio._rtp_stop.set()
                        return packet, ("127.0.0.1", 12345)

                audio._rtp_receiver = Receiver()
                if metadata:
                    audio._udp_drop_type = 40
                    audio._udp_timestamp_type = 35
                    audio._rtp_stats["kernel_dropped_packets"] = 0
                with patch("audio.time.time_ns", return_value=10250000000):
                    audio._rtp_relay_loop()
                self.assertEqual([struct.pack("<4h", -32768, 32767, 0, -1)],
                                 list(state["queue"]))
                self.assertEqual(1, audio._rtp_stats["received"])
                self.assertEqual(17 if metadata else None,
                                 audio._rtp_stats["kernel_dropped_packets"])
                self.assertEqual(250 if metadata else None,
                                 audio._rtp_stats["max_kernel_queue_age_ms"])

    def test_unsupported_kernel_options_leave_receive_fallback_and_buffer_untouched(self):
        options = []

        class Receiver:
            def bind(self, address):
                pass

            def settimeout(self, value):
                pass

            def setsockopt(self, level, option, value):
                options.append(option)
                raise OSError(errno.ENOPROTOOPT, "Not supported")

            def getsockopt(self, level, option):
                return 212992

            def recvmsg(self, *args):
                raise AssertionError("No receive thread should run in this configuration test")

        with tempfile.TemporaryDirectory() as data_dir:
            logs = []
            audio = PulseRtpAudio(data_dir, logs.append)
            audio.port = 40000
            with patch("audio.socket.socket", return_value=Receiver()), patch(
                "audio.threading.Thread", return_value=SimpleNamespace(start=lambda: None)
            ):
                audio._start_rtp_relay()
            self.assertIsNone(audio._udp_drop_type)
            self.assertIsNone(audio._udp_timestamp_type)
            self.assertEqual(212992, audio._udp_receive_buffer)
            self.assertNotIn(socket.SO_RCVBUF, options)
            self.assertTrue(any("nicht verfügbar" in line for line in logs))


if __name__ == "__main__":
    unittest.main()
