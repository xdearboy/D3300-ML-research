"""Static checks of all eight data paths for byte 0 of Kr 0x11."""
import unittest
from struct import unpack_from

from tests.test_b_kr_transport import at, bl, check, half, stock, word


class SwitchByteZero(unittest.TestCase):
    def test_a_packing(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">II", image, 0xA3E24), (0xFFFF4D10, 0xFFFF4850))
        pairs = []
        for i in range(8):
            src_fp, extract, dst_fp, insert = unpack_from(">4H", image, 0x3A1AC + 8*i)
            self.assertEqual((src_fp, dst_fp), (0x65DC, 0x65D8))  # FP <- a0, FP <- s0
            self.assertEqual((extract & 0xFF1F, insert & 0xFF1F), (0xFD12, 0xFB00))
            pairs.append(((extract >> 5) & 7, (insert >> 5) & 7))
        self.assertEqual(pairs, list(zip((2, 6, 0, 4, 1, 3, 7, 5), range(7, -1, -1))))

    def test_a_second_reader_and_reset(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">II", image, 0xA4AE4), (0xFFFF57D4, 0xFFFF4850))
        self.assertEqual(image[0x4302A:0x43046], bytes.fromhex(
            "f7d7 49ea f2e9 4904 99a0 9901 f010 40e2 a052 f000 2a03 65dd f90d f98d"))
        self.assertEqual(unpack_from(">2I", image, 0xBE0), (0x3C0CFFFF, 0x258C4000))
        self.assertEqual(unpack_from(">5I", image, 0xBFC),
                         (0x34020000, 0xADC20000, 0x018D102B, 0x5440FFFB, 0x01807021))
        self.assertIn(0xFFFF4862 & ~3, range(0xFFFF4000, 0xFFFF94D0, 4))

    def test_b_events_and_ui_router(self):
        image = stock("D3300_FIRMWARE", "b860_102.bin")
        expected = (
            (0x9019AA22, 0x9019AA3C, 0x9019AA42), (0x9019AA4E, 0x9019AA68, 0x9019AA6E),
            (0x9019AA7A, 0x9019AA94, 0x9019AA9A), (0x9019AAA6, 0x9019AAC0, 0x9019AAC6),
            (0x9019AAD2, 0x9019AAEE, 0x9019AAF4), (0x9019AB00, 0x9019AB1A, 0x9019AB20),
            (0x9019AB2C, 0x9019AB46, 0x9019AB4C), (0x9019AB58, 0x9019AB72, 0x9019AD66),
        )
        check(image, 0x90252DA6, bytes.fromhex("dfe8 01f0"))
        for i, (compare, arg, call) in enumerate(expected):
            for addr in (compare, compare+4):
                first, second = half(image, addr), half(image, addr+2)
                self.assertEqual(first & 0xFFF0, 0xF3C0)  # UBFX with MSB span 1
                self.assertEqual(second & 31, 0)
                self.assertEqual((((second >> 12) & 7) << 2) | ((second >> 6) & 3), 7-i)
            self.assertEqual(half(image, arg), 0x210C + i)
            self.assertEqual(bl(image, call), 0x9019A98A)
            tbb = 0x90252DAA
            self.assertEqual(half(image, tbb + 2*at(image, tbb + 0x0C+i, 1)[0]), 0x2101+i)
        # Bit 0 shares the call, but jumps past the other site's MOVS r1,#0x3E.
        branch = half(image, 0x9019AB76)
        self.assertEqual(branch & 0xF800, 0xE000)
        self.assertEqual(0x9019AB7A + 2 * (((branch & 0x7FF) ^ 0x400) - 0x400), 0x9019AD64)
