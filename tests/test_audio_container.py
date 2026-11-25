"""Decode the live container structure independently of the encoder helpers."""

import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service.soloist.native"))

from audio import MATROSKA_HEADER, RATE, _ebml_element, _pcm_cluster


def read_element(data, offset=0):
    """Read an EBML ID/size; return unknown-size segments as the remaining data."""
    def width(first):
        for length in range(1, 9):
            if first & (0x80 >> (length - 1)):
                return length
        raise ValueError("Invalid EBML variable integer")

    id_width = width(data[offset])
    element_id = int.from_bytes(data[offset:offset + id_width], "big")
    start = offset + id_width
    size_width = width(data[start])
    size = int.from_bytes(data[start:start + size_width], "big")
    size &= (1 << (7 * size_width)) - 1
    start += size_width
    end = len(data) if size == (1 << (7 * size_width)) - 1 else start + size
    if end > len(data):
        raise ValueError("Truncated EBML element")
    return element_id, data[start:end], end


def children(data):
    result = {}
    offset = 0
    while offset < len(data):
        element_id, payload, offset = read_element(data, offset)
        result[element_id] = payload
    return result


class MatroskaPcmTests(unittest.TestCase):
    def test_header_declares_one_uncompressed_audio_track_without_duration(self):
        element_id, ebml, end = read_element(MATROSKA_HEADER)
        self.assertEqual(0x1A45DFA3, element_id)
        self.assertEqual(b"matroska", children(ebml)[0x4282])
        element_id, segment, end = read_element(MATROSKA_HEADER, end)
        self.assertEqual(0x18538067, element_id)
        self.assertEqual(len(MATROSKA_HEADER), end)
        segment = children(segment)
        info = children(segment[0x1549A966])
        self.assertEqual(1000, int.from_bytes(info[0x2AD7B1], "big"))
        self.assertNotIn(0x4489, info)  # no invented duration
        tracks = children(segment[0x1654AE6B])
        self.assertEqual([0xAE], list(tracks))
        track = children(tracks[0xAE])
        self.assertEqual(1, int.from_bytes(track[0xD7], "big"))
        self.assertEqual(2, int.from_bytes(track[0x83], "big"))
        self.assertEqual(b"A_PCM/INT/LIT", track[0x86])
        audio = children(track[0xE1])
        self.assertEqual(float(RATE), struct.unpack(">d", audio[0xB5])[0])
        self.assertEqual(2, int.from_bytes(audio[0x9F], "big"))
        self.assertEqual(16, int.from_bytes(audio[0x6264], "big"))

    def test_size_boundaries_do_not_encode_unknown_element_sizes(self):
        for size in (0, 126, 127, 128, 16382, 16383, 32768):
            payload = b"x" * size
            encoded = _ebml_element(0xA3, payload)
            element_id, decoded, end = read_element(encoded)
            self.assertEqual(0xA3, element_id)
            self.assertEqual(payload, decoded)
            self.assertEqual(len(encoded), end)
            if size in (127, 16383):
                self.assertGreater(len(encoded) - size, 2 if size == 127 else 3)

    def test_pcm_bytes_and_channel_order_survive_timestamped_blocks(self):
        payload = struct.pack("<4h", -32768, 32767, 0, -1) * 160
        for frames_sent in (0, 320, 1280, RATE * 60 * 60 * 12 + 320):
            encoded = _pcm_cluster(payload, frames_sent)
            element_id, cluster, end = read_element(encoded)
            self.assertEqual(0x1F43B675, element_id)
            self.assertEqual(len(encoded), end)
            cluster = children(cluster)
            self.assertEqual(frames_sent * 1000000 // RATE,
                             int.from_bytes(cluster[0xE7], "big"))
            group = children(cluster[0xA0])
            self.assertNotIn(0xFB, group)  # no dependency on a prior block
            block = group[0xA1]
            self.assertEqual(b"\x81\x00\x00\x00", block[:4])
            self.assertEqual(payload, block[4:])

    def test_timestamp_uses_total_frames_including_silence_without_rounding_drift(self):
        frames_sent = 0
        for frames in (320, 960, 320, 960, 320):
            _, cluster, _ = read_element(_pcm_cluster(b"\x00" * (frames * 4), frames_sent))
            timestamp = int.from_bytes(children(cluster)[0xE7], "big")
            self.assertLessEqual(timestamp, frames_sent * 1000000 / RATE)
            self.assertLess(frames_sent * 1000000 / RATE - timestamp, 1)
            duration = int.from_bytes(children(children(cluster)[0xA0])[0x9B], "big")
            self.assertEqual((frames_sent + frames) * 1000000 // RATE,
                             timestamp + duration)
            frames_sent += frames

    def test_incomplete_stereo_frames_are_rejected(self):
        for payload in (b"", b"\x00", b"\x00\x00", b"\x00" * 5):
            with self.assertRaises(ValueError):
                _pcm_cluster(payload, 0)


if __name__ == "__main__":
    unittest.main()




class SampleRateTests(unittest.TestCase):
    def test_audio_path_runs_at_spotifys_44_1_khz(self):
        # Null sink, RTP sender and the Matroska header (checked above) take RATE.
        self.assertEqual(44100, RATE)
