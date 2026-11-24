"""libatomic from Debian for systems without it (LibreELEC 64-bit)."""

import hashlib
import io
import os
import sys
import tarfile
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import runtime  # noqa: E402
from test_soloist_runtime import FakeResponse, make_archive, make_elf  # noqa: E402

LIB = b"\x7fELF-fake-libatomic"


def make_deb(library=LIB, triplet="aarch64-linux-gnu", compression="gz"):
    tar_buffer = io.BytesIO()
    with tarfile.open(fileobj=tar_buffer, mode="w:" + compression) as archive:
        info = tarfile.TarInfo("./usr/lib/{}/libatomic.so.1.2.0".format(triplet))
        info.size = len(library)
        archive.addfile(info, io.BytesIO(library))
    data = tar_buffer.getvalue()

    def member(name, body):
        header = "{:<16}{:<12}{:<6}{:<6}{:<8}{:<10}`\n".format(
            name, 0, 0, 0, 100644, len(body)).encode()
        return header + body + (b"\n" if len(body) % 2 else b"")
    return b"!<arch>\n" + member("debian-binary", b"2.0\n") + member(
        "control.tar.gz", b"x") + member("data.tar." + compression, data)


class Opener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.urls = []

    def __call__(self, request, timeout, context):
        self.urls.append(request.full_url)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class LibatomicTests(unittest.TestCase):
    def setUp(self):
        self.deb = make_deb()
        spec = dict(runtime.LIBATOMIC_PACKAGES["arm64"],
                    deb_sha256=hashlib.sha256(self.deb).hexdigest(),
                    lib_sha256=hashlib.sha256(LIB).hexdigest())
        patch = mock.patch.dict(runtime.LIBATOMIC_PACKAGES, {"arm64": spec})
        patch.start()
        self.addCleanup(patch.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.join(tmp.name, "soloist")

    def test_installs_verified_library_for_soloist_only(self):
        opener = Opener([FakeResponse(self.deb)])
        path = runtime.install_libatomic(self.root, "arm64", opener=opener)
        with open(path, "rb") as handle:
            self.assertEqual(LIB, handle.read())
        self.assertIn("deb.debian.org", opener.urls[0])
        environment = runtime.soloist_environment(self.root, {"LD_LIBRARY_PATH": "/usr/lib"})
        self.assertEqual(os.path.join(self.root, "lib") + ":/usr/lib",
                         environment["LD_LIBRARY_PATH"])

    def test_falls_back_to_snapshot_archive(self):
        opener = Opener([OSError("gone"), FakeResponse(self.deb)])
        runtime.install_libatomic(self.root, "arm64", opener=opener)
        self.assertIn("snapshot.debian.org/file/", opener.urls[1])

    def test_rejects_wrong_checksum(self):
        opener = Opener([FakeResponse(make_deb(b"other")), FakeResponse(make_deb(b"other"))])
        with self.assertRaises(runtime.SoloistRuntimeError):
            runtime.install_libatomic(self.root, "arm64", opener=opener)
        self.assertFalse(os.path.exists(os.path.join(self.root, "lib", "libatomic.so.1")))

    def test_environment_unchanged_without_own_library(self):
        self.assertNotIn("LD_LIBRARY_PATH", runtime.soloist_environment(self.root, {}))

    def test_xz_without_lzma_uses_xzcat(self):
        calls = []

        def runner(command, **kwargs):
            calls.append(command)
            return SimpleNamespace(returncode=0, stdout=b"plain")
        with mock.patch.dict(sys.modules, {"lzma": None}):
            self.assertEqual(b"plain", runtime._xz_decompress(b"xz", runner))
        self.assertEqual(["xzcat"], calls[0])

    def test_soloist_install_fetches_libatomic_and_retries(self):
        archive = make_archive(binary=make_elf(183, 2))
        library_opener = Opener([FakeResponse(self.deb)])
        missing = ("x: error while loading shared libraries: libatomic.so.1: "
                   "cannot open shared object file")
        calls = []

        def runner(arguments, **kwargs):
            calls.append((kwargs.get("env") or {}).get("LD_LIBRARY_PATH"))
            if len(calls) == 1:
                return SimpleNamespace(returncode=127, stdout=missing)
            return SimpleNamespace(returncode=0, stdout="soloist 1.4.0.9 (20261124) (linux/aarch64)")
        data_dir = os.path.dirname(self.root)
        _, version = runtime.install_soloist(
            data_dir, opener=lambda *a, **k: FakeResponse(archive), runner=runner,
            platform="arm64", library_opener=library_opener)
        self.assertIn("linux/aarch64", version)
        self.assertIsNone(calls[0])
        self.assertTrue(calls[1].startswith(os.path.join(self.root, "lib")))

    def test_soloist_install_reports_missing_library_when_download_fails(self):
        archive = make_archive(binary=make_elf(183, 2))
        missing = "x: error while loading shared libraries: libatomic.so.1: cannot open"
        with self.assertRaises(runtime.MissingLibraryError):
            runtime.install_soloist(
                os.path.dirname(self.root), opener=lambda *a, **k: FakeResponse(archive),
                runner=lambda *a, **k: SimpleNamespace(returncode=127, stdout=missing),
                platform="arm64", library_opener=Opener([OSError("x"), OSError("y")]))


if __name__ == "__main__":
    unittest.main()


class ExistingInstallTests(unittest.TestCase):
    """Soloist installed before 0.3.83 on 64-bit LibreELEC gets libatomic at start."""

    def setUp(self):
        import service
        from soloist_update import SoloistUpdater
        self.service = service
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = tmp.name
        self.binary = os.path.join(self.data, "soloist", "bin", "soloist")
        os.makedirs(os.path.dirname(self.binary))
        with open(self.binary, "wb") as handle:
            handle.write(make_elf(183, 2))
        self.updater = SoloistUpdater(self.data, lambda message: None)
        for patch in (mock.patch.object(service, "load_api_key", return_value="key"),
                      mock.patch.object(service, "detect_platform", return_value="arm64")):
            patch.start()
            self.addCleanup(patch.stop)

    def start(self, versions, repair=None):
        process = mock.Mock()
        process.is_running.return_value = False
        process.start.return_value = "start_failed"
        addon = mock.Mock(**{"getSetting.return_value": "Kodi Soloist"})
        audio = mock.Mock(**{"availability.return_value": None})
        with mock.patch.object(self.service, "installed_version", side_effect=versions), \
                mock.patch.object(self.service, "install_libatomic",
                                  side_effect=repair) as install:
            code = self.service._start_soloist(addon, self.data, process, audio, mock.Mock(),
                                               updater=self.updater)
        return code, install, process

    def test_missing_libatomic_is_fetched_before_start(self):
        code, install, process = self.start(
            [runtime.MissingLibraryError("libatomic.so.1"),
             "soloist 1.4.0.9 build 1 (20261124) (linux/aarch64)"])
        install.assert_called_once_with(os.path.join(self.data, "soloist"), "arm64")
        process.start.assert_called_once()
        self.assertEqual("start_failed", code)  # from the mocked process, not the library

    def test_failed_fetch_reports_library_missing(self):
        code, _, process = self.start(
            [runtime.MissingLibraryError("libatomic.so.1")],
            repair=runtime.SoloistRuntimeError("offline"))
        self.assertEqual("library_missing", code)
        process.start.assert_not_called()
