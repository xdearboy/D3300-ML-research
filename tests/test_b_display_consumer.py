"""Repository-only consistency checks and optional stock INFO display replay."""

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_display_consumer import (
    ENTRY, PORT, RETURN, ProbeFault, Replay, enable, handoff, replay, verify,
)

REPORT = ROOT / "reports" / "verified-unicorn-display-consumer.json"


class DisplayControls(unittest.TestCase):
    def test_exact_image_required_before_unicorn(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not the owner image")

    def test_report_arithmetic(self):
        report = json.loads(REPORT.read_text())
        observed = report["scenario_88_then_92"]
        self.assertEqual(observed["vsync_countdown"], [4, 3, 2, 1, 0])
        self.assertEqual(observed["task_wakes"], ["0x00000004", "0x00000002", "0x00000010"])
        rows = [observed["initial"], observed["change"]]
        for row in rows:
            self.assertEqual(row["step_bytes"], report["width"] * report["bytes_per_pixel"])
            self.assertEqual(int(row["inclusive_end"], 16) - int(row["start"], 16) + 1,
                             report["height"] * row["step_bytes"])
        self.assertEqual(int(rows[1]["register_base"], 16) - int(rows[0]["register_base"], 16), 32)
        self.assertEqual(report["controls"]["reverse_order_starts"], [r["start"] for r in reversed(rows)])


@unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                     "requires local C1.02 B and Unicorn")
class StockDisplayReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = Path(os.environ["D3300_B_FIRMWARE"]).read_bytes()

    def test_exact_ledger_in_both_source_orders(self):
        self.assertEqual(verify(self.data), json.loads(REPORT.read_text()))

    def test_no_pixels_or_spurious_wake(self):
        a = Replay(self.data)
        with self.assertRaisesRegex(ProbeFault, "would wait"):
            a.receive()
        with self.assertRaisesRegex(ProbeFault, "pixel backing"):
            replay(self.data, (PORT, 0x2FA62C00))

    def test_declared_cpu_and_register_bounds(self):
        a = Replay(self.data)
        with self.assertRaisesRegex(ProbeFault, "cap reached"):
            a.run(ENTRY, RETURN, {}, limit=1)
        a.initialize()
        a.publish(0x2F911400)
        enable(a)
        handoff(a, 0, 0x2F911400)
        a.publish(0x2FA62C00)
        a.receive()
        # Remove just the second register group; same underlying page is
        # still mapped. The CPU must fail on an actual store, not pass silently.
        region, _ = a.mem.access(a.bank+0x620, 4, "w", 0)
        a.mem.regions.remove(region)
        with self.assertRaisesRegex(ProbeFault, "undeclared w at 0xA100B634"):
            a.irq(16)


if __name__ == "__main__":
    unittest.main()
