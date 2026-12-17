"""Opt-in C1.02 B launch order evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_jfbs import verify


class InfoLaunchTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_launch_order(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-jfbs.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        self.assertEqual(observed["pending_masks"], ["0x1fc", "0x1f0", "0x1e0", "0x1c0", "0x0"])
        self.assertEqual(observed["callback_slots"], 42)
        self.assertFalse(observed["service_bodies_executed"])
        self.assertFalse(observed["sysc_preinit_executed"])
        self.assertEqual(observed["release_key"], 0x54)
        self.assertEqual(observed["non_ok_sysc_key"], 0x54)
        self.assertEqual(observed["alternate_key"], 0x55)
        self.assertEqual(observed["pending_bit_1_sends"], 0)


if __name__ == "__main__":
    unittest.main()
