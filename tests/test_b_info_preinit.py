"""Opt-in C1.02 B PreInit order evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_preinit import verify


class InfoPreinitTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_preinit_order(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-preinit.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        self.assertEqual(observed["deferred_selectors"], [14, 0, 3])
        self.assertEqual(observed["posted_subtypes"], [0, 3, 12])
        self.assertEqual(observed["flags_36_to_56"], ["000000", "101100", "101101", "111101", "111111"])
        self.assertEqual(observed["sysc_completion"], "0x20030001")
        self.assertEqual(observed["jfbs_key"], 0x54)
        self.assertEqual(observed["card_zero_flags"][-1], "110001")
        self.assertEqual(observed["premature_activation_count"], 0)
        self.assertEqual(observed["parser_state_2_replies"], 0)
        self.assertEqual(observed["system_and_ui"]["controller_modes"], [9, 1])
        self.assertEqual(observed["system_and_ui"]["foreground_stop"], "0x901FAE8E")


if __name__ == "__main__":
    unittest.main()
