"""Static D3300 A input reads, sample filter and four-bit code table."""
import unittest
from struct import unpack_from

from tests.test_b_kr_transport import stock


class KrFourInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = stock("D3300_A_FIRMWARE", "a860_010101.bin")

    def test_gpio_sources_and_packing(self):
        image = self.a
        self.assertEqual(unpack_from(">4I", image, 0xA3D78),
                         (0xFF004280, 0xFFFF48C4, 0xFFFF5890, 0xFFFF5878))
        self.assertEqual(image[0x39A30:0x39A3A], bytes.fromhex("f71f 4ae0 f088 4a03 65da"))
        for read, insert, gpio, offset, raw_bit, active, opcode in (
            (0x39A0A, 0x39A18, 3, 3, 7, 0x6A01, 0x6A00),
            (0x39A1E, 0x39A2C, 2, 3, 6, 0x6A01, 0x6A00),
            (0x39A3A, 0x39A4A, 3, 0, 5, 0x6B01, 0x6B00),
            (0x39A50, 0x39A68, 1, 3, 4, 0x6F01, 0x6F00),
        ):
            self.assertEqual(unpack_from(">4H", image, read),
                             (0xFD00 | (gpio << 5) | offset, 0xF000, 0x6101, active))
            self.assertEqual(unpack_from(">H", image, insert)[0], 0xFB00 | raw_bit << 5)
            init = read-12 if offset == 0 else (0x39A02 if read == 0x39A0A else read-4)
            self.assertEqual(unpack_from(">H", image, init)[0], opcode)

    def test_filter_and_valid_combinations(self):
        image = self.a
        self.assertEqual(image[0x39A70:0x39A94], bytes.fromhex(
            "a7ea ebee 67fd 4f01 c760 eb6f eb11 a2c0 ee6c 6765 a5aa a780 ed8c "
            "eead ee11 c7c0 67e6 c3ea"))
        self.assertEqual(image[0x39A98:0x39A9E], bytes.fromhex("a240 676e c34a"))
        self.assertEqual(unpack_from(">3I", image, 0xA3D8C),
                         (0xFFFF58CB, 0xFFFF58CC, 0xFFFF5890))
        self.assertEqual(image[0x39BFE:0x39C02], bytes.fromhex("a640 c440"))
        table = unpack_from(">12I", image, 0xA3D9C)
        self.assertEqual({i for i, entry in enumerate(table, 1) if entry in (0xBFC39BB1, 0xBFC39C09)},
                         {1, 2, 3, 4, 6, 8, 9, 12})
        self.assertEqual({i for i, entry in enumerate(table, 1) if entry == 0xBFC39C0D},
                         {5, 7, 10, 11})
        self.assertEqual(image[0x39C14:0x39C2A], bytes.fromhex(
            "474f 5a0c f7ff 6018 e288 f7d7 4bea e269 f587 9a5c ea80"))
