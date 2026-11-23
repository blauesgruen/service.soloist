"""Soloist start picks the package for this system and reports clear errors."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

import service  # noqa: E402
from runtime import MissingLibraryError, UnsupportedPlatformError  # noqa: E402


def elf(machine, elf_class=2):
    header = bytearray(64)
    header[:4] = b"\x7fELF"
    header[4] = elf_class
    header[5] = 1
    header[18:20] = machine.to_bytes(2, "little")
    return bytes(header)


class FakeAddon:
    def getSetting(self, name):
        return "Kodi Soloist" if name == "device_name" else ""


class StartPlatformTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = self.tmp.name
        self.binary = os.path.join(self.data, "soloist", "bin", "soloist")
        os.makedirs(os.path.dirname(self.binary))
        patches = [mock.patch.object(service, "load_api_key", return_value="key")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def start(self, allow_download=False):
        process = mock.Mock()
        process.is_running.return_value = True
        return service._start_soloist(FakeAddon(), self.data, process, mock.Mock(),
                                      mock.Mock(), allow_download=allow_download)

    def install(self, data):
        with open(self.binary, "wb") as handle:
            handle.write(data)

    def test_matching_installed_binary_is_used(self):
        self.install(elf(183))
        with mock.patch.object(service, "detect_platform", return_value="arm64"), \
                mock.patch.object(service, "install_soloist") as install:
            self.assertEqual("already_running", self.start())
        install.assert_not_called()

    def test_binary_from_other_system_counts_as_missing(self):
        self.install(elf(183))
        with mock.patch.object(service, "detect_platform", return_value="x86_64"):
            self.assertEqual("binary_missing", self.start())

    def test_download_uses_detected_package(self):
        with mock.patch.object(service, "detect_platform", return_value="arm32"), \
                mock.patch.object(service, "install_soloist",
                                  return_value=(self.binary, "1.4.0 (linux/arm)")) as install:
            self.assertEqual("already_running", self.start(allow_download=True))
        self.assertEqual("arm32", install.call_args.kwargs["platform"])

    def test_unsupported_system(self):
        with mock.patch.object(service, "detect_platform",
                               side_effect=UnsupportedPlatformError("riscv64")):
            self.assertEqual("unsupported_platform", self.start(allow_download=True))

    def test_missing_libatomic(self):
        with mock.patch.object(service, "detect_platform", return_value="arm64"), \
                mock.patch.object(service, "install_soloist",
                                  side_effect=MissingLibraryError("libatomic.so.1")):
            self.assertEqual("library_missing", self.start(allow_download=True))


if __name__ == "__main__":
    unittest.main()
