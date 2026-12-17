"""Host-only D3300 C1.02 B property 596 checks."""
import importlib.util
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from d3300_unicorn_info_property596 import SIZE, verify


class Property596(unittest.TestCase):
    def test_bad_image_rejected_before_cpu_setup(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"")

    @unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "requires authorized C1.02 B artifact and Unicorn")
    def test_stock_gate_and_fallback(self):
        with Path(os.environ["D3300_B_FIRMWARE"]).open("rb") as stream:
            proof = verify(stream.read(SIZE+1))
        self.assertEqual((proof["normalizer_cases"], proof["row45_cases"]), (17, 204))
        self.assertEqual(proof["failed_read_steps_en_ru"], [645, 727])
        self.assertEqual(proof["cached_fb_steps_en_ru"], [454, 536])
        self.assertEqual(proof["absent_property_callback_steps"], 575)
