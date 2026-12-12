"""Static D3300 A source-state merge anchors."""
from struct import unpack_from
import unittest

from tests.test_b_kr_transport import stock


class KrSwitchMerge(unittest.TestCase):
    def test_literal_table_and_direct_writes(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">4I", image, 0xA39A4),
                         (0xFFFF597C, 0xFFFF58A8, 0xFFFF48C4, 0xFFFF5890))
        self.assertEqual(image[0x3638C:0x3639C], bytes.fromhex(
            "f7d7 4aea f1a7 4a04 9a20 9aa1 9ac2 9ae3"))
        for pc, offset, bit, dest in (
            (0x3639C, 2, 7, 4), (0x363D0, 4, 0, 1), (0x363E2, 13, 2, 7),
        ):
            with self.subTest(pc=hex(pc)):
                self.assertEqual(unpack_from(">4H", image, pc),
                                 (0x65DF, 0xFD00 | (bit << 5) | offset,
                                  0x65DE, 0xFB04 | (dest << 5)))

    def test_or_controls(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(image[0x363A4:0x363B8], bytes.fromhex(
            "a543 f000 4a81 a763 f000 4b81 ea6d ea11 651a fba4"))
        self.assertEqual(image[0x363B8:0x363D0], bytes.fromhex(
            "a544 e28a f000 4a81 a764 e38a f000 4b81 ea6d ea11 651a fb44"))

    def test_gpio_sources_and_sample_filter(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">3I", image, 0xA3D58),
                         (0xFF004380, 0xFFFF5890, 0xFFFF5878))
        check_points = {
            0x39464: "6f00 65da fd43 f000 6101 6f01",
            0x39474: "9902 40c2 7701 65de f000 610a",
            0x39480: "f8e0 f000 6104 65db fae2 f000 100b fae0",
            0x39494: "fde0 f000 6104 ee68 f9e2 f000 1001 f9e0",
            0x394EA: "40a4",  # Previous sample address = FFFF5878+4.
            0x39518: "6c00 f71f 4ae0 f108 4a03 65da fd00 f000 6101 6c01",
            0x3952C: "7401 65dd f000 610a f800 f000 6104 ee68 fa04 f000 100b fa00",
            0x39548: "fd00 f000 6104 ee68 f904 f000 1001 f900",
        }
        for offset, raw in check_points.items():
            expected = bytes.fromhex(raw)
            self.assertEqual(image[offset:offset+len(expected)], expected)
        for site in (0x393A4, 0x3A4C0):
            first, second = unpack_from(">2H", image, site)
            self.assertEqual(first & 0xFC00, 0x1800)
            immediate = ((first & 31) << 21) | (((first >> 5) & 31) << 16) | second
            self.assertEqual(0xB0000000 | (immediate << 2), 0xBFC39454)
