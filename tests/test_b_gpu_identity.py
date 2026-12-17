"""Stock OpenVG identity and guard controls; no firmware is bundled."""
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_info_table_evidence import SIZE
from d3300_unicorn_info_gpu_identity import verify


class GpuIdentityTests(unittest.TestCase):
    def test_wrong_input_rejected_before_cpu_setup(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"TAKUMI Corporation\0GV330\0")

    @unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "requires authorized C1.02 B and local ARM Unicorn")
    def test_original_dispatch_and_negative_selectors(self):
        with Path(os.environ["D3300_B_FIRMWARE"]).open("rb") as stream:
            report = verify(stream.read(SIZE + 1))
        expected = json.loads((ROOT / "reports/verified-info-gpu-identity.json").read_text())
        self.assertEqual(report, expected)
        self.assertEqual(report["queries"]["VG_RENDERER"]["value"], "GV330")
        extensions = report["queries"]["VG_EXTENSIONS"]
        self.assertEqual(extensions["value"], "")
        self.assertNotEqual(int(extensions["pointer"], 16), 0)
        self.assertEqual([int(row["pointer"], 16) for row in report["invalid_selectors"]], [0, 0])


if __name__ == "__main__":
    unittest.main()
