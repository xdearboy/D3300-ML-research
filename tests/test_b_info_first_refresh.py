"""C1.02 startup INFO controls; no hardware, writes to stock files or scheduler."""
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_first_refresh import verify


class Refusals(unittest.TestCase):
    def test_bad_image_rejected_before_unicorn(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"")


@unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                     "requires authorized C1.02 B artifact and Unicorn")
class NativeFirstRefresh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.run(
            [sys.executable, "-B", str(ROOT / "tools/d3300_unicorn_info_first_refresh.py"),
             os.environ["D3300_B_FIRMWARE"]], capture_output=True, encoding="utf-8", timeout=30
        )
        if result.returncode:
            raise AssertionError(result.stderr)
        cls.report = json.loads(result.stdout)

    def test_mode9_ack_is_not_ordinary_output_but_mode0_initializes(self):
        mode9 = self.report["mode9"]
        self.assertEqual((mode9["mode_consumed"], mode9["lcd_control"], mode9["ordinary_setup"]),
                         (True, True, False))
        self.assertEqual(self.report["lcd_roundtrip"]["request_id"], "0x20062A0C")
        self.assertEqual(self.report["lcd_roundtrip"]["reply_id"], "0x10062A01")
        self.assertFalse(self.report["incoming"]["lcd_ack"]["ordinary_setup"])
        self.assertTrue(self.report["mode0_first_entry_control"]["ordinary_setup"])

    def test_reply_id_is_not_cold_start_and_requires_active_view_and_property(self):
        incoming = self.report["incoming"]
        self.assertTrue(incoming["storage_reply_with_view"]["ordinary_setup"])
        self.assertTrue(incoming["storage_error_reply_with_view"]["ordinary_setup"])
        self.assertFalse(incoming["storage_reply_without_view"]["ordinary_setup"])
        self.assertFalse(incoming["storage_reply_display_gate_off"]["ordinary_setup"])

    def test_event_71_needs_prior_state_and_uses_actual_ui_records(self):
        source = self.report["event_71_source"]
        self.assertEqual((source["input_id"], source["input_type"]), ("0x20061A00", 8))
        events = source["events"]
        self.assertEqual((events["enter"]["event"], events["enter"]["notification"],
                          events["enter"]["flag_after"]), (66, 70, 1))
        self.assertEqual((events["leave"]["event"], events["leave"]["notification"],
                          events["leave"]["flag_after"]), (67, 71, 0))
        for name in ("duplicate_leave", "blocked_enter", "leave_without_enter"):
            with self.subTest(name=name):
                self.assertIsNone(events[name]["notification"])
                self.assertEqual(events[name]["flag_after"], 0)

        route = source["ui_route"]
        self.assertEqual((route["manager_id"], route["app_id"]), ("0x00020307", "0x0002010C"))
        incoming = self.report["incoming"]
        self.assertTrue(incoming["app_event_71"]["ordinary_setup"])
        self.assertFalse(incoming["app_event_71_without_view"]["ordinary_setup"])
        self.assertTrue(incoming["typed_event_71"]["ordinary_setup"])

    def test_only_simulated_acceptance_starts_the_window(self):
        host = self.report["host_policy"]
        self.assertEqual(host["ordinary_route"], "app-event-71")
        self.assertIn("synthetic", host["acceptance"])
        self.assertEqual(host["samples"],
                         [[300, "DEVO / D3VO.RU"], [1124, "DEVO / D3VO.RU"], [1125, None], [1200, None]])


if __name__ == "__main__":
    unittest.main()
