"""Opt-in C1.02 B post-wake SYSC evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_sysc import verify


class InfoManagerTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_subscriber_writes_and_wma_order(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-sysc.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        self.assertEqual(observed["subscriber_writes"], 17)
        self.assertEqual(observed["subscribers_by_service"], [2, 3, 3, 4, 2, 3])
        self.assertEqual(observed["deferred_subtypes"], [0, 3, 12])
        self.assertEqual(observed["subsequent_sysc_posts"], ["0x20030071", "0x20030060", "0x10061A67"])
        self.assertEqual(observed["wma_posts"], 1)
        self.assertEqual(observed["wma_post_pc"], "0x90326FE6")
        self.assertEqual(observed["flags"][-1], "111111")
        self.assertEqual(len(observed["device_reads"]), 9)
        self.assertEqual(observed["jfbs_key"], 84)
        self.assertEqual(observed["controller_modes"], [9, 1])
        self.assertEqual(observed["foreground_stop"], "0x901FAE8E")


if __name__ == "__main__":
    unittest.main()
