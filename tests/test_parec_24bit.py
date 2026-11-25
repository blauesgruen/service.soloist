"""24-bit path: parec records the monitor, Kodi gets 24-bit Matroska PCM."""

import json
import os
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / "service.soloist.native"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent / "stubs"))

import audio  # noqa: E402
from audio import PAREC_SAMPLE_BYTES, PulseRtpAudio, _pcm_cluster, matroska_header  # noqa: E402
from test_audio_container import children, read_element  # noqa: E402


def header_bit_depth(header):
    _, _, end = read_element(header)
    _, segment, _ = read_element(header, end)
    track = children(children(children(segment)[0x1654AE6B])[0xAE])
    return int.from_bytes(children(track[0xE1])[0x6264], "big")


class FormatTests(unittest.TestCase):
    def test_header_bit_depth_follows_transport(self):
        self.assertEqual(16, header_bit_depth(matroska_header(16)))
        self.assertEqual(24, header_bit_depth(matroska_header(24)))
        self.assertEqual(audio.MATROSKA_HEADER, matroska_header(16))

    def test_24_bit_cluster_timing(self):
        frames = 441  # 10 ms
        payload = b"\x01" * (frames * 2 * PAREC_SAMPLE_BYTES)
        cluster = _pcm_cluster(payload, 0, PAREC_SAMPLE_BYTES)
        self.assertIn(payload, cluster)
        with self.assertRaises(ValueError):
            _pcm_cluster(payload[:-1], 0, PAREC_SAMPLE_BYTES)

    def test_instance_rates(self):
        owner = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None)
        self.assertEqual(176400, owner.bytes_per_second)
        owner.sample_bytes = PAREC_SAMPLE_BYTES
        self.assertEqual(264600, owner.bytes_per_second)
        self.assertEqual(264600 // 50, len(owner.silence_chunk))


class SetupTests(unittest.TestCase):
    def run_setup(self, parec):
        calls = []

        def runner(arguments, **kwargs):
            calls.append(arguments)
            if arguments[:2] == ["parec", "--version"]:
                return SimpleNamespace(returncode=0 if parec else 1, stdout="")
            if arguments[1:2] == ["get-default-sink"]:
                return SimpleNamespace(returncode=0, stdout="alsa_output")
            if arguments[1:2] == ["load-module"]:
                return SimpleNamespace(returncode=0, stdout=str(20 + len(calls)))
            if "--format=json" in arguments:
                return SimpleNamespace(returncode=0, stdout="[]")
            return SimpleNamespace(returncode=0, stdout="")
        owner = PulseRtpAudio(tempfile.mkdtemp(), lambda m: None, runner=runner)
        transports = []
        owner._start_transport = lambda: transports.append(
            (owner.transport, [c[2] for c in calls if c[1:2] == ["load-module"]]))
        owner._sink_names = lambda: ["alsa_output", owner.sink_name]
        with mock.patch.object(audio.shutil, "which", return_value="/usr/bin/parec"):
            owner.setup()
        return owner, calls, transports

    def test_parec_mode_loads_only_the_sink_and_starts_after_it(self):
        owner, calls, transports = self.run_setup(parec=True)
        modules = [c[2] for c in calls if c[1:2] == ["load-module"]]
        self.assertEqual(["module-null-sink"], modules)
        self.assertEqual([("parec", ["module-null-sink"])], transports)
        self.assertIsNone(owner.port)
        self.assertFalse(any(c[1:2] == ["set-source-output-volume"] for c in calls))

    def test_rtp_fallback_without_working_parec(self):
        owner, calls, transports = self.run_setup(parec=False)
        modules = [c[2] for c in calls if c[1:2] == ["load-module"]]
        self.assertEqual(["module-null-sink", "module-rtp-send"], modules)
        self.assertEqual("rtp", transports[0][0])
        self.assertEqual([], transports[0][1])  # RTP transport starts before the modules


FAKE_PAREC = r'''#!/usr/bin/env python3
import sys, os, time
args = sys.argv[1:]
if args == ["--version"]:
    print("parec 17.0"); sys.exit(0)
log = os.environ["FAKE_PAREC_LOG"]
open(log, "w").write("\n".join(args))
open(log + ".count", "a").write("x\n")
if os.environ.get("FAKE_PAREC_SHORT"):
    sys.stdout.buffer.write(bytes(6 * 441)); sys.stdout.flush(); sys.exit(1)
frame = bytes([0x01, 0x02, 0x03, 0xfd, 0xfe, 0xff])  # L=0x030201, R=0xfffefd
out = sys.stdout.buffer
for _ in range(200):
    out.write(frame * 441)  # 10 ms
    out.flush()
    time.sleep(0.005)
'''


class WorkerIntegrationTests(unittest.TestCase):
    def test_worker_streams_24_bit_matroska_from_parec(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = os.path.join(tmp, "parec")
            with open(fake, "w") as handle:
                handle.write(FAKE_PAREC)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ.get("PATH", ""),
                       FAKE_PAREC_LOG=os.path.join(tmp, "args"))
            worker = subprocess.Popen(
                [sys.executable, "-I", "-B", "-u", str(ROOT / "audio_worker.py"),
                 "--parec-source", "soloist_native_1_2.monitor"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            try:
                ready = json.loads(worker.stdout.readline())
                self.assertEqual("ready", ready["type"])
                self.assertIsNone(ready["rtp_port"])
                host, port = ready["url"][len("tcp://"):].split("?")[0].split(":")
                worker.stdin.write(b'{"id":1,"op":"playback","enabled":true}\n')
                worker.stdin.flush()
                time.sleep(0.2)
                data = b""
                with socket.create_connection((host, int(port)), timeout=3) as reader:
                    deadline = time.monotonic() + 3
                    while len(data) < 40000 and time.monotonic() < deadline:
                        chunk = reader.recv(65536)
                        if not chunk:
                            break
                        data += chunk
                header = matroska_header(24)
                self.assertTrue(data.startswith(header))
                self.assertEqual(24, header_bit_depth(data[:len(header)]))
                self.assertIn(bytes([0x01, 0x02, 0x03, 0xfd, 0xfe, 0xff]) * 50, data)
                time.sleep(0.6)  # several health checks/snapshots in parec mode
                self.assertIsNone(worker.poll())
                with open(os.path.join(tmp, "args")) as handle:
                    args = handle.read().split("\n")
                self.assertIn("--device=soloist_native_1_2.monitor", args)
                self.assertIn("--format=s24le", args)
                self.assertIn("--rate=44100", args)
                self.assertIn("--volume=65536", args)
            finally:
                try:
                    worker.stdin.write(b'{"id":2,"op":"shutdown"}\n')
                    worker.stdin.flush()
                except OSError:
                    pass
                try:
                    worker.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    worker.kill()
                for pipe in (worker.stdin, worker.stdout, worker.stderr):
                    pipe.close()

    def test_worker_restarts_parec_after_it_exits(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = os.path.join(tmp, "parec")
            with open(fake, "w") as handle:
                handle.write(FAKE_PAREC)
            os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
            log = os.path.join(tmp, "args")
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ.get("PATH", ""),
                       FAKE_PAREC_LOG=log, FAKE_PAREC_SHORT="1")
            worker = subprocess.Popen(
                [sys.executable, "-I", "-B", "-u", str(ROOT / "audio_worker.py"),
                 "--parec-source", "s.monitor"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
            try:
                self.assertEqual("ready", json.loads(worker.stdout.readline())["type"])
                time.sleep(2.0)
                with open(log + ".count") as handle:
                    self.assertGreaterEqual(len(handle.read().split()), 2)
                self.assertIsNone(worker.poll())  # the worker itself keeps running
            finally:
                worker.kill()
                worker.wait(timeout=5)
                for pipe in (worker.stdin, worker.stdout, worker.stderr):
                    pipe.close()

    def test_worker_rejects_unsafe_source_names(self):
        sys.path.insert(0, str(ROOT))
        import audio_worker
        with self.assertRaises(ValueError):
            audio_worker._parse_port(["w", "--parec-source", "x;rm -rf /"])
        self.assertEqual("a_b.monitor", audio_worker._parse_port(["w", "--parec-source", "a_b.monitor"]))


if __name__ == "__main__":
    unittest.main()


class DiagnosticRateTests(unittest.TestCase):
    def test_parec_read_rate_is_not_an_anomaly(self):
        from test_log_hygiene import counters
        previous = counters()
        current = counters(received=250)  # 50 reads/s over 5 s
        self.assertIn("RTP-Paketrate", audio._tcp_flow_anomaly(previous, current, 5.0, 0) or "")
        self.assertNotIn("RTP-Paketrate", audio._tcp_flow_anomaly(
            previous, current, 5.0, 0, audio.PAREC_DIAGNOSTIC_MIN_READ_RATE) or "")
