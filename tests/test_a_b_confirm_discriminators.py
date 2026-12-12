"""Static D3300 A focus reset and independent transport candidates."""
from struct import unpack_from
import unittest

from tests.test_b_kr_transport import at, check, half, stock, word


class ConfirmDiscriminators(unittest.TestCase):
    def test_focus_reset_is_not_a_direction_grid_lookup(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">5I", a, 0xA4AE4),
                         (0xFFFF57D4, 0xFFFF4850, 0xFFFF58FC, 0xFFFF406D, 0xFFFF4080))
        for pc, expected in {
            0x4302A: "f7d749ea f2e94904 99a0 9901",
            0x43130: "65d8 f81b f000610e 65db fd20 f000610a",
            0x43140: "fa20 65d8 faf4 6a01 c54b c54c eea8 fa60 c650 c651",
            0x43154: "f010406f 65d8 f81f f0006109 65db fd20 f0006105 fa20 65d8 faf4 eea8 fa60",
        }.items():
            data = bytes.fromhex(expected)
            self.assertEqual(a[pc:pc+len(data)], data, f"{pc:#x}")

    def test_pg0_can_drive_focus_reset_latch(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">4I", a, 0xA3D68),
                         (0xFF004400, 0xFFFF4D22, 0xFFFF5890, 0xFFFF5878))
        self.assertEqual(unpack_from(">4I", a, 0xA3994),
                         (0xFFFF48C4, 0xFFFF5890, 0xFFFF4D0C, 0xFFFF4D0E))
        self.assertEqual(unpack_from(">4I", a, 0xA3A68),
                         (0xFFFF48C4, 0xFFFF4528, 0xFFFF58A8, 0xFFFF4850))
        for pc, expected in {
            0x3989E: "6a00 65d9 fd03 f0006101 6a01",
            0x398B2: "f8c0 f0006106 ee48 facd 65d8 fa00",
            0x398CA: "fdc0 f0006104 ee48 f9cd",
            0x36208: "f7ff4aff f5284a08 65da f820 f020610b 9b61 65db",
            0x36242: "65db fdcd 65dd fb08",
            0x362E8: "a740 f0004a81 a660 f0004b81 ea6d ea11 651a fb08",
            0x36CAC: "9840 d200 6b00 d301",
            0x36CDC: "9200 65da f808 f0006102 f010fac7",
            0x36D60: "98a3 98e4 0201 42c3",
            0x3707E: "f010458b 65de f8c0 65dc f0006103 fa00 f0001002 f920 f900",
        }.items():
            data = bytes.fromhex(expected)
            self.assertEqual(a[pc:pc+len(data)], data, f"{pc:#x}")

    def test_pe1_and_pe7_are_disjunctive_inputs(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">3I", a, 0xA3D58),
                         (0xFF004380, 0xFFFF5890, 0xFFFF5878))
        for pc, expected in {
            0x394A4: "6d00 eea8 fde3 f0006101 6d01",
            0x394E0: "eea8 fd23 f0006101 6c01 40a4",
            0x363A4: "a543 f0004a81 a763 f0004b81 ea6d ea11 651a fba4",
            0x363B8: "a544 e28a f0004a81 a764 e38a f0004b81 ea6d ea11 651a fb44",
        }.items():
            data = bytes.fromhex(expected)
            self.assertEqual(a[pc:pc+len(data)], data, f"{pc:#x}")
        for pc, op in ((0x394C2, 0xFA03), (0x394D6, 0xF903),
                       (0x394FC, 0xFA44), (0x39510, 0xF944)):
            self.assertEqual(unpack_from(">H", a, pc)[0], op)

    def test_b_events_reach_distinct_view_slots(self):
        b = stock("D3300_FIRMWARE", "b860_102.bin")
        for raw, logical, slot, method in ((0x18, 26, 0x178, 0x90077796),
                                           (0x19, 25, 0x174, 0x9007774E)):
            tbb = 0x90252DAA
            entry = tbb + 2 * at(b, tbb + raw, 1)[0]
            self.assertEqual(half(b, entry), 0x2100 | logical)
            tbb = 0x90254E1C
            entry = tbb + 2 * at(b, tbb + logical, 1)[0]
            self.assertEqual(half(b, entry + 4) & 0xFFF, slot)
            self.assertEqual(word(b, 0x9151D874 + slot), method | 1)
        check(b, 0x9019ABE0, bytes.fromhex("8842 bed0 0cd2 4ff00100 0090 0ae0"))
        check(b, 0x9019AC00, bytes.fromhex("cdf800b0 1821 6a46 ace0"))
        check(b, 0x9019AC1A, bytes.fromhex(
            "8842 a1d0 03d2 4ff00100 0090 01e0 cdf800b0 1921 6a46 98e0"))

    def test_pg0_event_uses_clock_confirmation_route(self):
        from tools.d3300_menu_routes import branch_target

        b = stock("D3300_FIRMWARE", "b860_102.bin")
        check(b, 0x9019AE50, bytes.fromhex("c1f30040 c2f30041 8842 86d0"))
        self.assertEqual(half(b, 0x9019AE6A), 0x2115)
        self.assertEqual(branch_target(0x9019AE6E, half(b, 0x9019AE6E)), 0x9019AD64)

        for raw, logical, slot in ((0x0C, 1, 0x12C), (0x14, 9, 0x140), (0x15, 10, 0x144)):
            tbb = 0x90252DAA
            entry = tbb + 2 * at(b, tbb + raw, 1)[0]
            self.assertEqual(half(b, entry), 0x2100 | logical)
            tbb = 0x90254E1C
            entry = tbb + 2 * at(b, tbb + logical, 1)[0]
            self.assertEqual(half(b, entry + 4) & 0xFFF, slot)
        for table, methods, common in (
            (0x91532E24, (0x90255901, 0x9005ED43, 0x9005ED45), 0x9005EB80),
            (0x9152CDB4, (0x90073679, 0x900738B1, 0x900738B3), 0x90073686),
            (0x91528968, (0x9005FAD7, 0x9005FC8D, 0x9005FC8F), 0x9005FBFA),
            (0x9151D874, (0x90076FF5, 0x900776ED, 0x900776EF), 0x90077558),
        ):
            self.assertEqual(tuple(word(b, table + delta) for delta in (0x10, 0x40, 0x44)),
                             (0x9025A85F, 0x9025AD55, 0x90254DD5))
            self.assertEqual(tuple(word(b, table + delta) for delta in (0x12C, 0x140, 0x144)),
                             methods)
            for ptr in methods[1:]:
                entry = ptr & ~1
                self.assertEqual(branch_target(entry, half(b, entry)), common)

    def test_reverse_switch_record_is_a_distinct_message(self):
        from tests.test_b_kr_transport import bl

        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        b = stock("D3300_FIRMWARE", "b860_102.bin")
        self.assertEqual(unpack_from(">4BII", a, 0xAB75C),
                         (0, 2, 0x1E, 0x1C, 0xFFFF4D0C, 0xFFFF5E38))
        self.assertEqual(unpack_from(">2I", a, 0xA47BC), (0xFFFF4D0E, 0xFFFF5E38))
        self.assertEqual(word(b, 0x91478498 + 0x10 * 4), 0x104916AC)
        check(b, 0x901A493A, bytes.fromhex("0222 1021"))
        self.assertEqual(bl(b, 0x901A493E), 0x902B30C6)
        table = word(b, 0x901A4A2C)
        rtti = word(b, table - 4)
        self.assertEqual(at(b, word(b, rtti + 4), 22), b"19CKRTCRiscSwitchInfo\x00")
