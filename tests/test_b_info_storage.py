"""Opt-in C1.02 B SD PreInit evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_storage import verify


class InfoStorageTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_card_query_and_completion(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-storage.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        self.assertFalse(observed["storage_io"])
        self.assertEqual(observed["waiting_flags"], ["000000", "100000", "100001", "110001"])
        self.assertEqual(observed["waiting_ui_messages"], 0)
        immediate, success, failed = observed["cases"]
        self.assertIsNone(immediate["callback"])
        self.assertIsNone(immediate["worker"])
        self.assertEqual(immediate["id56"], 0)
        self.assertEqual(immediate["flags"][1], "101100")
        self.assertEqual(success["flags"], failed["flags"])
        self.assertEqual(success["flags"][:-2], observed["waiting_flags"])
        for branch in (success, failed):
            self.assertEqual(branch["id56"], 1)
            self.assertEqual(branch["worker"]["reply"], "0x10061601")
            self.assertEqual(branch["worker"]["priority_arguments"], [59, 53])
        self.assertEqual(success["worker"]["system_key"], 113)
        self.assertEqual(failed["worker"]["system_key"], 115)
        self.assertEqual(failed["worker"]["reply_status"], "0xF0000009")
        for branch in observed["cases"]:
            self.assertEqual(branch["flags"][-2:], ["111101", "111111"])
            self.assertEqual(branch["jfbs_key"], 84)
            self.assertEqual(branch["controller_modes"], [9, 1])
            self.assertEqual(branch["foreground_stop"], "0x901FAE8E")


if __name__ == "__main__":
    unittest.main()
