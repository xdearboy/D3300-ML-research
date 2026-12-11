"""Cross-check the hosted C model against the decoded menu catalogue."""
import json
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT / "build/d3300_sim"
CATALOGUE = ROOT / "reports/verified-ui-routing-catalogue.json"


@unittest.skipUnless(SIM.is_file(), "Build the host simulator with make all")
class MenuTraceCliTest(unittest.TestCase):
    def trace(self, *args):
        return json.loads(subprocess.check_output([SIM, "--trace-menu", *map(str, args)]))

    def test_both_tables_for_all_59_codes(self):
        catalogue = json.loads(CATALOGUE.read_text())
        rows = catalogue["tbb1_logical_translation"]["entries"]
        self.assertEqual([r["raw_code"] for r in rows], list(range(59)))
        for flag, table, slot, count in [(0, "tbb4", "+0x48", 25), (1, "tbb3", "+0x44", 26)]:
            routes = {r["logical_id"]: r for r in catalogue[table + "_view_action_router"]["entries"]}
            seen = set()
            for row in rows:
                code, event = row["raw_code"], row["logical_id"]
                with self.subTest(code=code, flag=flag):
                    data = self.trace(code, flag, flag, 0)
                    self.assertEqual(data["code"], code)
                    if event is None:
                        self.assertEqual(data["result"], "unmapped")
                        self.assertNotIn("logical_id", data)
                        self.assertNotIn("view_slot", data)
                        self.assertNotIn("if_table_reached", data)
                        continue
                    self.assertEqual(data["logical_id"], event)
                    self.assertEqual(data["view_slot"], slot)
                    self.assertEqual(data["param_0c"], flag)
                    self.assertEqual(data["param_18"], flag if code == 43 else 1)
                    self.assertEqual(data["param_1c"], flag if code == 43 else 0)
                    route = routes.get(event)
                    if not route or not route["vtable_slot_offset"]:
                        self.assertEqual(data["result"], "table_bypass")
                        self.assertNotIn("if_table_reached", data)
                        continue
                    seen.add(event)
                    self.assertEqual(data["if_table_reached"], {
                        "slot": route["vtable_slot_offset"], "pc": route["top_menu_view_handler"]})
                    if flag and event in {1, 9, 10}:
                        self.assertEqual(data["result"], "runtime_branch")
                        self.assertEqual(data["if_slot_100_returns_zero"], "+0x114")
                    else:
                        self.assertEqual(data["result"], "table_method")
                        self.assertNotIn("if_slot_100_returns_zero", data)
            self.assertEqual(len(seen), count)

    def test_separate_fields_and_limits(self):
        special = self.trace("0x2b", 0, "0xFFFFFFFF", 1)
        self.assertEqual(special["param_18"], 0)
        self.assertEqual(special["param_1c"], 0xFFFFFFFF)
        self.assertEqual(special["view_slot"], "+0x44")
        special = self.trace(43, 42, 0, 0)
        self.assertEqual(special["param_18"], 1)
        self.assertEqual(special["result"], "table_bypass")
        self.assertEqual(self.trace("011", 2, 1, 0)["result"], "filtered")
        self.assertEqual(self.trace(11, 0, 1, 0)["view_slot"], "+0x48")
        self.assertEqual(self.trace(11, 1, 0, 1)["view_slot"], "+0x44")
        self.assertEqual(self.trace(65535, 0, 0, 0)["result"], "unmapped")
        for value, state, slot in [(1, 2, "+0x4C"), (0, 1, "+0x50"),
                                   (1, 0xFFFFFFFF, "+0x4C"), (0, 0xFFFFFFFF, "+0x50")]:
            data = self.trace(11, value, 0, state)
            self.assertEqual(data["result"], "runtime_branch")
            self.assertEqual(data["view_slot"], slot)
            self.assertNotIn("if_table_reached", data)

    def test_bad_arguments(self):
        for args in [[], ["65536", "0", "0", "0"], ["1", "-1", "1", "1"],
                     ["1", "0x", "0", "1"], ["1", "1", "0x100000000", "1"],
                     ["1", "1", "1", "1x"], ["1", "1", "1", "1", "1"]]:
            proc = subprocess.run([SIM, "--trace-menu", *args], capture_output=True)
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(proc.stdout)
            self.assertIn(b"usage", proc.stderr)
