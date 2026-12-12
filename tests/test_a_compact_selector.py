"""Static MIPS16 selector control-flow checks for D3300 C 1.02 A image."""
import hashlib
import json
import os
from pathlib import Path
import struct
import unittest


BASE = 0xBFC00000


class ACompactSelector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.environ.get("D3300_A_FIRMWARE")
        if not path:
            raise unittest.SkipTest("Set D3300_A_FIRMWARE to decoded a860_010101.bin")
        cls.image = Path(path).read_bytes()
        manifest = Path(__file__).resolve().parents[1] / "reports/verified-container-manifest.json"
        entry = next(e for e in json.loads(manifest.read_text())["entries"]
                     if e["name"] == "a860_010101.bin")
        if (len(cls.image) != entry["length"] or
                hashlib.sha256(cls.image).hexdigest() != entry["sha256"]):
            raise AssertionError("Unexpected C 1.02 A image")

    def halfwords(self, offset, count):
        return struct.unpack_from(f">{count}H", self.image, offset)

    def words(self, offset, count):
        return struct.unpack_from(f">{count}I", self.image, offset)

    def test_jalx_entry_and_two_proven_callers(self):
        self.assertEqual(self.words(0x5068, 2), (0x77F04482, 0x34040002))
        self.assertEqual(self.words(0x15550, 2), (0x77F04482, 0x34040001))
        callers = []
        for offset in range(0, len(self.image) - 3, 4):
            word = int.from_bytes(self.image[offset:offset + 4], "big")
            if word >> 26 == 0x1D:
                target = (((BASE + offset + 4) & 0xF0000000) |
                          ((word & 0x03FFFFFF) << 2))
                if target == BASE + 0x11208:
                    callers.append(offset)
        self.assertEqual(callers, [0x5068, 0x15550])

    def test_selector_mapping_and_shared_store(self):
        # move a3,a0; branch to load/compare block; li v0,1 case;
        # shared store and compact return; remaining result stubs.
        self.assertEqual(self.halfwords(0x11208, 18), (
            0x67E4, 0xF000, 0x1012, 0x6A01, 0xCB40, 0xE8A0,
            0x6A02, 0xF7FF, 0x101B, 0x6A03, 0xF7FF, 0x1018,
            0x6A04, 0xF7FF, 0x1015, 0x6A05, 0xF7FF, 0x1012))
        self.assertEqual(self.halfwords(0x1122C, 1), (0x6A06,))
        self.assertEqual(self.branch(0x1120A, 0x1000), 0x11232)
        for i in range(5):
            site = 0x1123A + 6 * i
            self.assertEqual(self.halfwords(site, 1)[0], (0x7401 if not i else 0x7701 + i))
            case = self.branch(site + 2, 0x6000)
            self.assertEqual(self.halfwords(case, 1)[0], 0x6A01 + i)
            self.assertEqual(self.branch(case + 2, 0x1000) if i else case + 2, 0x11210)
        self.assertEqual(self.branch(0x11258, 0x1000), 0x1122C)
        self.assertEqual(self.branch(0x1122E, 0x1000), 0x11210)

    def extended(self, offset, opcode):
        prefix, insn = self.halfwords(offset, 2)
        self.assertEqual(prefix & 0xF800, 0xF000)
        self.assertEqual(insn & 0xFFE0, opcode)
        return ((prefix & 31) << 11) | (prefix & 0x7E0) | (insn & 31)

    def branch(self, offset, opcode):
        imm = self.extended(offset, opcode)
        return offset + 4 + 2 * ((imm ^ 0x8000) - 0x8000)

    def test_tx_lui_then_load_literal(self):
        # Extended TX LUI v1,imm / LW v1,disp(v1). See reports/a-compact-selector.md.
        upper = self.extended(0x11232, 0x4BE0)
        displacement = self.extended(0x11236, 0x9B60)
        address = (upper << 16) + ((displacement ^ 0x8000) - 0x8000)
        self.assertEqual(address, 0xBFCA15B8)
        self.assertEqual(self.words(address - BASE, 1), (0xFFFF3BC4,))
        self.assertEqual(self.halfwords(0x11210, 2), (0xCB40, 0xE8A0))
