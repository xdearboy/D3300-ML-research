"""Opt-in stock C1.02 B startup-event evidence, no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_start_event import ARMED, INFO, construct, verify, word


class StartEventTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_stock_routes(self):
        data = Path(os.environ["D3300_B_FIRMWARE"]).read_bytes()
        observed = verify(data)
        expected = json.loads((ROOT / "reports" / "verified-info-start-event.json").read_text())
        self.assertEqual(observed, expected)
        variant, summary = construct(data, timer=255)
        self.assertEqual((variant[INFO+104], word(variant, ARMED)), (0, 0))
        self.assertEqual(summary, expected["constructor"])
        self.assertEqual([x["ui_event"] for x in observed["system_chain"]], [None, None, 70, 71, None])
        self.assertNotIn(10, observed["direct_selector_candidates"].values())


if __name__ == "__main__":
    unittest.main()
