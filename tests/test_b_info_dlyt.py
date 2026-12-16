"""Opt-in C1.02 B one-shot timer evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_dlyt import verify


class InfoDlytTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_dlyt_queue_and_decode(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-dlyt.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        self.assertEqual(observed["host_expirations"], 1)
        self.assertEqual(observed["delay_argument"], 10)
        self.assertIsNone(observed["delay_unit"])
        self.assertEqual(observed["callback"], "0x9028D362")
        self.assertEqual(observed["signal"], 1)
        self.assertEqual(observed["task"], "FTIMMSGG")
        self.assertEqual(observed["posted_message"], "0x10010401")
        self.assertEqual(observed["timer_key"], 0xCC)
        self.assertEqual(observed["active_refusal"], "0xF000000C")
        self.assertEqual(observed["no_callback_posts"], 0)
        self.assertEqual(observed["system_and_ui"]["controller_modes"], [9, 1])
        self.assertEqual(observed["system_and_ui"]["foreground_stop"], "0x901FAE8E")


if __name__ == "__main__":
    unittest.main()
