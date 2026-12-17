"""Opt-in C1.02 B KR reception evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_rx import verify


class InfoReceptionTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_ring_order_and_power_rendezvous(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-rx.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        self.assertFalse(observed["external_link"])
        self.assertEqual(observed["ring_slots"], 100)
        self.assertEqual(observed["rx_callback"], "0x9017A89C")
        missing = observed["without_power"]
        self.assertEqual(missing["stop"], "0x90225F34")
        self.assertEqual(missing["deferred_subtypes"], [0, 12])
        self.assertEqual(missing["wake_posts"], 0)
        self.assertEqual(missing["ui_messages"], 0)
        first, second = observed["cases"]
        self.assertEqual(first["rx_order"], [45, 24, 3, 17])
        self.assertEqual(second["rx_order"], [3, 17, 24, 45])
        for case in observed["cases"]:
            self.assertEqual(case["deferred_subtypes"], [0, 3, 12])
            self.assertEqual(case["wake_posts"], 1)
            self.assertEqual(case["writes"], [44, 47, 48, 823, 80])
            self.assertEqual(case["flags"][-1], "111111")
            self.assertEqual(case["jfbs_key"], 84)
            self.assertEqual(case["controller_modes"], [9, 1])
            self.assertEqual(case["foreground_stop"], "0x901FAE8E")


if __name__ == "__main__":
    unittest.main()
