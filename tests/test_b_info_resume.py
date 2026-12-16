"""Opt-in C1.02 B display resumption evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_resume import verify


class InfoResumeTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_activation_order(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-resume.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertFalse(observed["scheduler"])
        cases = observed["cases"]
        for name in ("direct", "early", "late", "switch25_on"):
            self.assertEqual(cases[name]["controller_modes"], [9, 1])
            self.assertEqual(cases[name]["foreground_stop"], "0x901FAE8E")
        self.assertEqual(cases["field_zero"]["controller_modes"], [9, 3])
        self.assertEqual(cases["field_zero"]["foreground_stop"], "0x901FB44C")
        for name in ("missing", "switch42_off"):
            self.assertEqual(cases[name]["controller_modes"], [9])
            self.assertIsNone(cases[name]["foreground_stop"])


if __name__ == "__main__":
    unittest.main()
