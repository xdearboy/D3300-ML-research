"""Opt-in C1.02 B KRMAIN receive evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_krmain import verify


class InfoKrmainTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_channel_zero_to_info(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-krmain.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["external_link"])
        self.assertFalse(observed["scheduler"])
        self.assertEqual(observed["task"], "0x901616DE")
        self.assertEqual(observed["irq_handler"], "0x1003B728")
        self.assertEqual(observed["rx_byte_writes"], sum(observed["transfer_sizes"]))
        self.assertEqual((observed["irq_calls"], observed["discarded"], observed["callback_calls"]),
                         (15, 1, 4))
        self.assertEqual(observed["rx_order"], [45, 24, 3, 17])
        self.assertEqual(observed["jfbs_key"], 0x54)
        self.assertEqual(observed["controller_modes"], [9, 1])
        self.assertEqual(observed["foreground_stop"], "0x901FAE8E")


if __name__ == "__main__":
    unittest.main()
