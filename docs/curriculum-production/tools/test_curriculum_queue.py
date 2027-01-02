"""Offline production inventory regression checks against the immutable fixture."""
import copy
import json
import os
from pathlib import Path
import unittest
from build_curriculum_queue import build_inventory, read_snapshot

REPO = Path(os.environ.get("CURRICULUM_QUEUE_REPO", "."))
BASE = "ba80941e1e8f43a2dd46404860a61cd6e719bf35"


class QueueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.commit, cls.files = read_snapshot(REPO, BASE)

    def test_all_ids_once(self):
        inventory = build_inventory(self.commit, self.files)
        counts = inventory["counts"]
        self.assertEqual((counts["mapped_ids"], counts["official_terminal"],
                          counts["assignable_ids"], counts["local_concepts"],
                          counts["planning_items"]), (4129, 2531, 2632, 80, 2712))
        self.assertEqual(len(inventory["tracks"]), 10)
        all_ids = [i for track in inventory["tracks"].values() for ids in track.values() for i in ids]
        self.assertEqual(len(all_ids), len(set(all_ids)))
        self.assertEqual(len(all_ids), 4209)
        self.assertEqual(inventory["default_review_status"], "NOT_EVALUATED")
        self.assertEqual(inventory["source_framework_coverage"], "INCOMPLETE_PENDING_EXTERNAL_CROSSWALK")

    def test_duplicate_fails(self):
        files = copy.copy(self.files)
        seed = json.loads(files["mapping"])
        seed["mappings"].append(seed["mappings"][0])
        files["mapping"] = json.dumps(seed).encode()
        with self.assertRaisesRegex(ValueError, "Duplicate objective"):
            build_inventory(self.commit, files)

    def test_unknown_edge_fails(self):
        files = copy.copy(self.files)
        seed = json.loads(files["edges"])
        seed["edges"][0]["from_standard_id"] = "not-a-real-standard"
        files["edges"] = json.dumps(seed).encode()
        with self.assertRaisesRegex(ValueError, "Invalid endpoint"):
            build_inventory(self.commit, files)

    def test_source_mismatch_fails(self):
        files = copy.copy(self.files)
        seed = json.loads(files["mapping"])
        row = next(r for r in seed["mappings"] if r.get("source_record"))
        row["standard_text"] += " changed"
        files["mapping"] = json.dumps(seed).encode()
        with self.assertRaisesRegex(ValueError, "Source text mismatch"):
            build_inventory(self.commit, files)

if __name__ == "__main__":
    unittest.main()
