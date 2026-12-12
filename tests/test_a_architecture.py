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

    def test_alternate_path_record_loops(self):
        # TX three-operand MULT and two MTLO / MADD / MFLO loops.
        self.assertEqual(self.words(0x4E4C, 9), (
            0x34020028, 0x01828818, 0x3C03FFFF, 0x24633C04, 0x02231021,
            0x00402821, 0x25900001, 0x77F00B5E, 0x02002021))
        self.assertEqual(self.words(0x4EEC, 3), (0x2D82000D, 0x5440FFD6, 0x01809021))
        cursor = 0xFFFF3C04 + 13 * 0x28
        for offset, size, callee in [(0x4F04, 14, 0x3E10), (0x4F44, 2, 0x3F24)]:
            self.assertEqual(self.words(offset, 13), (
                0x24420000 | (cursor & 65535), 0x00400013, 0x34020008, 0x71820000,
                0x00001012, 0x00402821, 0x25900001, 0x77F00000 | (callee >> 2),
                0x02002021, 0x320C00FF, 0x2D820000 | size, 0x5440FFF4, 0x3C02FFFF))
            cursor += 8 * size
        self.assertEqual(cursor, 0xFFFF3E8C)

    def test_metadata_copy_on_alternate_path(self):
        self.assertEqual(self.words(0x4FC4, 6), (
            0x34060008, 0x3C05BFC0, 0x24A57FB0, 0x3C04FFFF, 0x77F0026D, 0x24843F1C))
        self.assertEqual(self.image[0x09B4:0x09E4], bytes.fromhex(
            "64a1670567e667a467d067674ffff000230a67054d0167664e01a340c0406767"
            "4ffff7ff2b166744f00010006421e8a0"))
        self.assertEqual(self.image[0x7FB0:0x7FB8], bytes.fromhex("0101010015081014"))
        self.assertTrue(self.image[0x7FB8:].startswith(b"D3300  Firmware A Copyright Nikon Corp."))
        self.assertEqual(self.words(0x4FDC, 14), (
            0x3C02FFFF, 0x24423F24, 0x3C03FFFF, 0x24634BF8, 0x244B0003, 0x806A0000,
            0x000A5600, 0x000A5603, 0xA04A0000, 0x24420001, 0x144BFFFA, 0x24630001,
            0x0FF0140D, 0))

    def test_four_copies_of_the_same_metadata_sequence(self):
        size = 0x50
        block = self.image[0x4FC4:0x4FC4 + size]
        # Repeat the check on word boundaries across the entire A image.
        candidates = []
        for offset in range(0, len(self.image) - size + 1, 4):
            if self.image[offset:offset + size] == block:
                candidates.append(offset)
        self.assertEqual(candidates, [0x4B48, 0x4BD4, 0x4DB8, 0x4FC4])
        for offset in candidates:
            self.assertEqual(self.words(offset + size - 4, 1), (0,))

    def test_conditional_entry_to_first_metadata_copy(self):
        self.assertEqual(self.words(0x2768, 11), (
            0x3C02BFC0, 0x904247F8, 0x34030001, 0x14430007, 0,
            0x3C020000, 0x9042FFE8, 0x10400003, 0, 0x0FF007C2, 0x34040005))
        self.assertEqual(self.words(0x1F08, 6), (
            0x27BDFFF8, 0xAFBF0004, 0x3C0BBFC0, 0x8D6B47FC, 0x0160F809, 0))
        self.assertEqual(self.image[0x47F8], 0)  # Actual ROM value skips 0x278C.
        self.assertEqual(self.words(0x47FC, 1), (0xBFC0492C,))
        self.assertEqual(self.words(0x49D4, 16), (
            0x34020001, 0x5182FFE0, 0x34020004, 0x34020002, 0x5182FFE1, 0x34060000,
            0x34020003, 0x5182FFE4, 0x34020005, 0x34020004, 0x5182FFEC, 0x34020006,
            0x34020005, 0x5182FFEF, 0x34020007, 0x0BF012AF))
        self.assertEqual(self.words(0x49C8, 3), (0x3C03FFFF, 0x0BF01284, 0xAC623C00))
        self.assertEqual(self.words(0x4A10, 2), (0x0BF012AF, 0x340C0000))
