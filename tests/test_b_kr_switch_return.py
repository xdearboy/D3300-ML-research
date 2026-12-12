"""Static D3300 C 1.02: RX 0x11 consumer node to the TX 0x10 staging buffer."""
from struct import unpack_from
import unittest

from tests.test_b_kr_transport import at, bl, check, half, stock, word
from d3300_info_bindings import rotated_amount
from d3300_menu_routes import branch_target


def literal(d, pc, reg=0):
    instr = half(d, pc)
    if instr >> 8 != (0x48 | reg):
        raise ValueError(f"Expected Thumb literal load into r{reg} at {pc:#x}")
    return word(d, ((pc + 4) & ~3) + 4 * (instr & 255))


def shift(op):
    return ((op >> 12) & 7) * 4 + ((op >> 6) & 3)


class KrSwitchReturn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = stock("D3300_FIRMWARE", "b860_102.bin")

    def test_manager_links_tx_to_rx(self):
        d = self.d
        tx = word(d, literal(d, 0x9013B76E) + 4 * 0x10)
        rx = word(d, literal(d, 0x9013B786) + 4 * 0x11)
        self.assertEqual((tx, rx), (0x104916AC, 0x104916C4))
        for pc, obj, ctor, method, table in (
            (0x9013BC9A, tx, 0x901A4938, 0x901A4942, 0x91524398),
            (0x9013BCAA, rx, 0x9019A8AC, 0x9019A8B8, 0x9152BD48),
        ):
            add = half(d, pc + 2)
            self.assertEqual(add >> 8, 0x30)
            self.assertEqual(literal(d, pc) + (add & 255), obj)
            self.assertEqual(bl(d, pc + 4), ctor)
            self.assertEqual(literal(d, method, 2), table)
        # The pointer is null at construction; adjacency alone is not a link.
        check(d, 0x901A4944, bytes.fromhex("0021 0260 0174 4161"))
        self.assertEqual(word(d, literal(d, 0x9013B6B0, 1)), 0x9013B6BD)
        source = literal(d, 0x9013B6F8)
        for pc in (0x9013B702, 0x9013B70C, 0x9013B716):
            self.assertEqual(half(d, pc), 0xF500)
            source += rotated_amount(half(d, pc), half(d, pc + 2))
        self.assertEqual(source, rx)
        check(d, 0x9013B71A, bytes.fromhex("a0f11801 4861"))
        self.assertEqual(source - 24 + 20, tx + 0x14)

    def test_consumer_cursor_not_receive_cursor(self):
        d = self.d
        vt = literal(d, 0x9019A8B8, 2)
        self.assertEqual([word(d, vt + i) for i in (0x14, 0x18, 0x1C)],
                         [0x903515C5, 0x9019A96D, 0x9019A9B3])
        # Receive advances +0xF4+124; the consumer advances +0x174.
        check(d, 0x9019A96C, bytes.fromhex("00f1f400"))
        check(d, 0x9019A974, bytes.fromhex("c26f 1268 c267"))
        write_cursor = (half(d, 0x9019A96E) & 255) + 4 * ((half(d, 0x9019A974) >> 6) & 31)
        read_cursor = half(d, 0x903515C6) & 0xFFF
        self.assertEqual((write_cursor, read_cursor), (0x170, 0x174))
        check(d, 0x9019A9B8, bytes.fromhex("d0f87401"))
        check(d, 0x9019A9C8, bytes.fromhex("0168 c4f87411 4a68 d1f80c80"))
        check(d, 0x901A49A6, bytes.fromhex("6069 0168 4969 8847"))
        check(d, 0x903515C4, bytes.fromhex("d0f87401 c068 7047"))

    def test_after_rx_dispatch_and_tx_request(self):
        d = self.d
        self.assertEqual(bl(d, 0x9017AA0E), 0x9017A852)
        self.assertEqual(literal(d, 0x9017A858, 4) + 12, literal(d, 0x900FD4C4, 1))
        check(d, 0x900FD4C6, bytes.fromhex("04f16800 0860"))
        check(d, 0x9017A87C, bytes.fromhex("ca69 01a9 9047 e068 019a 0168 4b68 3946 9847"))
        check(d, 0x900FA734, bytes.fromhex("0ef5e877"))
        self.assertEqual(word(d, 0x900FAC1C) + 464, 0x9151B36C)
        self.assertEqual(word(d, 0x9151B36C + 4), 0x900FBB5F)
        self.assertEqual(branch_target(0x900FBB60, half(d, 0x900FBB60)), 0x900FBB3E)
        check(d, 0x900FBB4C, bytes.fromhex("53f82130 1146 9847"))
        # A32 copy descriptor: a RAM table, not a direct ROM reference.
        for reg, pc in enumerate((0x90353074, 0x90353078, 0x9035307C)):
            op = word(d, pc)
            self.assertEqual(op >> 12, 0xE59F0 | reg)
            self.assertEqual(pc + 8 + (op & 4095), 0x903531F8 + 4 * reg)
        self.assertEqual(word(d, 0x90353088), 0xEB000084)  # BL 0x903532A0
        src, dst, size = unpack_from("<3I", at(d, 0x903531F8, 12))
        off = literal(d, 0x900FBB4A, 3) - dst
        self.assertTrue(0 <= off and off + 106 * 4 <= size)
        self.assertEqual(src + off + 4 * 0x11, 0x916B56CC)
        self.assertEqual([word(d, src + off + 4 * i) for i in (0x10, 0x11, 0x12)],
                         [0x900FD3A7, 0x900FD1C1, 0x900FD3A7])
        self.assertEqual([i for i in range(106) if word(d, src + off + 4*i) == 0x900FD1C1], [0x11])
        check(d, 0x900FD1C8, bytes.fromhex("1f21 0346 cde90010 1021"))
        self.assertEqual(half(d, 0x900FD1DA), 0x466A)
        self.assertEqual(bl(d, 0x900FD1DC), 0x9017AA68)
        check(d, 0x9017AA84, bytes.fromhex("5368 01aa 9847"))
        self.assertEqual(word(d, 0x915241F8 + 4), 0x9013B76F)
        check(d, 0x9017AA96, bytes.fromhex("0a6a 4146 9047"))
        self.assertEqual(word(d, 0x91524398 + 0x20), 0x901A4975)
        check(d, 0x901A4994, bytes.fromhex("3068 1f28 05d0"))
        check(d, 0x9017AAB2, bytes.fromhex("0679 4779 4969 8847"))
        self.assertEqual(word(d, 0x91524398 + 0x14), 0x9035109F)
        check(d, 0x9035109E, bytes.fromhex("0830 7047"))
        self.assertEqual(bl(d, 0x9017AAC6), 0x90161AE4)

    def test_field_projection_not_a_two_byte_memcpy(self):
        d = self.d
        pc = 0x901A49AE
        pairs = []
        while pc < 0x901A4A26:
            load = half(d, pc)
            self.assertIn(load, (0x6842, 0x6840))  # LDR r2/r0,[r0,#4]
            reg = load & 7
            pc += 2
            if not pairs:
                self.assertEqual(half(d, pc), 0x68E1)  # original TX+12
                pc += 2
            if half(d, pc) == 0x0FD2:  # LSRS r2,r2,#31
                self.assertEqual(reg, 2)
                src = 31
                pc += 2
            else:
                self.assertEqual(half(d, pc), 0xF3C0 | reg)  # UBFX, width one
                arg = half(d, pc + 2)
                self.assertEqual(arg & 0x8F3F, reg << 8)
                src = shift(arg)
                pc += 4
            self.assertEqual(half(d, pc), 0xF360 | reg)  # BFI r1,reg,lsb,1
            arg = half(d, pc + 2)
            dst = shift(arg)
            self.assertEqual(arg & 0x8F3F, 0x100 | dst)
            self.assertEqual(half(d, pc + 4), 0x60E1)
            pairs.append((src, dst))
            pc += 6
        self.assertEqual(pc, 0x901A4A26)
        self.assertEqual(half(d, pc), 0x60A1)  # TX+8 receives the whole shadow
        self.assertEqual(pairs, [(16 + i, i) for i in (7, 4, 3, 2, 1, 0, 15, 14, 13, 12)])
        self.assertEqual(sum(1 << dst for _, dst in pairs), 0xF09F)
        self.assertEqual(set(range(16)) - {dst for _, dst in pairs}, {5, 6, 8, 9, 10, 11})

    def test_a_local_and_returned_fields_have_the_same_ten_destinations(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(unpack_from(">4I", a, 0xA3994),
                         (0xFFFF48C4, 0xFFFF5890, 0xFFFF4D0C, 0xFFFF4D0E))
        self.assertEqual(unpack_from(">4BII", a, 0xAB75C),
                         (0, 2, 0x1E, 0x1C, 0xFFFF4D0C, 0xFFFF5E38))
        self.assertEqual(unpack_from(">2I", a, 0xA47BC), (0xFFFF4D0E, 0xFFFF5E38))

        def words(pc, *expected):
            self.assertEqual(unpack_from(f">{len(expected)}H", a, pc), expected, hex(pc))
            return pc + 2 * len(expected)

        words(0x361FC, 0x9BA0, 0x4524, 0xF000, 0x4508, 0xF000, 0x4589)
        words(0x36212, 0xF820, 0xF020, 0x610B, 0x9B61)
        words(0x3626A, 0xF060, 0x1018, 0x9BC2, 0x9BE3)
        bases = {0x65D9: 0x48C8, 0x65D8: 0x48CC, 0x65DD: 0x48C4, 0x65DC: 0x48CD}
        destinations = []
        pc = 0x36272
        for index, (bit, steady, stable_set) in enumerate((
            (7, 0x2D, 0x39788), (4, 0x02, 0x397C6), (3, 0x0B, 0x39806),
            (2, 0x2B, 0x39842), (1, 0x4B, 0x3987E), (0, 0xCD, 0x398BA),
            (15, 0x0D, 0x398F6), (14, 0x6B, 0x39932), (13, 0x42, 0x39976),
            (12, 0x6D, 0x399BA),
        )):
            words(stable_set, 0xFA00 | steady, 0x65D8, 0xFA00 | (bit % 8) << 5 | bit // 8)
            src, get, dest, put = unpack_from(">4H", a, 0x3621A + 8 * index)
            self.assertEqual((src, get), (0x65DB, 0xFD00 | steady))
            self.assertEqual(put >> 8, 0xFB)
            destinations.append((bases[dest] + (put & 31), (put >> 5) & 7))
            # Both source bytes: shift the same bit, mask if needed, OR, insert.
            for read, srl, mask in ((0xA740, 0xE282, 0x4A81), (0xA660, 0xE382, 0x4B81)):
                pc = words(pc, read | bit // 8)
                if bit % 8:
                    pc = words(pc, srl | (bit % 8) << 2)
                if bit % 8 != 7:
                    pc = words(pc, 0xF000, mask)
            pc = words(pc, 0xEA6D, 0xEA11, 0x651A)
            if index in (0, 1, 2, 6, 7):
                pc = words(pc, dest)
            else:
                self.assertEqual(dest, 0x65DD)
            pc = words(pc, put)
        self.assertEqual(destinations, [(0x48C8, 3), (0x48CC, 4), (0x48CC, 3),
                                        (0x48CC, 2), (0x48CC, 1), (0x48CC, 0),
                                        (0x48CD, 7), (0x48CD, 6), (0x48CD, 5), (0x48CC, 7)])
        self.assertEqual(pc, 0x36358)
        words(pc, 0x6A00, 0xC740, 0xC741)

    def test_a_receive_copies_and_accumulates_the_selected_row(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")

        def immediate(pc):
            hi, lo = unpack_from(">2H", a, pc)
            self.assertEqual(hi & 0xF800, 0xF000)
            return ((hi & 31) << 11) | (hi & 0x7E0) | (lo & 31)

        def jal(pc):
            hi, lo = unpack_from(">2H", a, pc)
            self.assertEqual(hi & 0xFC00, 0x1800)
            return 0xB0000000 | ((hi & 31) << 23) | ((hi & 0x3E0) << 13) | (lo << 2)

        rows = [unpack_from(">4BII", a, 0xAB69C + i * 12) for i in range(106)]
        self.assertEqual([i for i, row in enumerate(rows) if row[1] == 2], [0x10, 0x1F, 0x47])
        self.assertEqual([i for i, row in enumerate(rows) if row[3] == 0x1C], [0x10])
        self.assertEqual((jal(0x4F120), jal(0x4F12E)), (0xBFC4F658, 0xBFC4F818))
        self.assertEqual(unpack_from(">3I", a, 0xA4EE0), (0xFFFF5D18, 0xFFFF5B02, 0xBFCAB69C))
        self.assertEqual(unpack_from(">2H", a, 0x4F692), (0xA040, 0x721F))
        self.assertEqual(immediate(0x4F6A0), 0x5C0E)
        self.assertEqual(jal(0x4F6A4), 0xBFC50254)
        self.assertEqual(unpack_from(">H", a, 0x4F6A8)[0], 0x9C82)  # row+8 in delay slot
        self.assertEqual(jal(0x4F6AA), 0xBFC4F6B8)
        self.assertEqual(immediate(0x4F6BC), 0x4BB4)
        self.assertEqual(jal(0x3C480), 0xBFC3D520)
        self.assertEqual(unpack_from(">I", a, 0xA432C)[0], 0xFFFF4BB4)
        self.assertEqual((immediate(0x3D540), immediate(0x3D548)), (0x4D0C, 0x5E38))
        self.assertEqual(unpack_from(">4H", a, 0x3D54C), (0x6F02, 0x4FFF, 0x83C0, 0xC2C0))
        self.assertEqual(unpack_from(">3I", a, 0xA4F0C), (0xBFCAB69C, 0xFFFF5D17, 0xFFFF5D18))
        self.assertEqual(unpack_from(">2H", a, 0x4F864), (0xA243, 0xE288))
        self.assertEqual(immediate(0x4F86E) + 4 * rows[0x10][3], immediate(0x4F93E))
        self.assertEqual((immediate(0x4F932) << 16) | immediate(0x4F936), 0xBFC40D95)
        self.assertEqual(immediate(0x40D98), 0x47BC)
        for i in range(2):
            self.assertEqual(unpack_from(">4H", a, 0x40DA0 + 8*i),
                             (0xA640 + i, 0xA3E0 + i, 0xEF4D, 0xC3E0 + i))
