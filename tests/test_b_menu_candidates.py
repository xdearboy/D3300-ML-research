"""D3300 stock MENU candidate and counterexample route anchors."""
from struct import unpack_from
import unittest

from tests.test_b_kr_transport import at, bl, check, half, stock, word
from tools.d3300_menu_routes import branch_target


class MenuCandidates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = stock("D3300_FIRMWARE", "b860_102.bin")

    def test_menu_view_requests_use_distinct_inputs(self):
        b = self.b
        for raw, logical, row, target in ((0x05, 18, 9, 0x900523FA),
                                          (0x0B, 27, 18, 0x90052354)):
            base = 0x90252DAA
            entry = base + 2 * at(b, base + raw, 1)[0]
            self.assertEqual(half(b, entry), 0x2100 | logical)
            base = 0x900522E8
            self.assertEqual(base + 2 * at(b, base + row, 1)[0], target)
        check(b, 0x9019AE78, bytes.fromhex("c90f b1ebd07f"))
        self.assertEqual(half(b, 0x9019AE8E), 0x2105)
        self.assertEqual(bl(b, 0x9019AE94), 0x9019A98A)
        for table in (0x91516850, 0x91519194):
            self.assertEqual(word(b, table + 0xA4), 0x9025B3DB)
        check(b, 0x90052402, bytes.fromhex("d0f8a410 2046 bde87040 0847"))
        self.assertEqual(half(b, 0x901FB8C6), 0x2F12)
        check(b, 0x901FB978, bytes.fromhex("d0f8a410 2046 8847"))
        self.assertEqual(half(b, 0x9025B3DA), 0x2101)
        self.assertEqual(branch_target(0x9025B3DC, half(b, 0x9025B3DC)), 0x9025B386)

    def test_request_type_and_destination(self):
        b = self.b
        check(b, 0x9025B39C, bytes.fromhex("0020 8df80000 8df80100"))
        self.assertEqual(bl(b, 0x9025B3A6), 0x90100770)
        self.assertEqual(bl(b, 0x9025B3B0), 0x90100798)
        rtti = word(b, 0x91521C94 - 4)
        self.assertEqual(at(b, word(b, rtti + 4), 20), b"18CMENUActivateParam")
        self.assertEqual(word(b, 0x9145FA24), 0)
        self.assertEqual(word(b, 0x9145FA28), 0x40000003)

    def test_pe3_view_selector_does_not_equal_application_request(self):
        b = self.b
        for pc, caller in ((0x90052372, 0x9005014C), (0x901FB932, 0x901FA624)):
            check(b, pc, bytes.fromhex("40f26d11"))
            self.assertEqual(bl(b, caller), 0x90263C4A)
        check(b, 0x90263C4A, bytes.fromhex("0160 7047"))
        check(b, 0x9004F4BA, bytes.fromhex("0621 80f8b810 0221 406a 08f2e5be"))
        check(b, 0x901FA478, bytes.fromhex("0621 80f87c10 0221 406a 5df006bf"))
        check(b, 0x902582A0, bytes.fromhex("40f29161 9847"))

    def test_separate_system_routes_for_both_inputs(self):
        b = self.b
        base = 0x903308A2
        self.assertEqual(base + 2 * at(b, base + 6, 1)[0], 0x903308F2)
        self.assertEqual(half(b, 0x903308F2), 0x2201)
        self.assertEqual(branch_target(0x903308F4, half(b, 0x903308F4)), 0x90330946)
        self.assertEqual(bl(b, 0x9033094A), 0x9033042A)
        check(b, 0x90330C02, bytes.fromhex("0b2f 3ed0"))
        self.assertEqual(branch_target(0x90330C8A, half(b, 0x90330C8A)), 0x90330C58)
        self.assertEqual(bl(b, 0x90330C5A), 0x90252D9E)
        self.assertEqual(bl(b, 0x90330C62), 0x902520F6)
        self.assertEqual(bl(b, 0x90330C74), 0x9033042A)
        self.assertEqual(bl(b, 0x90330C7E), 0x90330452)
        self.assertEqual(bl(b, 0x90330430), 0x90100770)

    def test_pe3_staging_does_not_read_the_accumulator_back(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">2I", a, 0xA3DD4), (0xFFFF58A8, 0xFFFF5890))
        for pc, expected in {
            0x39CD4: "9ae0 9ac1",
            0x39CE4: "65df",
            0x39D38: "a64d e28a f0004a81 a76d e38a f0004b81 ea6d 651a fb4d",
            0x363E2: "65df fd4d 65de fbe4",
            0x3A3D8: "676f 65db fde0 65d8 fb69",
            0x3D62E: "a649 a769 ea6a f0206104",
        }.items():
            data = bytes.fromhex(expected)
            self.assertEqual(a[pc:pc+len(data)], data, f"{pc:#x}")

    def test_resume_gate_reads_property_64(self):
        b = self.b
        self.assertEqual(word(b, 0x9151D6D8 + 0x28), 0x90252D81)
        check(b, 0x90252140, bytes.fromhex("0168 896a 8847 00b1 0224"))
        check(b, 0x90252D82, bytes.fromhex("0021 0422 6b46 0091 6421"))
        check(b, 0x90252D90, bytes.fromhex("0098 0128 01d0 0120 08bd 0020 08bd"))

    def test_pg3_sets_a_pending_bit_and_pe3_uses_only_the_stable_bit(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        for pc, expected in {
            0x398F6: "fa0d 65d8 fae1",
            0x3990E: "f90d",
            0x3A37A: "9200 a261 c067 40e7 6b00 c261 674e 65da f800 f0006102",
            0x3A392: "fae0",
            0x3A3D8: "676f 65db fde0 65d8 fb69",
        }.items():
            data = bytes.fromhex(expected)
            self.assertEqual(a[pc:pc+len(data)], data, f"{pc:#x}")
