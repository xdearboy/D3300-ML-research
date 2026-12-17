"""Opt-in C1.02 B switch-queue evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_opno import verify


class InfoOpnoTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_opno_delivery_and_foreground_choice(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-opno.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        self.assertEqual(observed["task"], "OPNOMAIN")
        self.assertEqual(observed["repeat_zero_only"], "0x20062C1A")
        waiting, stopped, normal, other, override = observed["cases"]
        self.assertEqual(waiting["switch_bits"], stopped["switch_bits"])
        self.assertEqual(waiting["switch_ids"], [42, 58])
        self.assertEqual(waiting["pending"], 3)
        self.assertEqual(waiting["opno42"], "0xFFFFFFFF")
        self.assertEqual(waiting["controller_modes"], [9, 1])
        self.assertEqual(stopped["opno42"], "0x00000000")
        self.assertEqual(stopped["pending"], 0)
        self.assertEqual(stopped["controller_modes"], [9])
        self.assertIsNone(stopped["foreground_stop"])
        self.assertEqual(normal["switch_bits"], [9])
        self.assertEqual(normal["opno42"], "0x00000001")
        self.assertEqual(normal["foreground_stop"], "0x901FAE8E")
        self.assertEqual((other["44"], override["44"]), (0, 0))
        self.assertEqual(other["controller_modes"], [9, 3])
        self.assertEqual(other["foreground_stop"], "0x901FB44C")
        self.assertEqual(override["switch_bits"], [9, 22])
        self.assertEqual(override["switch_ids"], [25, 42, 58])
        self.assertEqual(override["opno25"], "0x00000001")
        self.assertEqual(override["controller_modes"], [9, 1])
        self.assertEqual(override["foreground_stop"], "0x901FAE8E")


if __name__ == "__main__":
    unittest.main()
