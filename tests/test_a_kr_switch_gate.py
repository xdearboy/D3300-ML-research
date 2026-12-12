"""Static D3300 C 1.02 A: two exits of the version wait and switch-source selector."""
from struct import unpack_from
import unittest

from tests.test_b_kr_transport import stock


class KrSwitchGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = stock("D3300_A_FIRMWARE", "a860_010101.bin")

    def ops(self, pc, *expected):
        self.assertEqual(unpack_from(f">{len(expected)}H", self.a, pc), expected, hex(pc))

    def imm(self, pc, op):
        hi, lo = unpack_from(">2H", self.a, pc)
        self.assertEqual((hi & 0xF800, lo & 0xFFE0), (0xF000, op), hex(pc))
        return ((hi & 31) << 11) | (hi & 0x7E0) | (lo & 31)

    def rom_literal(self, pc, op, slot=0):
        high = self.imm(pc, 0x4800 | (op & 0x700) | 0xE0)
        low = self.imm(pc + 4, op)
        addr = (high << 16) + (low if low < 0x8000 else low - 0x10000) + 4 * slot
        return unpack_from(">I", self.a, addr - 0xBFC00000)[0]

    def jal(self, pc):
        hi, lo = unpack_from(">2H", self.a, pc)
        self.assertEqual(hi & 0xFC00, 0x1800, hex(pc))
        return 0xB0000000 | ((hi & 31) << 23) | ((hi & 0x3E0) << 13) | (lo << 2)

    def test_rx_version_selects_the_only_slot_one_callback(self):
        rows = [unpack_from(">4BII", self.a, 0xAB69C + i * 12) for i in range(106)]
        self.assertEqual([i for i, row in enumerate(rows) if row[3] == 1], [1])
        self.assertEqual(rows[1][:2], (0, 3))
        self.assertEqual(rows[2][:2], (6, 0))
        self.assertEqual(self.jal(0x4F12E), 0xBFC4F818)
        self.assertEqual(unpack_from(">3I", self.a, 0xA4F0C), (0xBFCAB69C, 0xFFFF5D17, 0xFFFF5D18))
        self.ops(0x4F85A, 0x99E2, 0xA740, 0x6B0C, 0xEB5C, 0xE049, 0xA243, 0xE288)
        slot = self.imm(0x4F86E, 0x9B40) + 4 * rows[1][3]
        self.assertEqual(slot, 0x4AA8)
        self.ops(0x4F88C, 0xEA40, 0x6500)
        callback = (self.imm(0x4F8A2, 0x4BE0) << 16) | self.imm(0x4F8A6, 0x4B00)
        self.assertEqual(callback, 0xBFC173D5)
        self.assertEqual(self.imm(0x4F8AE, 0xDF60), slot)
        self.assertEqual(self.rom_literal(0x173D8, 0x9800), 0xFFFF4528)
        self.ops(0x173E0, 0x65D8, 0xF920, 0x6E00, 0x6D00)
        self.assertEqual(self.jal(0x173E8), 0xBFC1605C)
        self.ops(0x173EC, 0x6C00, 0x6A00)
        self.assertEqual(self.imm(0x173F4, 0xDB40), slot)

    def test_counter_and_callback_are_shared(self):
        self.assertEqual(self.jal(0x15CEC), 0xBFC1600C)
        # One incoming branch goes straight to registration without arming.
        self.assertEqual(0x16040 + 2 * self.imm(0x1603C, 0x6100), 0x16050)
        self.assertEqual(self.jal(0x16050), 0xBFC4F894)
        for pc, ticks, target in ((0x16040, 8, 0xBFC1703D), (0x164A0, 25, 0xBFC17075)):
            ptr = (self.imm(pc, 0x4EE0) << 16) | self.imm(pc + 4, 0x4E00)
            self.assertEqual(ptr, target)
            self.ops(pc + 8, 0x6D00 | ticks)
            self.assertEqual(self.jal(pc + 10), 0xBFC1605C)
            self.ops(pc + 14, 0x6C01)
        self.assertEqual(self.rom_literal(0x16062, 0x9EC0), 0xFFFF4521)
        self.ops(0x1606A, 0x7401)
        self.assertEqual(0x16070 + 2 * self.imm(0x1606C, 0x6100), 0x16088)
        self.assertEqual(self.imm(0x16074, 0xCAA0), 0x54)
        self.assertEqual(self.imm(0x1607C, 0xDAE0), 0x50)
        self.ops(0x16080, 0x65DE, 0xFA40)
        self.ops(0x16088, 0x65DE, 0xF940)
        self.assertEqual(self.rom_literal(0x17010, 0x4F00), 0xFFFF0054)
        self.assertEqual(self.rom_literal(0x17010, 0x4F00, 1), 0xFFFF4521)
        self.ops(0x17018, 0x9F40, 0xAA60, 0x4BFF, 0xEB31, 0xCA60)
        self.assertEqual(0x17026 + 2 * self.imm(0x17022, 0x2B00), 0x17036)
        self.assertEqual(self.imm(0x1702E, 0x9A40), 0x50)
        self.ops(0x17032, 0xEA40, 0xF940)
        self.assertEqual(self.rom_literal(0x11260, 0x4800, 10), 0xFFFF4521)
        self.ops(0x115A0, 0x980A, 0x65D8)
        self.ops(0x115B0, 0xF840, 0xF000, 0x6103)
        self.assertEqual(self.jal(0x115B6), 0xBFC1700C)

    def test_counter_expiry_selects_local_input(self):
        self.assertEqual(self.rom_literal(0x17040, 0x9A40), 0xFFFF4528)
        self.ops(0x17048, 0x65DA, 0x6A00)
        self.assertEqual(self.imm(0x17050, 0xDB40), 0x4AA8)
        self.assertEqual(self.jal(0x17054), 0xBFC4FED0)
        self.ops(0x17058, 0xFA20, 0x6A00)  # BSET in the call's delay slot
        self.assertEqual(self.imm(0x17060, 0xDB40), 0x50)
        self.assertEqual(self.imm(0x3620C, 0x4A00), 0x4528)
        self.ops(0x36210, 0x65DA, 0xF820)
        self.assertEqual(0x36218 + 2 * self.imm(0x36214, 0x6100), 0x3626E)
        self.ops(0x36218, 0x9B61)
        self.ops(0x3626E, 0x9BC2, 0x9BE3)

    def test_version_two_is_not_unconditional_after_version_one(self):
        for pc, mask, target in ((0x173FA, 0x2000, 0xBFC12648), (0x17064, 0x4000, 0xBFC12654)):
            self.assertEqual(self.imm(pc, 0x6D00), mask)
            self.assertEqual(self.jal(pc + 4), target)
            self.ops(pc + 8, 0x6C0B)
        self.assertEqual(self.jal(0x1264A), self.jal(0x12656))
        self.assertEqual(self.rom_literal(0x160E4, 0x9800), 0xFFFF4528)
        self.assertEqual(self.imm(0x16104, 0x6D00), 0x6000)
        self.assertEqual(self.jal(0x16108), 0xBFC126C8)
        self.ops(0x1610C, 0x6C0B, 0x65D8, 0xFD20)
        self.assertEqual(0x16116 + 2 * self.imm(0x16112, 0x6100), 0x1612A)
        self.assertEqual(self.jal(0x16116), 0xBFC3C550)
        self.ops(0x1611A, 0x6C01)
        self.assertEqual(self.rom_literal(0x3C554, 0x4E00), 0xFFFF4BFC)
        self.assertEqual(self.rom_literal(0x3C554, 0x4E00, 3), 0xFFFF4BA4)
        self.ops(0x3C57A, 0x9E43, 0x65DA, 0xFA40)

    def test_other_writers_and_false_match(self):
        self.ops(0x165DA, 0x6A20, 0x9300, 0xEA6C, 0x7220)
        self.assertEqual(0x165E6 + 2 * self.imm(0x165E2, 0x6100), 0x165F6)
        self.assertEqual(self.rom_literal(0x165E6, 0x9A40), 0xFFFF4528)
        self.ops(0x165EE, 0x65DA, 0xFA20)
        self.assertEqual(self.rom_literal(0x1EE1C, 0x4800), 0xFFFF4528)
        self.ops(0x1EE24, 0x9840, 0x65D2, 0x65DA)
        self.assertEqual(self.jal(0x1EE2A), 0xBFC4FED0)
        self.ops(0x1EE2E, 0xFA20)
        self.assertEqual(self.rom_literal(0x1FC04, 0x4800, 12), 0xFFFF4528)
        self.ops(0x1FC4A, 0x984C, 0xEE88, 0xF980, 0x65DA)
        self.assertEqual(self.jal(0x1FC52), 0xBFC4F894)
        self.ops(0x1FC56, 0xF920)
        # Adjacent bit-1 operation at 0x163A8 uses table word 0, not word 1.
        self.assertEqual(self.rom_literal(0x16394, 0x4A00), 0xFFFF4520)
        self.assertEqual(self.rom_literal(0x16394, 0x4A00, 1), 0xFFFF4528)
        self.ops(0x1639C, 0x9A60, 0x9A41, 0x65DA, 0xFA21, 0xFA01, 0x65DB, 0xFA20)
