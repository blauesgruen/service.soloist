"""The API key reaches Soloist via setup-api-key, not the command line (0.3.100)."""

import os
import stat
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "stubs"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "service.soloist.native"))

from credentials import delete_api_key, save_api_key, soloist_key_paths  # noqa: E402
from soloist_process import SoloistProcess  # noqa: E402

KEY = "spak_test_secret"


class StoredKeyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = os.path.join(self.temp.name, "soloist")
        os.makedirs(os.path.join(self.root, "bin"))
        self.binary = os.path.join(self.root, "bin", "soloist")
        with open(self.binary, "w") as handle:
            handle.write("#!/bin/sh\n")
        os.chmod(self.binary, 0o700)
        self.data = os.path.join(self.root, "data")
        self.runs = []
        self.returncode = 0

    def run_setup(self, arguments, **kwargs):
        self.runs.append((arguments, kwargs))
        if self.returncode == 0:
            directory = os.path.join(self.data, "credentials")
            os.makedirs(directory, exist_ok=True)
            with open(os.path.join(directory, "api_key"), "w") as handle:
                handle.write("x" * 64)
            os.chmod(os.path.join(directory, "api_key"), 0o644)
        return SimpleNamespace(returncode=self.returncode, stdout="API key saved.\n")

    def start(self, key=KEY):
        captured = {}

        def popen(arguments, **kwargs):
            captured["args"] = arguments
            raise OSError("stop after capturing the arguments")
        process = SoloistProcess(self.binary, self.data, os.path.join(self.root, "cache"),
                                 lambda message: None, popen_factory=popen,
                                 run_factory=self.run_setup)
        process.start("Kodi", key)
        return captured["args"]

    def test_key_is_stored_and_not_on_the_command_line(self):
        args = self.start()
        self.assertNotIn("--api-key", args)
        self.assertNotIn(KEY, " ".join(args))
        setup_args, kwargs = self.runs[0]
        self.assertEqual(["setup-api-key", "--data-dir", self.data], setup_args[1:])
        self.assertNotIn(KEY, " ".join(setup_args))
        self.assertEqual(KEY + "\n", kwargs["input"])
        stored = os.path.join(self.data, "credentials", "api_key")
        self.assertEqual(0o600, stat.S_IMODE(os.stat(stored).st_mode))
        self.assertEqual(0o700, stat.S_IMODE(os.stat(os.path.dirname(stored)).st_mode))

    def test_setup_runs_only_when_the_key_changes(self):
        self.start()
        self.start()
        self.assertEqual(1, len(self.runs))
        self.start("spak_other_secret")
        self.assertEqual(2, len(self.runs))

    def test_failed_setup_falls_back_to_the_argument(self):
        self.returncode = 1
        args = self.start()
        self.assertEqual(KEY, args[args.index("--api-key") + 1])

    def test_marker_holds_no_key(self):
        self.start()
        marker = os.path.join(self.data, "credentials", "kodi_key.sha256")
        with open(marker) as handle:
            self.assertNotIn(KEY, handle.read())
        self.assertEqual(0o600, stat.S_IMODE(os.stat(marker).st_mode))

    def test_deleting_the_key_removes_soloists_copy(self):
        save_api_key(self.temp.name, KEY)
        self.start()
        self.assertTrue(all(os.path.exists(path) for path in soloist_key_paths(self.temp.name)))
        delete_api_key(self.temp.name)
        self.assertFalse(any(os.path.exists(path) for path in soloist_key_paths(self.temp.name)))


if __name__ == "__main__":
    unittest.main()
