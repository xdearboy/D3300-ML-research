"""Static D3300 C 1.02 anchors for PE3 and its conditional top-menu route."""
import struct
import unittest

from tests.test_b_kr_transport import at, bl, check, half, stock, word


class KrMenuCandidate(unittest.TestCase):
    def test_pe3_stable_bit_and_merge(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(struct.unpack_from(">3I", a, 0xA3D58),
                         (0xFF004380, 0xFFFF5890, 0xFFFF5878))
        for offset, expected in {
            0x39460: "9940 65b2",
            0x39470: "9961 6573 9902",
            0x3959C: "6a00 eea8 fd63 f0006101 6a01 f000408d 7201",
            0x395B4: "f840 f0006104 ee68 fa4d",
            0x395C8: "fd40 f0006104 ee68 f94d",
            0x36394: "9a20 9aa1 9ac2 9ae3",
            0x363E2: "65df fd4d 65de fbe4",
        }.items():
            want = bytes.fromhex(expected)
            self.assertEqual(a[offset:offset+len(want)], want, f"{offset:#x}")
        self.assertEqual(struct.unpack_from(">2I", a, 0xA39AC),
                         (0xFFFF48C4, 0xFFFF5890))

    def test_press_and_release_routes_are_distinct(self):
        b = stock("D3300_FIRMWARE", "b860_102.bin")
        self.assertEqual(half(b, 0x90252DE6), 0x2101)
        self.assertEqual(half(b, 0x90252E40), 0x211B)
        self.assertEqual(struct.unpack("<2I", at(b, 0x916B5888 + 8 * 0x0B, 8)),
                         (0x103E3C8C, 0x00000100))
        self.assertEqual(bl(b, 0x900FDE1E), 0x9013DD94)
        for base, pc, offset, method in (
            (0x90254E1C, 0x90254F1E, 0x17C, 0x90077CBC),
            (0x90254F64, None, 0x1E4, 0x90255B6C),
        ):
            target = base + 2 * at(b, base + 27, 1)[0]
            if pc is not None:
                self.assertEqual(target, pc)
            self.assertEqual(half(b, target + 4) & 0xFFF, offset)
            self.assertEqual(word(b, 0x9151D874 + offset), method | 1)
        check(b, 0x90077CDC, bytes.fromhex("ddf1e0be"))
        self.assertEqual(bl(b, 0x90255AD8), 0x90255696)
        self.assertEqual(bl(b, 0x90255ADE), 0x9025516A)
        self.assertEqual(half(b, 0x90255B6C), 0x4770)
