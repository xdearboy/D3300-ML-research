"""Static D3300 C 1.02 Kr switch-state handoff from A snapshot to B observer."""
from struct import unpack
import unittest

from tests.test_b_kr_transport import stock, at, check, half, word, bl


class KrSwitchASnapshot(unittest.TestCase):
    def test_source_bit_to_outgoing_record(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        def a(pc, size):
            offset = pc - 0xBFC00000
            return image[offset:offset + size]

        self.assertEqual(unpack(">2I", a(0xBFCA3E24, 8)), (0xFFFF4D10, 0xFFFF4850))
        self.assertEqual(a(0xBFC3A19C, 16), bytes.fromhex("f7d7 49ea f627 4900 9960 653b 9901 9982"))
        self.assertEqual(a(0xBFC3A1AC, 8), bytes.fromhex("65dc fd52 65d8 fbe0"))
        extract, = unpack(">H", a(0xBFC3A1AE, 2))
        insert, = unpack(">H", a(0xBFC3A1B2, 2))
        self.assertEqual((extract & 31, (extract >> 5) & 7), (0x12, 2))
        self.assertEqual((insert & 31, (insert >> 5) & 7), (0, 7))
        self.assertEqual(a(0xBFCAB69C + 12 * 0x11, 12),
                         bytes.fromhex("12001e00 ffff4d10 ffff5e3c"))
        self.assertEqual(a(0xBFC3D680, 12), bytes.fromhex("9846 ee88 fa22 65da fa08 f700"))


class KrSwitchBObserver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = stock("D3300_FIRMWARE", "b860_102.bin")

    def test_switch_bit_and_logical_event(self):
        d = self.d
        self.assertEqual(word(d, 0x91478640 + 4 * 0x11), 0x104916C4)
        check(d, 0x9019A8AC, bytes.fromhex("10b5 1222 1121"))
        self.assertEqual(bl(d, 0x9019A8B2), 0x902B3088)
        self.assertEqual(word(d, 0x9019ACA0), 0x9152BD48)
        self.assertEqual(word(d, 0x9152BD48 + 0x18), 0x9019A96D)
        self.assertEqual(word(d, 0x9152BD48 + 0x1C), 0x9019A9B3)
        check(d, 0x9019AA04, bytes.fromhex("dfe8 05f0"))
        self.assertEqual(0x9019AA08 + 2 * at(d, 0x9019AA08, 1)[0], 0x9019AA1A)
        check(d, 0x9019AA22, bytes.fromhex("c1f3 c011 c0f3 c010 8142 0bd0"))
        check(d, 0x9019AA3C, bytes.fromhex("0c21 6a46 2046"))
        self.assertEqual(bl(d, 0x9019AA42), 0x9019A98A)
        check(d, 0x9019A9A4, bytes.fromhex("d0f8 7801 0168 0a68 1946 9047"))

    def test_observer_binding(self):
        d = self.d
        self.assertEqual(bl(d, 0x9004070C), 0x90165CBE)
        self.assertEqual(word(d, 0x9004073C), 0x1038DC54)
        check(d, 0x90165CC4, bytes.fromhex("094a 5160 1031 c3e9 0021"))
        self.assertEqual(bl(d, 0x900FD4F8), 0x90165CB8)
        check(d, 0x90165CB8, bytes.fromhex("0a48 4068 7047"))
        self.assertEqual(word(d, 0x90165CE4), 0x10128704)
        self.assertEqual(bl(d, 0x900FD506), 0x9013B9B2)
        pc = 0x9013B9B2
        data = ((pc + 4) & ~3) + 4 * (half(d, pc) & 0xFF)
        self.assertEqual(word(d, data) + 0x56C, 0x104916C4)
        check(d, pc, bytes.fromhex("4148 c167 00f2 6c50 c0f8 7811"))
        check(d, 0x901517C4, bytes.fromhex("7a49 0024 01f1 7402 0160 00f1 1001 a1e8 e401"))
        self.assertEqual(word(d, 0x91524B78), 0x90151EB7)
        check(d, 0x90151EB6, bytes.fromhex("1038 0ce7"))
        delta = half(d, 0x90151EB8) & 0x7FF
        self.assertEqual(0x90151EBC + 2 * ((delta ^ 0x400) - 0x400), 0x90151CD4)
