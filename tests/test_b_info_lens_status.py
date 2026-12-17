"""Bounded stock C1.02 B slices; synthetic snapshot, not an observed power-on."""

import importlib.util
import os
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from d3300_info_table_evidence import RAM, SPAN, assert_equal, read, u32
from d3300_thumb_caption_probe import Memory, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import SVC, rom
from d3300_unicorn_info_group import publish_group
from d3300_unicorn_info_property596 import FACTORY, MANAGER, OPERATOR, STORAGE, constructors
from d3300_unicorn_info_descriptor import COPY, RESET, SP, origin, rt
from d3300_unicorn_info_lcd_dispatch import make
from d3300_unicorn_info_lens_writer import FIXTURE_ROW, GRAPHICS, STATUS, replay

STORE, BANK, KEY, NORM = 0x103E0428, 0x103DF5A8, 102, 0x104B9100
ENTRY = 0x914ED324 + 12*47
INFO = 0x20002000
NONE = 0xFFFFFFFF


def word(x):
    return struct.pack("<I", x)


def val(cpu, address):
    return struct.unpack("<I", cpu.mem_read(address, 4))[0]


def sample(bits, earlier=0):
    # Synthetic decoder-neutral value; zero at +38 takes the error branch.
    return bytes(20)+word(earlier)+word(bits)+bytes(10)+bytes([30])+bytes(13)


def decode_snapshot(data, snapshot):
    assert_equal(len(snapshot), 52, "source snapshot size")
    # Synthetic one-node ring; original decoder and its 316-byte copy.
    obj, node, source = 0x10492714, 0x20003000, 0x20004000
    windows = ((0x9019CD66, 0x9019DF80), (0x90274B08, 0x90274B6C))
    mem = Memory()
    for lo, hi in windows:
        mem.map(lo, read(data, lo, hi-lo), "rx")
    mem.map(0x9019DF80, read(data, 0x9019DF80, 4), "r")
    mem.map(0x20001000, bytes(4096), "rw")
    mem.map(obj+0x2B4, word(node), "rw")
    mem.map(node, struct.pack("<4I", node, node, 0, source), "r")
    mem.map(source, bytes(snapshot), "r")
    mem.map(0x104B9044, bytes(316), "rw")
    regs = [0]*15
    regs[0], regs[13] = obj, SP
    cpu, arm, trace = run_cpu(mem, regs, 0x9019CD66, 0x9019DE50, windows, limit=1200)
    assert_equal(0x9019D9A6 in trace, True, "snapshot word +24")
    return bytes(cpu.mem_read(0x104B9044, 316)), cpu.reg_read(arm.UC_ARM_REG_R6)


def decode(data, bits):
    normalized, status = decode_snapshot(data, sample(bits))
    assert_equal(status, 0xF0000000, "decoder status")
    return struct.unpack_from("<I", normalized, 4*47)[0]


def scan(data, bank):
    # Start at the call instruction's setup: caller's own service guards are out of scope.
    direct = (
        (0x901FA782, 0x901FA8C6), (0x901FA90E, 0x901FA914),
        (0x9025864E, 0x902593D4), (0x90259428, 0x902599CC),  # predicate and getters
        (0x90274A7E, 0x90274A82), (0x90165FF0, 0x90165FF4),
        (0x901660D6, 0x90166118), (0x90166188, 0x901661C6), (0x9027476A, 0x902747C6),
        (0x90225FD8, 0x90225FDC), (0x90225FE8, 0x90225FEC),
        (0x9028FEAA, 0x9028FEB0), (0x901698F2, 0x90169900),
        (0x901696A4, 0x901696B4), (0x901696C2, 0x9016976C), (0x9016A5B6, 0x9016A5EA),
    )
    relocated = ((0x10036D6C, 0x10036D78), (0x10039C94, 0x10039CB8), (0x10039CBC, 0x10039CD8))
    mem = Memory()
    for lo, hi in direct:
        mem.map(lo, read(data, lo, hi-lo), "x")
    for lo, hi in relocated:
        mem.map(lo, read(data, rom(lo), hi-lo), "x")
    for address in (0x10039CB8, 0x10039CD8):
        mem.map(address, read(data, rom(address), 4), "r")
    for address, n in ((0x90225FDC, 4), (0x90225FEC, 4), (0x9028FEC8, 4), (0x91536408, 4),
                       (0x90169B20, 8), (0x9144B9E8, 4), (0x9146F6D0, 1706*20), (0x901FAAE8, 4),
                       (0x901663A8, 8), (0x91516DB4, 4), (0x902593D4, 84), (0x901696B4, 14)):
        mem.map(address, read(data, address, n), "r")
    mem.map(0x10138B84, read(data, origin(0x10138B84, RESET), 14*8), "r")
    pointer, obj, _, _ = constructors(data)
    mem.map(OPERATOR, obj, "r")
    mem.map(FACTORY, pointer, "r")
    mem.map(RAM, read(data, origin(RAM, COPY), SPAN), "r")
    mem.map(MANAGER, read(data, 0x90166D28, 4), "r")
    mem.map(MANAGER+92, struct.pack("<II", 7, 1), "r")
    mem.map(0x20001000, bytes(4096), "rw")
    mem.map(INFO+36, word(0x20003000), "r")
    mem.map(INFO+124, bytes(1), "r")
    mem.map(INFO+252, word(NONE), "rw")
    mem.map(0x20003000, bytes(200), "rw")
    mem.map(0x103DCAD0, read(data, 0x9146BD7C, 10668), "r")
    # Two synthetic warm-view properties outside the 79-element group.
    assert_equal(len(bank), 4008, "populated property bank")
    warm = bytearray(bank)
    for key in (1358, 1363):
        at = u32(data, 0x9146F6D0+20*key) - STORAGE
        struct.pack_into("<I", warm, at, 1)
    mem.map(STORAGE, warm, "r")

    locks = []

    def mutex(cpu, arm, number):
        pc = cpu.reg_read(arm.UC_ARM_REG_PC)
        fn = cpu.reg_read(arm.UC_ARM_REG_R1)
        args = cpu.reg_read(arm.UC_ARM_REG_R0)
        lock = len(locks) % 2 == 0
        assert_equal((number, pc, fn), (2, SVC+4, 0x802F0200 if lock else 0x80300100), "mutex ABI")
        payload = word(7) + (word(1000) if lock else b"")
        mem.access(args, len(payload), "r", pc)
        assert_equal(bytes(cpu.mem_read(args, len(payload))), payload, "synthetic handle and timeout")
        locks.append(fn)
        cpu.reg_write(arm.UC_ARM_REG_R0, 0)

    regs = [0]*15
    regs[4], regs[13] = INFO, SP
    cpu, arm, trace = run_cpu(mem, regs, 0x901FA90E, 0x901FA914, direct+relocated,
                              limit=8500, wall_seconds=1, interrupt=mutex)
    index = cpu.reg_read(arm.UC_ARM_REG_R0)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_SP), SP, "balanced selector stack")
    assert_equal(0x901FA78A in trace, True, "selector initializes row zero")
    assert_equal(trace.count(0x901FA7A0), index+1, "visited every index through match")
    reads = trace.count(0x90166188)
    assert_equal((len(locks), trace.count(0x9016A5B6)+trace.count(0x9016A5D0)),
                 (2*reads, reads), "balanced mutex calls and typed read per getter")
    return index, reads


def publish(data, normalized):
    # Begin on descriptor 47 in the group loop. Stop before notification.
    windows = ((0x90169A48, 0x90169A62), (0x9016976C, 0x9016981E),
               (0x9016A3A2, 0x9016A3A4), (0x9016A3AC, 0x9016A3DA))
    mem = bank(data, windows, read(data, 0x9146E850, 4))
    mem.map(ENTRY, read(data, ENTRY, 12), "r")
    mem.map(NORM, word(normalized), "r")
    mem.write(SP+8, 4, 0x914ED324, 0)
    regs = [0]*15
    regs[4], regs[6], regs[8], regs[13] = 47, 0xFFFF, STORE, SP
    cpu, _, trace = run_cpu(mem, regs, 0x90169A48, 0x9016981E, windows, limit=128)
    assert_equal(0x9016A3AC in trace, True, "reset-backed write routine")
    return val(cpu, BANK)


def bank(data, windows, stored):
    mem = make(data, windows, ((0x90169B20, 8), (0x9144B9E8, 4), (0x9146FEC8, 20)))
    mem.map(STORE, struct.pack("<II", 0x91536404, 0x9144B9E8)+bytes(16), "r")
    mem.map(BANK, stored, "rw")
    for slot in (0x10138B14+12*8, 0x10138B84+12*8):
        mem.map(slot, read(data, origin(slot, RESET), 8), "r")
    return mem


def fetch(data, stored):
    # Successful CINFO locked branch; stop before unlock, no RTOS.
    windows = ((0x901661A6, 0x901661BC), (0x9028FEAA, 0x9028FEB0),
               (0x901698F2, 0x90169900), (0x901696A4, 0x901696B4),
               (0x901696C2, 0x9016976C), (0x9016A5D0, 0x9016A5EA))
    mem = bank(data, windows, word(stored))
    for a, n in ((0x9028FEC8, 4), (0x91536408, 4), (0x901696B4, 14)):
        mem.map(a, read(data, a, n), "r")
    mem.map(0x10138BF4, word(STORE), "r")
    mem.map(INFO, word(0xFFFFFFFF), "rw")
    regs = [0]*15
    regs[4], regs[6], regs[7], regs[8], regs[13] = 0xF0000000, KEY, 4, INFO, SP
    cpu, arm, trace = run_cpu(mem, regs, 0x901661A6, 0x901661BC, windows, limit=128)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 0xF0000000, "CINFO read result")
    assert_equal(0x9016A5D0 in trace, True, "reset-backed read routine")
    return val(cpu, INFO)


def select(data, value):
    # Candidate 34 reached, earlier priorities excluded. Split at CINFOManager.
    windows = ((0x901FA7A0, 0x901FA816), (0x901FA85E, 0x901FA864),
               (0x901FA8C0, 0x901FA8C6), (0x901FA914, 0x901FA94A),
               (0x901FAA22, 0x901FAA26), (0x902593C4, 0x902593D4),
               (0x902595C2, 0x902595CA), (0x90259252, 0x9025926C),
               (0x90274A7E, 0x90274A82), (0x90165FF0, 0x90165FF4),
               (0x90258A7E, 0x90258A80), (0x902589DA, 0x902589DC),
               (0x902598C0, 0x902598C6), (0x902599C4, 0x902599CC))
    mem = make(data, windows, ((0x901FAAE8, 4), (0x902593D4+34, 1),
                               (0x901663A8, 4), (0x91516DB4, 4)))
    mem.map(RAM, read(data, origin(RAM, COPY), SPAN), "r")
    mem.map(INFO+36, word(0x20003000), "r")
    mem.map(INFO+124, bytes(1), "r")
    mem.map(INFO+252, word(0xFFFFFFFF), "rw")
    mem.map(0x103C92DC, read(data, 0x90166D28, 4), "r")
    mem.write(SP, 4, INFO, 0)
    mem.write(SP+28, 4, 0x901FA915, 0)
    regs = [0]*15
    regs[4], regs[5], regs[6], regs[13] = 34, INFO, RAM, SP
    cpu, a, _ = run_cpu(mem, regs, 0x901FA7A0, 0x90166188, windows, limit=96)
    args = [cpu.reg_read(reg) for reg in (a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3)]
    # Restore the call stack and the four bytes returned to the getter.
    old_sp = cpu.reg_read(a.UC_ARM_REG_SP)
    assert_equal(args, [KEY, 4, old_sp], "predicate getter arguments")
    assert_equal(cpu.reg_read(a.UC_ARM_REG_LR), 0x90259269, "getter return")
    for addr in range(old_sp, SP, 4):
        mem.write(addr, 4, val(cpu, addr), 0)
    mem.write(args[2], 4, value, 0)
    regs[13] = old_sp
    stop = 0x901FAA26 if value == 2 else 0x901FA816
    cpu, _, _ = run_cpu(mem, regs, 0x90259268, stop, windows, limit=96)
    return val(cpu, INFO+252)


def query(data, index, *, prior=None, connected=True):
    # Base geometry input after the property gate, up to and including the cache read.
    context = 0x20003000
    direct = ((0x903D9FE8, 0x903DA010), (0x9022577C, 0x90225780),
              (0x902BCA8E, 0x902BCAB2), (0x9012FA6A, 0x9012FAB4),
              (0x901FCA4E, 0x901FCA82), (0x901FCAE6, 0x901FCAE8),
              (0x901FCD04, 0x901FCD08), (0x901FCF3C, 0x901FCF46))
    copied = ((0x9160DE88, 0x9160DE8C), (0x91618CC0, 0x91618CC4))
    words = ((0x903DA66C, 12), (0x90225780, 4), (0x901FCE38, 8),
             (0x915192C4, 4), (FIXTURE_ROW-8, 8))
    mem = make(data, direct, words)
    for a, b in copied:
        mem.map(rt(a), read(data, a, b-a), "x")
    mem.map(rt(0x91618CC4), read(data, 0x91618CC4, 4), "r")
    mem.map(RAM, read(data, origin(RAM, COPY), SPAN), "r")
    mem.map(STATUS, read(data, origin(STATUS, RESET), 4) if prior is None else word(prior), "rw")
    mem.map(INFO+32, word(0x915192C4), "r")
    mem.map(INFO+252, word(index), "r")
    mem.map(context+48, word(INFO+32), "r")
    mem.map(context+208, read(data, 0x9012952C, 4), "r")
    mem.map(GRAPHICS+148, read(data, 0x900EFA98, 4) if connected else bytes(4), "r")
    mem.map(GRAPHICS+252, word(context), "r")
    regs = [0]*15
    regs[4], regs[10], regs[13] = FIXTURE_ROW-8, GRAPHICS, SP
    windows = (*direct, *((rt(a), rt(b)) for a, b in copied))
    cpu, arm, trace = run_cpu(mem, regs, 0x903D9FE8, 0x903DA010, windows, limit=128, thumb=False)
    assert_equal(0x901FCA66 in trace, connected, "CSTBLInfoView default store")
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), val(cpu, STATUS), "row 44 readback")
    return val(cpu, STATUS)


@unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                     "requires authorized C1.02 B and Unicorn")
class LensStatus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = Path(os.environ["D3300_B_FIRMWARE"]).read_bytes()
        exact_image(cls.data)

    def test_snapshot_to_text(self):
        data = self.data
        self.assertEqual(struct.unpack("<3I", read(data, ENTRY, 12)), (KEY, 4, NORM))
        self.assertEqual(u32(data, origin(STATUS, RESET)), 0x78000050)
        self.assertEqual((u32(data, 0x900EFA98), u32(data, 0x9012F7A0)), (0x9012FA95,)*2)
        for bits, expected in ((0, 0), (1, 1), (2, 2), (0x102, 2)):
            with self.subTest(bits=bits):
                normalized = decode(data, bits)
                stored = publish(data, normalized)
                value = fetch(data, stored)
                self.assertEqual((normalized, stored, value), (expected,)*3)
                index = select(data, value)
                self.assertEqual(index, 34 if expected == 2 else NONE)
                if index == 34:
                    status = query(data, index)
                    self.assertEqual(status, 0x7800005C)
                    result = replay(data, 15, status)
                    self.assertEqual((result["resource"], result["text"]), (150, "Объектив не присоединен"))
                    self.assertIsNone(replay(data, 15, status, enabled=False)["text"])

    def test_error_copy_is_not_a_healthy_snapshot(self):
        for snapshot, value in ((sample(3), 0), (sample(0xFFFF_FFFE), 2), (bytes(24)+word(2)+bytes(24), 2)):
            normalized, status = decode_snapshot(self.data, snapshot)
            self.assertEqual(status, 0xF0000009)
            self.assertEqual(struct.unpack_from("<I", normalized, 4*47)[0], value)

    def test_priority_from_first_candidate(self):
        for earlier, row, reads in ((0, 34, 33), (1<<29, 5, 7), (1<<30, 6, 8),
                                    (1<<27, 7, 9), (1<<31, 8, 10)):
            with self.subTest(word20=earlier):
                normalized, status = decode_snapshot(self.data, sample(2, earlier))
                self.assertEqual(status, 0xF0000000)
                bank = publish_group(self.data, normalized)
                self.assertEqual(struct.unpack_from("<I", bank, BANK-STORAGE)[0], 2)
                self.assertEqual(scan(self.data, bank), (row, reads))

    def test_other_active_rows(self):
        for index, expected, resource in ((38, 0x7800005D, 154), (33, 0x78000050, 0), (NONE, 0x78000050, 0)):
            with self.subTest(index=index):
                status = query(self.data, index, prior=0x7800005C)
                self.assertEqual(status, expected)
                self.assertEqual(replay(self.data, 3, status)["resource"], resource)

    def test_missing_callback_preserves_previous_word(self):
        self.assertEqual(query(self.data, 34, connected=False), 0x78000050)
        self.assertEqual(query(self.data, NONE, prior=0x7800005C, connected=False), 0x7800005C)
