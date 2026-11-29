import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import d3300_review_queue as queue

FW = Path(os.environ.get("D3300_FIRMWARE", ""))


class ReviewQueueUnitTests(unittest.TestCase):
    def test_normalization_removes_branch_displacement(self):
        self.assertEqual(queue.normalize_halfword(0xE055), queue.normalize_halfword(0xE7AA))


@unittest.skipUnless(FW.is_file(), "D3300_FIRMWARE not available")
class ReviewQueueFirmwareTests(unittest.TestCase):
    def test_exact_queue_inventory(self):
        result = queue.analyze(FW.read_bytes(), 20)
        self.assertTrue(queue.verify(result))
        self.assertEqual(len(result["queue"]), 20)
        self.assertGreaterEqual(result["queue"][0]["score"], result["queue"][-1]["score"])
        self.assertIn("do not prove semantics", result["warning"])
        by_index={item["index"]:item for item in queue.analyze(FW.read_bytes(),123)["queue"]}
        self.assertEqual(by_index[50]["registry_callees"],[49])
        self.assertIn(50,by_index[52]["registry_callees"])


if __name__ == "__main__":
    unittest.main()
