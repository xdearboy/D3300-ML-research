"""Stock view selector coverage. The numeric domain is independent of button IDs."""
from collections import defaultdict
import csv
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import d3300_menu_factory as factory


class FactoryIndex(unittest.TestCase):
    def test_digest_and_instruction_boundaries(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            list(factory.routes(bytes(64)))
        with self.assertRaisesRegex(ValueError, "Thumb BL"):
            factory.bl(bytes(4), factory.BASE)
        # Second halfword of a 32-bit instruction must never match a literal load.
        fake = bytes.fromhex("00f1 0048 70bd 0148")
        self.assertEqual(list(factory.instructions(fake, factory.BASE, len(fake))),
                         [(factory.BASE, 0xF100), (factory.BASE + 4, 0xBD70)])

    def test_unambiguous_coverage_except_for_eight(self):
        groups = defaultdict(list)
        with factory.REPORT.open(encoding="utf-8") as source:
            index = csv.DictReader(source)
            self.assertEqual(tuple(index.fieldnames), factory.FIELDS)
            for row in index:
                for span in row["selectors"].split():
                    ends = [int(x, 16) for x in span.split("-")]
                    for value in range(ends[0], ends[-1] + 1):
                        groups[value].append(row)
        self.assertEqual(set(groups), set(range(442)))
        self.assertEqual([x for x in groups if len(groups[x]) != 1], [8])
        self.assertEqual([(r["manager_28"], r["class"]) for r in groups[8]],
                         [("ne 0x15E", "CMENUTopMenuView"),
                          ("eq 0x15E", "CMENULclzMyMenuExtendView")])
        self.assertEqual(groups[0x13C][0]["class"], "CMENUMyMnuPositionView")
        self.assertEqual(groups[0x163][0]["class"], "CMENULclzMyMenuExtendView")
        self.assertEqual(groups[0xEC][0]["class"], "return_zero")
        self.assertEqual(groups[0xED][0]["class"], "CMENUSharedView")
        rows = [r for choices in groups.values() for r in choices]
        self.assertEqual(sum(r["class"] == "return_zero" for r in rows), 111)
        self.assertEqual(sum(r["class"] == "CMENUSharedView" for r in rows), 220)
        self.assertEqual(len({r["vtable"] for r in rows if r["vtable"]}), 86)
        for row in rows:
            field = {"return_zero": "", "CMENUSharedView": "0xA8"}.get(row["class"], "0x98")
            self.assertEqual(row["selector_field"], field)


class FactoryRom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("D3300_FIRMWARE"):
            raise unittest.SkipTest("Set D3300_FIRMWARE to decoded C 1.02 B")
        cls.data = Path(os.environ["D3300_FIRMWARE"]).read_bytes()
        cls.rows = list(factory.routes(cls.data))

    def test_all_rows_from_image(self):
        self.assertEqual(factory.render(self.rows), factory.REPORT.read_text(encoding="utf-8"))
        self.assertEqual(len(self.rows), 88)
        vtable = 0x9151DB70
        name = factory.word(self.data, factory.word(self.data, vtable - 4) + 4)
        self.assertEqual(factory.at(self.data, name, 19), b"16CMENUViewCreator\0")

    def test_two_views_share_setup_pair_method(self):
        for selector, table, entry, site in [(0x13C, 0x9152FCB4, 0x9005FF36, 0x9005FF3C),
                                            (8, 0x9151D874, 0x900766C0, 0x900766C8)]:
            row, = [r for r in self.rows if selector in r[0] and r[6] == table]
            self.assertEqual(row[-1], "0x98")
            self.assertEqual(factory.word(self.data, table + 0x14), entry | 1)
            self.assertEqual(factory.bl(self.data, site), 0x90255E56)

    def test_capstone_confirms_calls_and_stores(self):
        try:
            from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
        except ImportError:
            self.skipTest("Optional independent check requires capstone")
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        md.detail = True
        for ids, _, pc, target, ctor, store, table, name, _ in self.rows:
            if target is None:
                continue
            with self.subTest(selector=ids[0], view=name):
                call = next(md.disasm(factory.at(self.data, pc + 4, 4), pc + 4))
                self.assertEqual(call.mnemonic, "bl")
                self.assertEqual(call.operands[0].imm & 0xFFFFFFFF, target)
                body = list(md.disasm(factory.at(self.data, target, 44), target))
                self.assertIn(ctor, [i.operands[0].imm & 0xFFFFFFFF for i in body if i.mnemonic == "bl"])
                code = list(md.disasm(factory.at(self.data, ctor, store + 4 - ctor), ctor))
                write, = [i for i in code if i.address == store]
                self.assertEqual(write.mnemonic, "str")
                loads = [i for i in code if i.address < store and i.mnemonic == "ldr"
                         and "[pc," in i.op_str and i.operands[0].reg == write.operands[0].reg]
                ldr = loads[-1]
                literal = ((ldr.address + 4) & ~3) + ldr.operands[1].mem.disp
                self.assertEqual(factory.word(self.data, literal), table)
