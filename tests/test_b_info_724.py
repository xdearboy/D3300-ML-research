"""Opt-in stock C1.02 B INFO property evidence, no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_724 import verify


class InfoPropertyTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_stock_routes(self):
        data = Path(os.environ["D3300_B_FIRMWARE"]).read_bytes()
        observed = verify(data)
        expected = json.loads((ROOT / "reports" / "verified-info-724.json").read_text())
        self.assertEqual(observed, expected)
        self.assertEqual(observed["selected_initializer"]["initial"], 1)
        for route in observed["routes"].values():
            self.assertEqual(route["initialized"]["stop"], "0x901FAE8E")
            self.assertEqual(route["host_zero_control"]["stop"], "0x901F9E9C")
        for menu in observed["menu_calls"].values():
            self.assertNotEqual(menu["0x080000A2"], menu["0x080000A3"])


if __name__ == "__main__":
    unittest.main()
