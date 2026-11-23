"""Selection safety while Kodi has an acknowledged playlist write in flight."""

import json
from unittest.mock import patch

import test_native_queue as fixtures
from test_native_queue import entry, track, queue_event
from queue_bridge import REQUEST_PROPERTY, result_key


class SelectionMutationTests(fixtures.NativeQueueFixture):
    def set_mutation(self, before, after, deadline=None):
        self.bridge.paths = list(before)
        self.bridge.mutation = {
            "before": list(before),
            "after": list(after),
            "deadline": self.now + 3.0 if deadline is None else deadline,
        }

    def assert_rejected(self, selected):
        self.assertEqual(0, self.bridge._select(selected))
        self.assertEqual([], list(self.bridge.actions))
        self.assertEqual([], self.commands)
        self.assertTrue(any("Mutationspaar" in message for message in self.messages))

    def test_insert_allows_pair_with_same_relative_distance(self):
        previous = "plugin://queue/previous"
        selected = "plugin://queue/next"
        before = [previous, self.path, selected]
        after = ["plugin://queue/new-previous", previous, self.path, selected]
        self.set_mutation(before, after)

        with patch("queue_bridge.xbmc.PlayList", side_effect=AssertionError("GUI read")):
            self.assertEqual(1, self.bridge._select(selected))

        self.assertEqual(["next"], list(self.bridge.actions))
        self.assertEqual(selected, self.bridge.current_path)

    def test_remove_allows_pair_with_same_relative_distance(self):
        removed_edge = "plugin://queue/removed"
        selected = "plugin://queue/next"
        before = [removed_edge, self.path, selected]
        after = [self.path, selected]
        self.set_mutation(before, after)

        self.assertEqual(1, self.bridge._select(selected))
        self.assertEqual(["next"], list(self.bridge.actions))

    def test_stable_selection_waits_for_fresh_state_and_queue_before_skip(self):
        selected = "plugin://queue/next"
        self.set_mutation([self.path, selected], ["plugin://queue/edge", self.path, selected])
        self.assertEqual(1, self.bridge._select(selected))

        self.bridge._begin_action()
        self.assertEqual(["get_state", "get_queue"], [name for name, _ in self.commands])
        self.assertNotIn(("skip_next", {}), self.commands)
        self.event(dict(self.state["playback"], type="playback_state"))
        self.assertNotIn(("skip_next", {}), self.commands)
        self.event(queue_event())
        self.assertEqual(1, self.commands.count(("skip_next", {})))

    def test_reordered_pair_is_rejected(self):
        selected = "plugin://queue/next"
        self.set_mutation([self.path, selected], [selected, self.path])
        self.assert_rejected(selected)

    def test_replaced_or_removed_pair_member_is_rejected(self):
        selected = "plugin://queue/next"
        self.set_mutation([self.path, selected], [self.path, "plugin://queue/replacement"])
        self.assert_rejected(selected)

    def test_removed_current_path_is_rejected_without_adopting_unknown_selection(self):
        selected = "plugin://queue/next"
        replacement = "plugin://queue/replacement"
        self.set_mutation([self.path, selected], [replacement, selected])

        self.assert_rejected(selected)
        self.assertEqual(selected, self.bridge.current_path)

    def test_newly_inserted_selection_is_rejected(self):
        selected = "plugin://queue/new-slot"
        self.set_mutation([self.path], [selected, self.path])
        self.assert_rejected(selected)

    def test_unknown_path_is_rejected_without_adopting_it(self):
        unknown = "plugin://queue/not-granted"
        self.set_mutation([self.path], ["plugin://queue/edge", self.path])
        self.assert_rejected(unknown)
        self.assertEqual(self.path, self.bridge.current_path)

    def test_duplicate_paths_make_pair_ambiguous(self):
        selected = "plugin://queue/next"
        self.set_mutation([self.path, selected], [self.path, selected, selected])
        self.assert_rejected(selected)

    def test_timed_out_mutation_rejects_selection(self):
        selected = "plugin://queue/next"
        self.set_mutation([self.path, selected], ["plugin://queue/edge", self.path, selected],
                          deadline=self.now)
        self.assert_rejected(selected)

    def test_resolver_mutation_check_does_not_read_playlist_or_rpc(self):
        selected = "plugin://queue/next"
        self.set_mutation([self.path, selected], ["plugin://queue/edge", self.path, selected])
        with patch("queue_bridge.xbmc.PlayList", side_effect=AssertionError("GUI read")):
            self.assertEqual(1, self.bridge._select(selected))
        self.assertEqual([], self.rpcs)

    def test_poll_request_accepts_stable_inflight_edge_and_waits_for_fresh_events(self):
        self.install_neighbors()
        selected = self.bridge.paths[-1]
        self.event({"type": "queue_changed", "previous": [entry("A")],
                    "upcoming": [entry("C"), entry("D")]})
        self.now += 0.2
        self.sync()  # A new upcoming edge is posted, while the old rows remain.
        self.assertIsNotNone(self.bridge.mutation)
        token = self.bridge._slot_token(selected)
        slot_entry = self.bridge.entries[token]
        request = {"operation": "d" * 32, "entry": token,
                   "session": self.bridge.session, "revision": slot_entry["revision"]}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))

        with patch("queue_bridge.xbmc.PlayList", side_effect=AssertionError("GUI read")):
            with patch.object(self.bridge, "_rpc", side_effect=AssertionError("RPC read")):
                self.bridge.poll_request()
                self.assertEqual(["get_state", "get_queue"],
                                 [name for name, _ in self.commands])
                self.assertNotIn(("skip_next", {}), self.commands)
                with patch.object(self.bridge.window, "getProperty",
                                  side_effect=AssertionError("GUI property read")):
                    self.event(dict(self.state["playback"], type="playback_state"))
                self.assertNotIn(("skip_next", {}), self.commands)
                self.event(queue_event(previous="A", upcoming="C"))

        self.assertEqual(1, self.commands.count(("skip_next", {})))

    def test_invalid_slot_revision_is_logged_and_rejected(self):
        token = "b" * 32
        path = "plugin://service.soloist.native/?queue=" + token
        self.bridge.entries[token] = {"path": path, "revision": 2}
        request = {"operation": "c" * 32, "entry": token,
                   "session": self.bridge.session, "revision": 1}
        self.bridge.window.setProperty(REQUEST_PROPERTY, json.dumps(request))

        self.bridge.poll_request()

        result = json.loads(self.bridge.window.getProperty(result_key(request["operation"])))
        self.assertTrue(result["ok"])
        self.assertTrue(any("Revision stimmt nicht" in message for message in self.messages))
        self.assertEqual([], self.commands)


if __name__ == "__main__":
    import unittest

    unittest.main()
