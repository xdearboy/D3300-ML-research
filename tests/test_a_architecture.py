"""Static C 1.02 A-image control flow. No emulation or firmware writes."""
import hashlib
import json
import os
from pathlib import Path
import struct
import unittest


BASE = 0xBFC00000  # Working mapping, independently supported by reset literals.


class AArchitecture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.environ.get("D3300_A_FIRMWARE")
        if not path:
            raise unittest.SkipTest("Set D3300_A_FIRMWARE to decoded a860_010101.bin")
        cls.image = Path(path).read_bytes()
        manifest = Path(__file__).resolve().parents[1] / "reports/verified-container-manifest.json"
        entry = next(e for e in json.loads(manifest.read_text())["entries"]
                     if e["name"] == "a860_010101.bin")
        if len(cls.image) != entry["length"] or hashlib.sha256(cls.image).hexdigest() != entry["sha256"]:
            raise AssertionError("Unexpected C 1.02 A image")

    def words(self, offset, count):
        return struct.unpack_from(f">{count}I", self.image, offset)

    def test_reset_and_status_branch(self):
        lui, addiu, jr, delay = self.words(0, 4)
        self.assertEqual((lui >> 16, addiu >> 16, jr, delay),
                         (0x3C1A, 0x275A, 0x03400008, 0))
        target = ((lui & 0xFFFF) << 16) + struct.unpack_from(">h", self.image, 6)[0]
        self.assertEqual(target, BASE + 0x500)
        self.assertEqual(self.words(target - BASE, 5),
                         (0x401B6000, 0x3C1A0008, 0x037AD824, 0x13600005, 0))
        self.assertEqual(self.words(0x514, 4), (0x3C08BFC0, 0x25084E20, 0x01000008, 0))
        self.assertEqual(self.words(0x4E20, 2), (0x27BDFFF0, 0xAFBF000C))
        self.assertEqual(self.words(0x524, 3), (0x341B0052, 0x3C1AFF00, 0xA35B4F03))

    def test_initial_sp_and_gp(self):
        self.assertEqual(self.words(0x564, 7), (
            0x3C1DBFC0, 0x8FBD4804, 0x3C08BFC0, 0x8D084808,
            0x03A8E821, 0x001DE8C2, 0x001DE8C0))
        self.assertEqual(sum(self.words(0x4804, 2)) & 0xFFFFFFF8, 0xFFFFFFE0)
        self.assertEqual(self.words(0x5A4, 2), (0x3C1C0001, 0x279C8000))

    def test_jalx_switches_beyond_first_64k(self):
        self.assertEqual(self.words(0x500C, 2), (0x0FF0140D, 0))  # jal 0xbfc05034
        instruction, delay = self.words(0x5068, 2)
        self.assertEqual((instruction >> 26, delay), (0x1D, 0x34040002))
        target = ((BASE + 0x506C) & 0xF0000000) | ((instruction & 0x03FFFFFF) << 2)
        self.assertEqual(target, BASE + 0x11208)
        # MIPS16 entry, extended branch, li v0,1 / sh v0,0(v1) / jrc ra.
        self.assertEqual(struct.unpack_from(">6H", self.image, target - BASE),
                         (0x67E4, 0xF000, 0x1012, 0x6A01, 0xCB40, 0xE8A0))

    def test_mips32_epilogues_in_later_regions(self):
        for offset, frame, saved_s0 in ((0x15628, 0x10, 0), (0x61B18, 0x58, 0x38)):
            with self.subTest(offset=hex(offset)):
                self.assertEqual(self.words(offset - 8, 4), (
                    0x8FB10000 | (saved_s0 + 4), 0x8FB00000 | saved_s0,
                    0x03E00008, 0x27BD0000 | frame))
