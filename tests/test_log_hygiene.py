"""Compact diagnostics: healthy flow stays quiet, anomalies stay visible."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "stubs"))
sys.path.insert(0, str(ROOT / "service.soloist.native"))

import audio  # noqa: E402
from soloist_process import SoloistProcess  # noqa: E402


def counters(**overrides):
    base = {
        "received": 0, "max_receive_gap_ms": 15, "last_loss_arrival_gap_ms": 0,
        "last_loss_sequence_delta": 0, "last_loss_timestamp_delta": 0,
        "kernel_drops": 0, "kernel_age_ms": 2, "last_loss_kernel_age_ms": "unbekannt",
        "kernel_invalid": 0, "kernel_truncated": 0, "nonzero": 0, "zero": 0,
        "packet_age_ms": 0,
    }
    base.update(overrides)
    return base


class TcpFlowAnomalyTests(unittest.TestCase):
    def test_healthy_flow_is_not_an_anomaly(self):
        self.assertIsNone(audio._tcp_flow_anomaly(
            counters(), counters(received=751, nonzero=661, zero=90), 5.0, 0))

    def test_missing_packets_silence_and_kernel_drops_are_named(self):
        reason = audio._tcp_flow_anomaly(
            counters(), counters(received=10, packet_age_ms=4000, kernel_drops=3), 5.0, 960)
        for part in ("RTP-Paketrate=2/s", "letztes_RTP_vor=4000ms",
                     "Stillefüllung=960B", "Kernel_verworfen=3"):
            self.assertIn(part, reason)

    def test_new_rtp_gap_is_named(self):
        reason = audio._tcp_flow_anomaly(
            counters(), counters(received=751, last_loss_sequence_delta=4,
                                 max_receive_gap_ms=180), 5.0, 0)
        self.assertIn("RTP-Lücke=4", reason)
        self.assertIn("größte_Empfangspause=180", reason)


class SdkLineCleanupTests(unittest.TestCase):
    def test_colour_codes_clock_and_padding_are_removed(self):
        raw = ("16:51:31.758 I [f:41                            ] onAudioStarted: "
               "stp 0x7f, active audio count 1\x1b[0m")
        self.assertEqual("I [f:41] onAudioStarted: stp 0x7f, active audio count 1",
                         SoloistProcess._clean_sdk_line(raw))

    def test_escape_remnant_without_esc_is_removed(self):
        self.assertEqual("E [f:7] failed", SoloistProcess._clean_sdk_line("E [f:7   ] failed[0m"))


if __name__ == "__main__":
    unittest.main()
