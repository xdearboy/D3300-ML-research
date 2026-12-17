"""Opt-in C1.02 B late-arrival evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_late import verify


class InfoLateTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_late_records_have_different_gates(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-late.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        power, risc, info = observed["cases"]
        self.assertEqual([c["delayed"] for c in observed["cases"]], [3, 24, 45])
        self.assertEqual(power["post_order"][:3], [0, 12, 3])
        first = power["checkpoints"][0]
        self.assertEqual((first["flags"], first["wakes"], first["latch"], first["44"]),
                         ("000000", 0, 0, 1))
        second = risc["checkpoints"][0]
        self.assertEqual((second["flags"], second["wakes"], second["latch"], second["ui_starts"]),
                         ("000001", 1, 1, 0))
        self.assertEqual(info["post_order"][-2:], ["0x10010401", 12])
        self.assertEqual([(pt["timer_forwards"], pt["ui_starts"], pt["44"], pt["latch"])
                          for pt in info["checkpoints"]],
                         [(0, 0, 0, 0), (1, 1, 0, 0), (1, 1, 1, 0), (1, 2, 1, 1)])
        for case in observed["cases"]:
            self.assertEqual(case["controller_modes"], [9, 1])
            self.assertEqual(case["foreground_stop"], "0x901FAE8E")


if __name__ == "__main__":
    unittest.main()
