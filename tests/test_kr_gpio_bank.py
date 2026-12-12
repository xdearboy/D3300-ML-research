"""Static D3300 Kr byte 6/7 GPIO read and event-construction anchors."""
from struct import unpack_from
import unittest

from tests.test_b_kr_transport import at, bl, half, stock


class KrGPIOBank(unittest.TestCase):
    def test_gpio_sources_and_pack_bits(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">4I", image, 0xA3D68),
                         (0xFF004400, 0xFFFF4D22, 0xFFFF5890, 0xFFFF5878))
        offsets = (
            (0x39762, 6, 3, 0x39788, 0x3978C, 0x3A310, 7),
            (0x397AC, 5, 3, 0x397C6, 0x397CA, 0x3A322, 4),
            (0x397EA, 1, 3, 0x39806, 0x3980A, 0x3A332, 3),
            (0x3982A, 2, 3, 0x39842, 0x39846, 0x3A33E, 2),
            (0x39866, 4, 3, 0x3987E, 0x39882, 0x3A356, 1),
            (0x398A2, 0, 3, 0x398BA, 0x398BE, 0x3A364, 0),
            (0x398DE, 3, 3, 0x398F6, 0x398FA, 0x3A392, 7),
            (0x3991A, 7, 3, 0x39932, 0x39936, 0x3A3A6, 6),
            (0x3995E, 2, 0, 0x39976, 0x3997A, 0x3A3B4, 5),
            (0x399A2, 0, 0, 0x399BA, 0x399BE, 0x3A3C2, 4),
        )
        for read, bit, disp, steady, pending, pack, packet_bit in offsets:
            with self.subTest(read=hex(read)):
                self.assertEqual(unpack_from(">H", image, read)[0], 0xFD00 | (bit<<5) | disp)
                for write in (steady, pending):
                    self.assertEqual(unpack_from(">H", image, write)[0] >> 8, 0xFA)
                self.assertEqual(unpack_from(">H", image, pack)[0], 0xFA00 | packet_bit<<5)
        self.assertEqual(image[0x39954:0x3995C], bytes.fromhex("f71f 4ae0 f3c8 4a03"))
        self.assertEqual(image[0x39998:0x399A0], bytes.fromhex("f71f 4ae0 f308 4a03"))
        self.assertEqual(unpack_from(">I", image, 0xA3E40)[0], 0xFFFF480D)

    def test_b_events(self):
        d = stock("D3300_FIRMWARE", "b860_102.bin")
        self.assertEqual(at(d, 0x9019AA08+6, 2), bytes.fromhex("f9f8"))
        for address, shift, ctor, event in (
            (0x9019AD74, 23, 0x9019AD8E, 1), (0x9019ADA0, 20, 0x9019ADBA, 0x28),
            (0x9019ADCC, 19, 0x9019ADE6, 2), (0x9019ADF8, 18, 0x9019AE12, 3),
            (0x9019AE24, 17, 0x9019AE3E, 4), (0x9019AE50, 16, 0x9019AE6A, 0x15),
            (0x9019AEA0, 30, 0x9019AEBA, 6), (0x9019AECC, 29, 0x9019AEE6, 7),
            (0x9019AEF8, 28, 0x9019AF12, 0x0A),
        ):
            self.assertEqual(half(d, address) & 0xFFF0, 0xF3C0)
            op = half(d, address+2)
            self.assertEqual((((op >> 12) & 7) << 2) | ((op >> 6) & 3), shift)
            self.assertEqual(half(d, ctor), 0x2100 | event)
        self.assertEqual(at(d, 0x9019AE78, 6), bytes.fromhex("c90f b1ebd07f"))
        self.assertEqual(half(d, 0x9019AE8E), 0x2105)
        self.assertEqual(bl(d, 0x9019AE94), 0x9019A98A)
