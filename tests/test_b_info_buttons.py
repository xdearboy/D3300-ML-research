"""Static D3300 C 1.02 view dispatch and INFO versus i controls."""
import unittest

from tests.test_b_kr_transport import at, bl, check, half, stock, word
from tools.d3300_menu_routes import branch_target


class InfoButtons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = stock("D3300_FIRMWARE", "b860_102.bin")

    def test_raw_to_live_view_action(self):
        b = self.b
        for raw, logical, row, target in ((0x01, 13, 4, 0x9005237A),
                                           (0x0A, 21, 12, 0x900523A2)):
            base = 0x90252DAA
            entry = base + 2 * at(b, base + raw, 1)[0]
            self.assertEqual(half(b, entry), 0x2100 | logical)
            base = 0x900522E8
            self.assertEqual(base + 2 * at(b, base + row, 1)[0], target)
        check(b, 0x900522DC, bytes.fromhex("a5f10901 1429 76d2 dfe801f0"))
        for table in (0x9151CB48, 0x9151AE08, 0x9151B62C):
            self.assertEqual(word(b, table + 0x64), 0x90032CA5)
        for table in (0x91516850, 0x91519194, 0x9151AEB0):
            self.assertEqual(word(b, table + 0x10), 0x9025A85F)
            self.assertEqual(word(b, table + 0x40), 0x9025AD55)
        self.assertEqual(word(b, 0x91516850 + 0x44), 0x90052445)
        self.assertEqual(bl(b, 0x900524B8), 0x900522C8)
        check(b, 0x900524AC, bytes.fromhex("a06c 06d0 88b1"))
        check(b, 0x9005239E, bytes.fromhex("fff7cdbb"))
        self.assertEqual(bl(b, 0x90051B46), 0x9025A2D4)
        self.assertEqual(bl(b, 0x90051B6E), 0x9025A2CE)
        self.assertEqual(bl(b, 0x90051B78), 0x90258134)

    def test_i_uses_same_parameter_type_in_two_views(self):
        b = self.b
        self.assertEqual(word(b, 0x91516850 + 0xAC), 0x9025B435)
        self.assertEqual(word(b, 0x91519194 + 0x44), 0x901FC159)
        self.assertEqual(word(b, 0x91519194 + 0xA8), 0x9025B3DF)
        check(b, 0x901FB8DE, bytes.fromhex("152f 33d0"))
        check(b, 0x901FB958, bytes.fromhex("2068 0121 d0f8a820 2046 9047"))
        self.assertEqual(bl(b, 0x9025B400), 0x90108808)
        self.assertEqual(bl(b, 0x9025B456), 0x90108808)
        self.assertEqual(half(b, 0x9025B408), 0x2101)
        self.assertEqual(half(b, 0x9025B45E), 0x2102)
        rtti = word(b, 0x91521AB0 - 4)
        self.assertEqual(at(b, word(b, rtti + 4), 20), b"18CINFSActivateParam")

    def test_direct_i_path_has_a_distinct_zero_status_branch(self):
        b = self.b
        self.assertEqual(half(b, 0x9019AF12), 0x210A)
        self.assertEqual(branch_target(0x9019AF16, half(b, 0x9019AF16)), 0x9019AD64)
        self.assertEqual(bl(b, 0x9033095C), 0x903302BE)
        check(b, 0x90330960, bytes.fromhex("0028 c1d0"))
        self.assertEqual(bl(b, 0x90330968), 0x9033001C)
        self.assertEqual(bl(b, 0x90330020), 0x90108808)
