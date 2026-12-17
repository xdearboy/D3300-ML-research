"""Opt-in C1.02 B service reset evidence; no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_reset import verify


class InfoResetTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_service_words_covered_by_clear(self):
        observed = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        expected = json.loads((ROOT / "reports" / "verified-info-reset.json").read_text())
        self.assertEqual(observed, expected)
        self.assertFalse(observed["cold_boot"])
        self.assertEqual(observed["dma_completion"], "modeled")
        self.assertEqual(observed["zero_requests"], [
            {"start": "0x10145F60", "end_exclusive": "0x104DC070", "stores": 29379},
            {"start": "0x1011D040", "end_exclusive": "0x1011D408", "stores": 8},
        ])
        self.assertEqual(observed["dirty_retained"], ["0xA5A5A5A5"]*2)
        self.assertEqual(observed["clear_retained"], [0, 0])
        previous = json.loads((ROOT / "reports" / "verified-info-sysc.json").read_text())
        for name in ("controller_modes", "foreground_stop", "steps", "pc_sha256_le32"):
            self.assertEqual(observed[name], previous[name])


if __name__ == "__main__":
    unittest.main()
