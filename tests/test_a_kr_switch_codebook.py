"""Static D3300 A codebook and byte transfer to the switch snapshot."""
from struct import unpack_from
import unittest

from tests.test_b_kr_transport import stock


class KrSwitchCodebook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = stock("D3300_A_FIRMWARE", "a860_010101.bin")

    def test_snapshot_writer(self):
        image = self.a
        self.assertEqual(unpack_from(">3I", image, 0xA3A34),
                         (0xFFFF4850, 0xFFFF5714, 0xFFFF48C4))
        self.assertEqual(image[0x369FC:0x36A0C], bytes.fromhex(
            "f7d7 4eea f227 4e14 9ee0 9e61 653b 9ea2"))
        self.assertEqual(image[0x36B64:0x36B68], bytes.fromhex("a541 c752"))
        self.assertEqual(image[0x3688C:0x36892], bytes.fromhex("1a1f da7e 6500"))

    def test_decoder_uses_high_nibble_and_one_hot_table(self):
        image = self.a
        self.assertEqual(image[0x3636C:0x36382], bytes.fromhex(
            "f7ff 4dff f0c9 4d05 f7ff 4cff f0cb 4c0b 1a1f d913 6500"))
        self.assertEqual(image[0x3645C:0x36460], bytes.fromhex("a4c0 e692"))
        self.assertEqual(image[0x364A2:0x364B8], bytes.fromhex(
            "464f 5a0c f7ff 6019 e288 f7d7 4bea e269 f1a7 9a54 ea80"))
        values = []
        for target in unpack_from(">12I", image, 0xA39B4):
            self.assertEqual(target & 1, 1)
            offset = (target & ~1) - 0xBFC00000
            op, = unpack_from(">H", image, offset)
            self.assertEqual(op >> 8, 0x6A)  # LI v0, immediate byte
            values.append(op & 0xFF)
        self.assertEqual(values, [1, 4, 2, 16, 0, 8, 0, 64, 128, 0, 0, 32])
        self.assertEqual([i for i, value in enumerate(values, 1) if value & 4], [2])
