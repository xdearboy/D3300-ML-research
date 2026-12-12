"""Static checks for A-image startup bytes; no emulation or firmware writes."""
import hashlib
import json
import os
from pathlib import Path
import struct
import unittest


BASE = 0xBFC00000


class AStartup(unittest.TestCase):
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

    def words(self, offset, count):
        return struct.unpack_from(f">{count}I", self.image, offset)

    def test_post_gp_startup_and_copy_zero_loops(self):
        self.assertEqual(self.words(0x5A8, 4),
                         (0x279C8000, 0x34170000, 0x341B0003, 0x3C1AFF00))
        self.assertEqual(self.words(0x5B8, 8), (
            0xA35B1906, 0x341B0034, 0x3C1AFF00, 0xA35B1907,
            0x341B0035, 0x3C1AFF00, 0xA35B1907, 0x0000000F))
        self.assertEqual(self.words(0x5E0, 6), (
            0x3C1AFF00, 0x935A1907, 0x335A0002, 0x341B0002, 0x135BFFFB, 0))
        self.assertEqual(self.words(0x640, 4), (0x3C08BFC0, 0x25080A50, 0x0100F809, 0))
        for site, skip in ((0xA5C, 0xAA8), (0xB30, 0xB6C), (0xB6C, 0xBA8), (0xBA8, 0xBE4)):
            self.assertEqual(self.words(site, 2),
                             (0x258C0000, 0x51800000 | ((skip - site - 8) // 4)))
        self.assertEqual(self.words(0xAA4, 7), (
            0x3C0C0000, 0x258C0004, 0x51800011, 0x3C0C0000,
            0x3C0D0000, 0x25ADFFF8, 0x3C0EBFC0))
        self.assertEqual(self.words(0xAF0, 5), (
            0x3C0C0000, 0x258C36CC, 0x5180000D, 0x3C0C0000, 0x3C0D0000))
        self.assertEqual(self.words(0xAC4, 7), (
            0x25CE4928, 0x01A07821, 0x25AD0001, 0x01C08021, 0x25CE0001, 0x92020000, 0xA1E20000))
        self.assertEqual(self.words(0xB08, 5), (0x25ADC92C, 0x01A07021, 0x25AD0001, 0x34020000, 0xA1C20000))
        self.assertEqual(self.words(0x4928, 1), (1,))

        # J goes straight to the test, so even the first store requires a taken branch.
        ends = []
        for count, dst, jump, test, body, tmp in [
            (0xAA8, 0xAB8, 0xAC0, 0xAE0, 0xAC8, 15),
            (0xAF4, 0xB08, 0xB04, 0xB1C, 0xB0C, 14),
        ]:
            self.assertEqual(self.words(jump, 1)[0], 0x0BF00000 | (test >> 2))
            self.assertEqual(self.words(test, 4), (
                0x01800021 | (tmp << 11), 0x2C020001 | (tmp << 21),
                0x10400000 | (((body - test - 12) // 4) & 0xFFFF), 0x258CFFFF))
            n = self.words(count, 1)[0] & 0xFFFF
            start = struct.unpack_from(">h", self.image, dst + 2)[0] & 0xFFFFFFFF
            ends.append((start, start + n))
        self.assertEqual(ends, [(0xFFFFFFF8, 0xFFFFFFFC), (0xFFFFC92C, 0xFFFFFFF8)])

    def test_word_clears_and_conditional_calls(self):
        for site, end, lower, upper in [
            (0xBE4, 0xC04, 0xFFFF4000, 0xFFFF94D0),
            (0xC14, 0xC34, 0xFFFF0000, 0xFFFF1C94),
            (0xC50, 0xC70, 0xFFFF1C94, 0xFFFF3F60),
            (0xC88, 0xCA8, 0xFFFF3F60, 0xFFFF3FF8),
        ]:
            # The first LUI is in the delay slot of BEQZL at 0xBAC on this path.
            base = 0xBB0 if site == 0xBE4 else site - 4
            self.assertEqual(self.words(base, 1)[0], 0x3C0CFFFF)
            self.assertEqual(self.words(site, 4), (
                0x258C0000 | (lower & 0xFFFF), 0x3C0D0000 | (((upper + 0x8000) >> 16) & 0xFFFF),
                0x0BF00000 | (end >> 2), 0x25AD0000 | (upper & 0xFFFF)))
            self.assertEqual(self.words(end - 16, 7), (
                0x01807021, 0x258C0004, 0x34020000, 0xADC20000, 0x018D102B, 0x5440FFFB, 0x01807021))
        self.assertEqual(self.words(0x15564, 4), (0x3C02FFFF, 0x90424555, 0x34030001, 0x5443001A))
        self.assertEqual(self.words(0x155B4, 7), (
            0x0FF00313, 0xA062454C, 0x32020004, 0x54400012, 0x3C02FFFF, 0x0FF00321, 0))
        self.assertEqual(self.words(0x155E4, 9), (
            0x3C02FFFF, 0x90423FF0, 0x000217C0, 0x000217C2, 0x34030001, 0x14430007, 0, 0x0FF00313, 0))

    def test_startup_calls_and_table_handoff_path(self):
        self.assertEqual(self.words(0x660, 8), (
            0xA5090000, 0x3C080100, 0x25080000, 0x44C8F800,
            0x3C08BFC1, 0x25085860, 0x0100F809, 0))
        self.assertEqual(self.words(0x1586C, 4), (0x3C10BFC1, 0x8E10B004, 0x0200F809, 0x34040001))
        self.assertEqual(self.words(0xB004, 1), (0xBFC0B088,))
        self.assertEqual(self.words(0x680, 2), (0x3C08BFC1, 0x250854BC))
        self.assertEqual(self.words(0x688, 6), (
            0x0100F809, 0, 0x3C08BFC0, 0x250811A4, 0x01000008, 0))
        self.assertEqual(self.words(0x11A4, 8), (
            0x27BDFFF8, 0xAFBF0004, 0xAFB00000, 0x3C020000,
            0x9442FFE4, 0x34100000, 0x34420001, 0x3C030000))
        self.assertEqual(self.words(0x1208, 12), (
            0x3C03BFC0, 0x8C634808, 0x3C0BBFC0, 0x8D6B4804,
            0x006B1821, 0x000318C2, 0x000318C0, 0x3C0B0000,
            0x0BF00497, 0xAD63FFF0, 0x001010C0, 0x3C03BFC0))
        self.assertEqual(self.words(0x1230, 12), (
            0x001010C0, 0x3C03BFC0, 0x24634628, 0x00625821,
            0x8D640000, 0x8D6B0004, 0x0160F809, 0, 0x0FF0037B,
            0x34040007, 0x26100001, 0x3C02BFC0))
        self.assertEqual(self.words(0x1260, 4), (0x904247E1, 0x0202102A, 0x5440FFF2, 0x001010C0))
        self.assertEqual(self.image[0x47E1], 5)
        self.assertEqual(self.words(0x4628, 10), (0, 0xBFC02058, 13, 0xBFC025C8, 14, 0xBFC01E64,
                                                2, 0xBFC01F2C, 0, 0xBFC00E3C))
        self.assertEqual(self.words(0x1298, 6), (0x0FF006FC, 0, 0x8FBF0004, 0x8FB00000, 0x03E00008, 0x27BD0008))
