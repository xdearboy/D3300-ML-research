"""C 1.02 menu branch, parameter and report checks. Optional real B input."""
import copy
import json
import os
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import d3300_menu_routes as routes
from d3300_recon import thumb_branches


class SlotDecodeTest(unittest.TestCase):
    def test_extract_imm12_and_check_registers(self):
        self.assertEqual(routes.slot_offset(bytes.fromhex("d0f82c21")), 0x12C)
        for word in ("d0f82c31", "d1f82c21", "d0f82d21"):
            with self.assertRaises(ValueError):
                routes.slot_offset(bytes.fromhex(word))

    def test_signed_narrow_branch(self):
        self.assertEqual(routes.branch_target(0x90254E84, 0xE7E5), 0x90254E52)
        self.assertEqual(routes.branch_target(0x90254E4A, 0xE002), 0x90254E52)
        with self.assertRaises(ValueError):
            routes.branch_target(0x90254E4A, 0xD002)

    def test_report_shape_with_no_image(self):
        report = json.loads(routes.REPORT.read_text())
        for key, skipped in zip(routes.TABLES, ({0, 23, 24}, {0, 22, 23, 24})):
            table = report[key]["entries"]
            self.assertEqual([x["logical_id"] for x in table], list(range(29)))
            self.assertEqual({x["logical_id"] for x in table if x["vtable_slot_offset"] is None}, skipped)
            for x in table:
                if x["logical_id"] not in skipped:
                    self.assertLess(int(x["vtable_slot_offset"], 0), 0x1000)
                    self.assertEqual(int(x["top_menu_view_handler"], 0) % 2, 0)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            routes.analyze(bytes(256))


class MenuRouteEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("D3300_FIRMWARE"):
            raise unittest.SkipTest("Set D3300_FIRMWARE for C 1.02 B analysis")
        cls.data = Path(os.environ["D3300_FIRMWARE"]).read_bytes()
        cls.tables = routes.analyze(cls.data)
        cls.report = json.loads(routes.REPORT.read_text())

    def anchor(self, pc, raw):
        routes.check(self.data, pc, bytes.fromhex(raw))

    def direct(self, pc, expected, kind="bl"):
        jump, = thumb_branches(routes.at(self.data, pc, 4), base=pc)
        self.assertEqual(jump[:3], (0, expected, f"t32_{kind}_candidate"))

    def test_catalogue_and_independent_vtable_check(self):
        routes.verify(self.data, self.tables, self.report)
        bad = copy.deepcopy(self.report)
        bad["tbb3_view_action_router"]["entries"][1]["vtable_slot_offset"] = "+0x212C"
        with self.assertRaisesRegex(ValueError, "ID 1 mismatch"):
            routes.verify(self.data, self.tables, bad)
        top = json.loads((routes.REPORT.parent / "verified-menu-architecture.json").read_text())
        for off, row in top["classes"]["CMENUTopMenuView"]["slots"].items():
            self.assertEqual(routes.method(self.data, int(off, 0)), int(row["target"], 0))

    def test_value_sources_and_parameter_identity(self):
        self.anchor(0x90032B86, "2de9f041002488b00546039404940594069433f18bf801684a6903a99047")
        self.anchor(0x90032BE8, "019401aabdf80c10e86f20f2d4f878b101284dd120e0")
        # Only raw code 43 produces translator return 1, via movs r1,22 / movs r0,1.
        tbb = routes.at(self.data, 0x90252DAA, 59)
        self.assertEqual([i for i, x in enumerate(tbb) if 0x90252DAA + 2*x == 0x90252E50], [43])
        self.anchor(0x90252E50, "1621012011607047")
        self.anchor(0x90032C18, "f8f007fe04003bd0049830b1012806d0206801682046884732e0002100e001212046f8f00ffe1ae0")
        self.anchor(0x90032C46, "f8f0f0fd040024d0059838b101212046f8f001fe049818b1012102e00021f6e700212046f8f0f9fd05992046f8f0f7fd")
        for pc, dest in ((0x90032C18, 0x9012B82A), (0x90032C46, 0x9012B82A),
                         (0x90032C3A, 0x9012B85C), (0x90032C56, 0x9012B85C),
                         (0x90032C6A, 0x9012B860), (0x90032C72, 0x9012B864),
                         (0x90032C7C, 0x90032AFA)):
            self.direct(pc, dest)
        self.anchor(0x9012B810, "10b505f0e1fe264a0021c160012302600161c0e90513c16110bd")
        self.anchor(0x90032C76, "019922462846fff73dff2068016820468847")
        self.anchor(0x90032AFA, "70b50c461546fff713f938b101682a460b6921469847")
        self.anchor(0x9012B856, "016849680847c160704781617047c1617047")
        self.anchor(0x9012B8B0, struct.pack("<I", 0x9152BD0C).hex())
        self.anchor(0x9152BD0C, struct.pack("<II", 0x9012B857, 0x9012B869).hex())

    def test_four_router_choices_and_guards(self):
        # Query 5 zeroes both results before calling, then copies only on success.
        self.anchor(0x9025AD20, "7cb500230b600c461360154600936a460193406801684b68052198474ff07041884201d0b5487cbd009820600198286008467cbd")
        self.direct(0x9025AD68, 0x9025AD20)
        self.anchor(0x9025AD62, "6a4601a92046")
        self.anchor(0x9025AD6C, "f06860b300980128206820d9")
        self.anchor(0x9025ADAC, "2068c36c32462946204698477cbd436d32462946204698472068436cf2e7")
        self.anchor(0x9025ADCA, "2046fff778fc00980028206801d0036de9e7836ce7e7")
        self.anchor(0x90254DD8, "0446806a0d461746002846d0")
        self.anchor(0x90254DF0, "d0f878222046904760b1012d03d0092d01d00a2d06d120683146d0f800212046904790b1")
        self.anchor(0x90254E3A, "20682946d0f8142113e0")
        self.anchor(0x90254F36, "70b50446806a0d461646002829d02068d0f8101120468847a84204d12068d0f81c1120468847")
        self.assertEqual(routes.method(self.data, 0x278), 0x902569BA)
        self.anchor(0x902569BA, "0120c7e7")
        self.assertEqual(routes.branch_target(0x902569BC, 0xE7C7), 0x9025694E)
        self.anchor(0x9025694E, "7047")

    def test_table_handlers_and_conditional_continuations(self):
        self.anchor(0x90077540, "0268d2f830211047" * 3)
        self.anchor(0x90077528, "a0f10060e93805d12046def1b0f82046ddf117fe284670bd")
        self.direct(0x90077532, 0x90255696)
        self.direct(0x90077538, 0x9025516A)
        alt = self.tables["tbb4_view_action_router"]["entries"]
        self.assertEqual([x["logical_id"] for x in alt if x["immediate_bx_lr"] is False], [16])
        self.assertEqual(alt[16]["top_menu_view_handler"], "0x90255B3E")
        self.anchor(0x90255B3E, "10b50446fff73af9bd49884207d12046fff7a2fd2046bde81040fff707bb10bd")
        self.anchor(0x90255E3C, "97050008")
        self.direct(0x90255B4E, 0x90255696)
        self.direct(0x90255B58, 0x9025516A, "b")
