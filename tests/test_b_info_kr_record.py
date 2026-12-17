"""Opt-in stock C1.02 B INFO property evidence, no firmware fixtures shipped."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_kr_record import verify


class InfoRecordTests(unittest.TestCase):
    def test_refuse_wrong_image_before_execution(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not a stock image")

    @unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "set D3300_B_FIRMWARE and install Unicorn 2.1.4 for stock execution")
    def test_stock_routes(self):
        data = Path(os.environ["D3300_B_FIRMWARE"]).read_bytes()
        observed = verify(data)
        expected = json.loads((ROOT / "reports" / "verified-info-kr-record.json").read_text())
        self.assertEqual(observed, expected)
        cases = observed["records"]
        self.assertEqual(observed["handoff"]["key"], "0x00000038")
        self.assertEqual(observed["handoff"]["app_944"], 1)
        for route in ("immediate", "deferred"):
            first, second = cases[route]
            self.assertEqual([first["post"], second["post"]], [True, False])
            self.assertEqual({first["44"], second["44"]}, {0, 1})
        self.assertEqual([x["post"] for x in cases["absent"]], [False, False])
        for route in ("flush_error", "zero_byte38"):
            self.assertEqual(cases[route][0]["status"], "0xF0000009")
            self.assertTrue(cases[route][0]["post"])


if __name__ == "__main__":
    unittest.main()
