"""Deterministic host cases; stock-image tests run only with explicit input."""

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_info_boot_path import thumb_branch, tbb, verify
from d3300_info_overlay_gate import StartupOverlay
from d3300_info_table_evidence import BASE


class StaticDecoderTests(unittest.TestCase):
    def test_thumb_b_signed_pc_and_invalid(self):
        self.assertEqual(thumb_branch(bytes.fromhex("00e0"), BASE), BASE + 4)
        self.assertEqual(thumb_branch(bytes.fromhex("fee7"), BASE), BASE)
        self.assertEqual(thumb_branch(bytes.fromhex("00f000f8"), BASE), BASE + 4)
        self.assertEqual(thumb_branch(bytes.fromhex("00f000b8"), BASE), BASE + 4)
        self.assertEqual(thumb_branch(bytes.fromhex("fff7feff"), BASE), BASE)
        with self.assertRaises(ValueError):
            thumb_branch(bytes.fromhex("00f000c0"), BASE)  # BLX, not BL.

    def test_tbb_matches_only_pc_indexed_opcode(self):
        self.assertEqual(tbb(bytes.fromhex("dfe801f00103"), BASE, 1), BASE + 10)
        with self.assertRaises(ValueError):
            tbb(bytes.fromhex("dfe811f00103"), BASE, 1)  # TBH, not TBB.
        with self.assertRaises(ValueError):
            tbb(bytes.fromhex("dfe801f00103"), BASE, 2)  # Out of range.

    def test_real_ledger(self):
        filename = os.getenv("D3300_B_FIRMWARE")
        if not filename:
            self.skipTest("set D3300_B_FIRMWARE to the exact stock component B")
        data = Path(filename).read_bytes()
        observed = verify(data)
        expected = json.loads((ROOT / "reports" / "verified-info-boot-path.json").read_text())
        self.assertEqual(observed, expected)
        self.assertEqual(len([r for r in observed["byte_jump_tables"] if r["target"]["rom"] == "0x901FB400"]), 1)
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(data[:170])


class OverlayGateTests(unittest.TestCase):
    def test_mode9_and_blackback_do_not_start_timer(self):
        gate = StartupOverlay("Hello Nikon")
        gate.begin_boot(1, 0)
        gate.observe("mode-9", 1, 200, accepted=True)
        gate.observe("black-back", 1, 450, accepted=True)
        gate.observe("ordinary-info-output", 1, 500, accepted=False)
        self.assertIsNone(gate.text_at(1, 700))
        gate.observe("ordinary-info-output", 1, 1100, accepted=True)
        self.assertEqual(gate.text_at(1, 1100), "Hello Nikon")
        self.assertEqual(gate.text_at(1, 2099), "Hello Nikon")
        self.assertIsNone(gate.text_at(1, 2100))

    def test_duplicate_acceptance_never_extends_or_restarts(self):
        gate = StartupOverlay("Hello Nikon")
        gate.begin_boot(1, 0)
        gate.observe("ordinary-info-output", 1, 900, accepted=True)
        gate.observe("ordinary-info-output", 1, 1800, accepted=True)
        self.assertIsNone(gate.text_at(1, 1900))
        gate.observe("ordinary-info-output", 1, 2000, accepted=True)
        self.assertIsNone(gate.text_at(1, 2001))

    def test_replace_dismisses_and_stale_boot_cannot_trigger(self):
        gate = StartupOverlay("Hello Nikon")
        gate.begin_boot(1, 0)
        gate.observe("ordinary-info-output", 1, 900, accepted=True)
        gate.observe("screen-replaced", 1, 950)
        self.assertIsNone(gate.text_at(1, 951))
        gate.observe("ordinary-info-output", 1, 960, accepted=True)
        self.assertIsNone(gate.text_at(1, 961))
        gate.begin_boot(2, 1000)
        gate.observe("ordinary-info-output", 1, 1010, accepted=True)
        self.assertIsNone(gate.text_at(2, 1011))
        gate.observe("ordinary-info-output", 2, 1020, accepted=True)
        self.assertEqual(gate.text_at(2, 1020), "Hello Nikon")
        gate.observe("power-off", 2, 1030)
        self.assertIsNone(gate.text_at(2, 1031))

    def test_opt_in_and_monotonic_time(self):
        gate = StartupOverlay()
        gate.begin_boot(1, 20)
        gate.observe("ordinary-info-output", 1, 21, accepted=True)
        self.assertIsNone(gate.text_at(1, 22))
        with self.assertRaisesRegex(ValueError, "monotonic"):
            gate.text_at(1, 21)
        with self.assertRaisesRegex(ValueError, "generation"):
            gate.begin_boot(1, 23)


if __name__ == "__main__":
    unittest.main()
