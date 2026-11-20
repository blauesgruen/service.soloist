"""Focused tests for consecutive queue neighbour extraction."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "stubs"))
sys.path.insert(0, str(ROOT / "service.soloist.native"))

from queue_bridge import neighbors


def entry(letter, uid=None):
    value = {
        "item": {
            "uri": "spotify:track:" + letter * 22,
            "decorations": {"identity": {"name": "Track " + letter}},
        }
    }
    if uid is not None:
        value["uid"] = uid
    return value


class QueueNeighborsTests(unittest.TestCase):
    def test_returns_multiple_neighbours_in_queue_order(self):
        a, b, c, d = (entry(letter, "uid-" + letter) for letter in "ABCD")
        result = neighbors({"previous": [a, b], "upcoming": [c, d]},
                           "upcoming", "spotify:track:" + "B" * 22)
        self.assertEqual(["uid-C", "uid-D"], [value["uid"] for value in result])
        self.assertEqual([c["item"], d["item"]], [value["item"] for value in result])

    def test_previous_is_nearest_first_and_missing_uid_falls_back_to_uri(self):
        a, b = entry("A"), entry("B")
        result = neighbors({"previous": [a, b], "upcoming": []},
                           "previous", "spotify:track:" + "C" * 22)
        self.assertEqual([a["item"]["uri"], b["item"]["uri"]],
                         [value["uid"] for value in result])

    def test_stops_at_duplicate_uri_or_uid(self):
        first = entry("A", "same")
        duplicate_uri = entry("A", "other")
        later = entry("C", "later")
        result = neighbors({"previous": [], "upcoming": [first, duplicate_uri, later]},
                           "upcoming", "")
        self.assertEqual([], result)

        first = entry("A", "same")
        duplicate_uid = entry("B", "same")
        later = entry("C", "later")
        result = neighbors({"previous": [], "upcoming": [first, duplicate_uid, later]},
                           "upcoming", "")
        self.assertEqual([], result)

    def test_stops_at_invalid_entry_or_current_uri_without_skipping_gap(self):
        valid = entry("A", "a")
        invalid = {"uid": "broken", "item": {"uri": "not-a-spotify-uri"}}
        later = entry("C", "c")
        result = neighbors({"previous": [], "upcoming": [valid, invalid, later]},
                           "upcoming", "")
        self.assertEqual(["a"], [value["uid"] for value in result])

        current = entry("B", "b")
        result = neighbors({"previous": [], "upcoming": [valid, current, later]},
                           "upcoming", current["item"]["uri"])
        self.assertEqual(["a"], [value["uid"] for value in result])

    def test_limit_is_bounded_to_ten_and_payloads_are_validated(self):
        upcoming = [entry(chr(65 + index), "uid-" + str(index)) for index in range(10)]
        result = neighbors({"previous": [], "upcoming": upcoming}, "upcoming", "", 50)
        self.assertEqual(10, len(result))
        self.assertEqual([], neighbors({"previous": upcoming + [entry("K")], "upcoming": []},
                                       "previous", ""))
        self.assertEqual([], neighbors({"previous": [], "upcoming": [entry("A")]},
                                       "sideways", ""))
        self.assertEqual([], neighbors({"previous": [], "upcoming": [entry("A")]},
                                       "upcoming", "", True))


if __name__ == "__main__":
    unittest.main()
