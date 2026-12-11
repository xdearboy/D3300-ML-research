"""Recompute C 1.02 B branch destinations and compare them with the evidence."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from d3300_lab import BASE, RAM_MAP
from d3300_recon import thumb_branches
from d3300_tkernel_veneer_audit import EXPECTED_SHA256


class BRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("D3300_FIRMWARE"):
            raise unittest.SkipTest("Set D3300_FIRMWARE to decoded b860_102.bin")
        cls.image = Path(os.environ["D3300_FIRMWARE"]).read_bytes()
        if hashlib.sha256(cls.image).hexdigest() != EXPECTED_SHA256:
            raise AssertionError("Unexpected C 1.02 B SHA-256")

    def block(self, pc, length):
        offset = pc - BASE
        self.assertGreaterEqual(offset, 0)
        self.assertLessEqual(offset + length, len(self.image))
        return self.image[offset:offset + length]

    def word(self, pc):
        return int.from_bytes(self.block(pc, 4), "little")

    def a32_bl(self, pc):
        word = self.word(pc)
        self.assertEqual(word >> 24, 0xEB)
        delta = (word & 0x7FFFFF) - (word & 0x800000)
        return pc + 8 + 4 * delta

    def test_reset_and_initialization_literals(self):
        for pc, offset, target in ((BASE, 0x18, 0x90352FE0), (0x90352FE0, 0x1E0, 0x90352FE8)):
            self.assertEqual(self.word(pc), 0xE59FF000 | offset)
            self.assertEqual(self.word(pc + 8 + offset), target)
        active = []
        for i in range(6):
            pc = 0x9035302C + 24 * i
            row = []
            for reg in range(3):
                pos = pc + reg * 4
                op = self.word(pos)
                self.assertEqual(op & 0xFFFFF000, 0xE59F0000 | (reg << 12))
                row.append(self.word(pos + 8 + (op & 0xFFF)))
            self.assertEqual(self.block(pc + 12, 8), bytes.fromhex("032082e20320c2e3"))
            self.assertEqual(self.a32_bl(pc + 20), 0x903532A0)
            if row[2]:
                active.append(tuple(row))
        self.assertEqual(active, [entry[1:4] for entry in RAM_MAP])

    def test_relay_calls_to_shared_svc(self):
        # Paired one-shot and persistent BLX sites, A32 veneer, literal RAM
        # destination, call offset within its initial image, selector in r1.
        cases = (
            (0x9002700E, 0x900271C0, 0x90225FB8, 0x10039DA8, 0x1C, 0x80360500),
            (0x90027110, 0x900272BE, 0x90225F34, 0x10039C00, 0x1C, 0x802B0300),
            (0x9002713C, 0x900272EA, 0x90225F3C, 0x10039BD8, 0x18, 0x802A0200),
            (0x90027170, 0x9002731E, 0x90225FD0, 0x10039D58, 0x18, 0x80340200),
        )
        report = json.loads((ROOT / "reports/verified-persistent-dispatcher.json").read_text())
        _, src, dst, size, _ = RAM_MAP[0]
        for once, persistent, veneer, ram, offset, selector in cases:
            for site in (once, persistent):
                with self.subTest(site=hex(site)):
                    branch, = thumb_branches(self.block(site, 4), base=site)
                    self.assertEqual(branch[:3], (0, veneer, "t32_blx_candidate"))
            self.assertIn(f"0x{persistent:08X} blx 0x{veneer:08X}", json.dumps(report["procedures"]))
            self.assertEqual(self.word(veneer), 0xE51FF004)
            self.assertEqual(self.word(veneer + 4), ram)
            self.assertTrue(dst <= ram and ram + offset + 16 <= dst + size)
            call = src + ram - dst + offset
            self.assertEqual(self.word(call - 4), 0xE59F1008)  # ldr r1,[pc,#8]
            self.assertEqual(self.word(call + 12), selector)
            self.assertEqual(self.a32_bl(call), 0x915C10C4)
        self.assertEqual(self.block(0x915C10C4, 12), bytes.fromhex("10402de9 060000ef 1080bde8"))

    def test_relay_initializers_and_signal_error(self):
        for site, literal, tagged in ((0x90027058, 0x90027188, 0x90026FF1),
                                      (0x90027206, 0x90027334, 0x900271A5)):
            self.assertEqual(self.block(site, 4), bytes.fromhex("4b48 0590"))
            self.assertEqual(((site + 4) & ~3) + 0x4B * 4, literal)
            self.assertEqual(self.word(literal), tagged)
        # cmp, beq, mvn r0,#1, pop. Nonzero result maps to ~1 == -2.
        self.assertEqual(self.block(0x90027322, 10), bytes.fromhex("0028 01d0 6ff00100 10bd"))

    def type_name(self, table):
        self.assertEqual(self.word(table - 8), 0)
        info = self.word(table - 4)
        name = self.word(info + 4)
        return self.block(name, 100).split(b"\0", 1)[0]

    def test_button_and_guide_are_separate_tables(self):
        for table, name, first in (
            (0x91538D1C, b"24CSYSCAppButtonController", 0x90327548),
            (0x91538D2C, b"24CSYSCAppGuideSceneChange", 0x90338392),
        ):
            self.assertEqual(self.type_name(table), name)
            self.assertEqual((self.word(table), self.word(table + 4)), (first + 1, first + 3))
            self.assertEqual(self.block(first, 2), bytes.fromhex("7047"))
            branch, = thumb_branches(self.block(first + 2, 4), base=first + 2)
            self.assertEqual(branch[:3], (0, 0x90274C44, "t32_b_candidate"))

    def test_shared_menu_slot(self):
        names = set()
        for hit in re.finditer(struct.pack("<I", 0x9025A85F), self.image):
            table = BASE + hit.start() - 0x10
            if table % 4 or self.word(table - 8):
                continue
            info = self.word(table - 4)
            if not BASE <= info <= BASE + len(self.image) - 8:
                continue
            name = self.type_name(table)
            match = re.fullmatch(rb"(\d+)(CMENU\w*View)", name)
            if match and int(match[1]) == len(match[2]):
                names.add(name)
        self.assertIn(b"16CMENUTopMenuView", names)
        self.assertEqual(len(names), 80)

    def test_all_menu_targets_and_return_paths(self):
        menu = json.loads((ROOT / "reports/verified-ui-routing-catalogue.json").read_text())
        records = menu["tbb2_screen_event_filter"]["entries"]
        self.assertEqual(self.block(0x9025A860, 14), bytes.fromhex("6429 0446 0e46 1546 73d2 dfe801f0"))
        start = 0x9025A86E
        table = self.block(start, 100)
        self.assertEqual(len(records), 100)
        for i, n in enumerate(table):
            row = records[i]
            self.assertEqual((row["logical_id"], row["byte_offset"], int(row["target_pc"], 16)),
                             (i, n, start + 2 * n))
        self.assertEqual(start + 2 * table[0], 0x9025AA2E)
        self.assertEqual(self.block(0x9025A952, 2), bytes.fromhex("6ce0"))
        self.assertEqual(self.block(0x9025AA2E, 2), bytes.fromhex("70bd"))
        self.assertEqual(self.block(0x9025A8D2, 4), bytes.fromhex("002d3dd0"))
        self.assertEqual(self.block(0x9025A8E4, 4), bytes.fromhex("036c1be0"))
        self.assertEqual(self.block(0x9025A94A, 8), bytes.fromhex("2046 bde87040 1847"))
