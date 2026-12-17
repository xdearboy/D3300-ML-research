#!/usr/bin/env python3
"""Replay an INFO source change through the stock display task and masked IRQ handlers.

File-only, exact C1.02 B. No pixel backing, bus device or real IRQ is provided.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

import d3300_unicorn_info_gpu_pool as pool
import d3300_unicorn_info_gpu_source as gpu
from d3300_info_table_evidence import SHA256, SIZE, arm_lit, assert_equal, copied_address, h, read, u32
from d3300_thumb_caption_probe import Memory, ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import (
    DIRECT, DRIVER, ENTRY, FLAGS_TABLE, LAYER_REGISTRY, MUTEX, RECORD, RELOCATED, RETURN, SP,
    STACK, SVC, SYS_LOCK, SYS_UNLOCK, SYS_WAKE, rom,
)

LIMIT, SYS_WAIT = 2048, 0x80360500
UNIT, SLOT = 1, 1
PROFILE, CONTROLLER = 0x10121388, 0x20006000
WAKE_ID, LOCK_IDS = 0x31, (0x23, 0x24, 0x25)  # synthetic kernel object IDs
QUEUED = RECORD + 176*UNIT + 44*SLOT
STATE = 0x1031AF6C + 144*UNIT + 36*SLOT
ACTIVE = 0x10350D90 + 96*UNIT + 24*SLOT
INFO, CFG = 0x20003000, 0x20003100
SNAPSHOT = 0x1031B544 + 176*UNIT + 44*SLOT
STAGE, LOW = 0x1031B6A4 + 96*UNIT + 24*SLOT, 0x10350B50 + 96*UNIT + 24*SLOT
SLOTS, READY = 0x1034D930 + 32*UNIT, 0x1012507C + UNIT
PORT = 0xA1000000 + 0x8000*UNIT
PUBLISH, PUBLISHED = 0x902D4472, 0x902D448A
TASK, TASK_DONE = 0x9003B04C, 0x9003B08C
IRQ, IRQ_DONE = 0x903732B0, 0x903732BC

# Exclusive upper bounds. Unmapped code/data and guest writes outside the declared fixture abort.
PRODUCER = (
    (PUBLISH, PUBLISHED), (0x902E4A7C, 0x902E4A9E), (0x900F900A, 0x900F9010),
    (0x90154678, 0x9015467C), (0x902D1ACE, 0x902D1AD2), (0x902D1B80, 0x902D1E50),
    (0x902D1E98, 0x902D1F6E),
)
CONSUMER = (
    (TASK, TASK_DONE), (0x90225FB8, 0x90225FBC), (0x9003AD52, 0x9003AE66),
    (0x9003AEA0, 0x9003AEB4), (0x9003AB26, 0x9003AB8A), (0x9003D5AA, 0x9003D626),
    (0x9003D1D2, 0x9003D1D4), (0x9003CBDA, 0x9003CBDC), (0x9003C908, 0x9003C90A),
    (0x9003C21A, 0x9003C21C), (0x9003BC4E, 0x9003BC50), (0x9003B5B6, 0x9003B5BA),
    (0x90274B08, 0x90274B6C), (0x90372748, 0x90372900), (0x903735B0, 0x903735EC),
    (0x9036F5C4, 0x9036F628), (0x9036F67C, 0x9036F708), (0x902258CC, 0x902258D0),
    (0x902258D4, 0x902258D8),
)
HANDLERS = (
    (0x90373160, 0x903731D4), (IRQ, IRQ_DONE), (0x90372274, 0x90372748),
    (0x9003CC84, 0x9003CCA0),
)
VSYNC = (
    (0x9011CFA0, 0x9011CFC0), (0x9003C712, 0x9003C768), (0x9003C1AA, 0x9003C1AC),
    (0x9011D13E, 0x9011D14E), (0x9003CBE4, 0x9003CC2C), (0x9003CAC6, 0x9003CADE),
    (0x90372FD0, 0x903730B4), (0x903736D0, 0x90373760), (0x9003C7B4, 0x9003C7DA),
    (0x9003ABF8, 0x9003AD52),
)
GEOMETRY = (
    (0x901FAF44, 0x901FAF8A), (0x901FAF92, 0x901FAFA4), (0x901FB030, 0x901FB04A),
    (0x90267626, 0x90267640), (0x9026799C, 0x902679CE), (0x9012EB08, 0x9012EB1A),
    (0x900F4538, 0x900F4564), (0x900F4640, 0x900F4648), (0x9029B26A, 0x9029B27A),
    (0x90167038, 0x9016704E), (0x90267574, 0x9026759A), (0x90274BBC, 0x90274BF8),
    (0x90274B6C, 0x90274BBA), (0x9012A4DC, 0x9012A518), (0x9012A524, 0x9012A53C),
    (0x9012A592, 0x9012A596), (0x9015A08C, 0x9015A0D2), (0x902E4C76, 0x902E4C7E),
    (0x900F8F6A, 0x900F8F94), (0x90154332, 0x90154356), (0x9015435E, 0x9015437E),
    (0x90154384, 0x901543F2), (0x9015448C, 0x901544FC),
    (0x9015464C, 0x90154660), (0x90154674, 0x90154678), (0x902E5162, 0x902E5174),
)
CONFIGURE = (
    (0x9003A608, 0x9003A82C), (0x902D1B2C, 0x902D1B38), (0x902D1B46, 0x902D1B80),
    (0x9003B73C, 0x9003B896), (0x9003B8A4, 0x9003BB2C), (0x9003BB48, 0x9003BC4E),
    (0x9003BC50, 0x9003BD34), (0x9036EFBC, 0x9036F044), (0x9036F520, 0x9036F548),
    (0x9003B1D0, 0x9003B2A8), (0x9003B2CC, 0x9003B428), (0x9003B048, 0x9003B04C),
    (0x9003A9E2, 0x9003AA10), (0x9003AA30, 0x9003AB26), (0x9003D532, 0x9003D5AA),
    (0x90371800, 0x90371DAC), (0x90371DE0, 0x90371E9C), (0x9003D136, 0x9003D13A),
    (0x9037113C, 0x90371800), (0x90370C9C, 0x903710E4), (0x9003CC36, 0x9003CC56),
    (0x9036DD90, 0x9036DEEC), (0x9036E0DC, 0x9036E448), (0x9036E9C4, 0x9036EFB4),
    (0x90226018, 0x9022601C),
)
VENEERS = RELOCATED + (
    (0x10039DA8, 0x10039DD0), (0x10038328, 0x10038350), (0x1003A7EC, 0x1003A918),
)
LITERALS = (
    (0x9003BF84, 36), (0x9003B2BC, 12), (FLAGS_TABLE, 48), (0x90224E34, 4),
    (0x90225F38, 4), (0x90225F40, 4), (0x902D1E5C, 4), (0x902D2098, 4), (gpu.GPU_VT+44, 4),
    (0x9003B2A8, 4), (0x90225FBC, 4), (0x9003AE68, 24), (0x9003AE98, 4), (0x9003D8B4, 20),
    (0x902258D0, 4), (0x902258D8, 4), (0x90372D54, 60), (0x90371DB8, 12), (0x903734B0, 4),
    (0x9036F894, 44), (0x912895F4, 8), (0x91289624, 96), (0x9003D084, 8),
    (0x9003C840, 16), (0x91281C5C, 1), (0x9011D33C, 4), (0x9003CC74, 4),
    (0x9003CC80, 4), (0x90373490, 20), (0x9011D31C, 4),
    (0x900F4648, 8), (gpu.LCD_VTABLE+24, 4), (0x90267A04, 4),
    (0x9012A518, 4), (gpu.LAYER_VT+80, 4), (gpu.GPU_VT, 4), (0x90154628, 4),
    (0x90154356, 8), (0x9015437E, 6), (0x9003AA10, 32), (0x902D1B38, 14),
    (0x9003B896, 13), (0x9003BB30, 24), (0x9036F8C4, 8),
    (0x9003B2AC, 16), (0x9003B2C8, 4), (0x9003B70C, 4), (0x903710E8, 68),
    (0x90371DB0, 8), (0x90371DC4, 28), (0x903707C0, 24), (0x90371DAC, 4),
    (0x9036E4D0, 4), (0x9036D9A8, 4), (0x9003CC5C, 4), (0x9003CC6C, 4),
    (0x9022601C, 4), (0x9036E0C0, 28),
)


class Bus(Memory):
    def __init__(self) -> None:
        super().__init__()
        self.stores = []

    def access(self, address: int, size: int, mode: str, pc: int):
        result = super().access(address, size, mode, pc)
        if pc and mode == "w" and address >= PORT:
            self.stores.append((pc, address, size))
        return result

    def words(self, base: int, n: int = 1) -> tuple[int, ...]:
        return tuple(self.read(base+i*4, 4, 0) for i in range(n))


class Replay:
    def __init__(self, data: bytes):
        exact_image(data)
        self.mem = mem = Bus()
        self.pending = 0
        self.calls = []
        self.phases = []
        self.windows = DIRECT + PRODUCER + CONSUMER + HANDLERS + VSYNC + GEOMETRY + CONFIGURE + VENEERS
        for lo, hi in self.windows:
            mem.map(lo, read(data, rom(lo) if lo < 0x90000000 else lo, hi-lo), "x")
        for lo, length in LITERALS:
            mem.map(lo, read(data, lo, length), "r")
        for lo in (0x10039BFC, 0x10039C28, 0x10039D7C, 0x10039DD0):
            mem.map(lo, read(data, rom(lo), 4), "r")
        mem.map(STACK, bytes(4096), "rw")

        # Stock initialized-data table values, not constructed function pointers.
        copy = tuple(arm_lit(data, 0x90353074+i*4, i) for i in range(3))

        def saved(addr: int, n: int) -> bytes:
            return read(data, copied_address(*copy, addr, n), n)

        assert_equal(struct.unpack("<I", saved(0x10121CB8+24*UNIT, 4))[0], TASK | 1, "DISPDRV2 task")
        assert_equal(struct.unpack("<I", saved(0x101250F0+16*UNIT, 4))[0], IRQ, "second IRQ dispatcher")
        driver = bytearray(saved(DRIVER, 176))
        driver[4+UNIT] = 0  # warm profile selection
        struct.pack_into("<I", driver, 116+UNIT*4, WAKE_ID)
        assert_equal(struct.unpack_from("<I", driver, 124+UNIT*4)[0], 0, "initial unit is free")
        mem.map(DRIVER, driver, "rw")
        mem.map(PROFILE, saved(PROFILE, 104), "r")
        assert_equal(mem.words(DRIVER+168), (PROFILE,), "initial profile pointer")
        for addr, length in ((0x10121B98, 104), (0x10121C00+10, 10), (0x10121B20, 40)):
            mem.map(addr, saved(addr, length), "r")
        mem.map(0x1034DAF0+UNIT*104, bytes(104), "rw")
        mem.map(0x10125084+UNIT, bytes(1), "rw")
        for base, handle in zip((MUTEX, 0x1031B41C, 0x1031B44C), LOCK_IDS):
            mem.map(base+12*UNIT, struct.pack("<3I", 0, handle, 0), "rw")
        mem.map(0x1031AF24, bytes(4), "r")
        for base, n in ((0x1031AF6C, 144), (0x1031B08C, 104), (0x1031B15C, 104), (0x1031B22C, 48),
                        (0x1031B28C, 10), (0x1031B2A0, 56), (0x1031ABE0, 176), (0x1031AD40, 176),
                        (0x1031AF4C, 16), (0x1031B474, 56), (0x1031B464, 8), (0x1031B4E4, 16),
                        (0x1031B504, 16), (0x1031B524, 16), (0x101250A8, 4), (0x101250E0, 4),
                        (0x101250C8, 4), (RECORD, 176), (0x1031B544, 176), (0x1031B6A4, 96), (0x10350B50, 96),
                        (0x101250B0, 4), (0x10350AC0, 24), (0x10350B20, 16), (0x1034D930, 32)):
            mem.map(base+n*UNIT, bytes(n), "rw")
        mem.map(READY, bytes([4]), "rw")  # warm idle peripheral
        mem.map(ACTIVE, bytes(24), "rw")
        mem.map(0x1034D970+192*UNIT+48*SLOT, bytes(48), "rw")
        mem.map(0x1034DBC0+6016*UNIT, bytes(3008), "rw")
        mem.map(0x1031AEA0, bytes(48), "r")
        mem.map(0x1031AEE8, bytes(56), "r")
        mem.map(0x1031AF20, bytes(4), "r")
        mem.map(0x1031AF28, bytes(4), "r")
        mem.map(0x1031AF2C, bytes(32), "rw")
        mem.map(0x1011E374, bytes(4), "r")  # optional higher-level notifier absent

        # The GUI device directory and object identities are fixtures. The layer
        # and both address banks start empty. All dimensions come from stock code.
        mem.map(CFG, bytes(48), "rw")
        mem.map(0x10128718, struct.pack("<I", 1), "r")
        mem.map(gpu.GUI_REGISTRY, struct.pack("<2I", 4, gpu.DEVICES), "r")
        mem.map(gpu.DEVICES, struct.pack("<4I", gpu.LCD, 0, 0, 0), "r")
        mem.map(gpu.LCD, struct.pack("<I", gpu.LCD_VTABLE), "r")
        obj, _ = gpu.constructor(data)
        mem.map(gpu.GPU, obj, "rw")
        layer = bytearray(56)
        struct.pack_into("<I", layer, 0, gpu.LAYER_VT)
        layer[8:11] = bytes((SLOT, 0, 3))
        struct.pack_into("<I", layer, 48, gpu.GPU)
        mem.map(gpu.LAYER, layer, "rw")
        mem.map(LAYER_REGISTRY, bytes(196), "rw")
        mem.map(CONTROLLER+28, struct.pack("<I", gpu.LAYER), "r")

        # Inert words only: no interrupt generator, latch behavior or DMA.
        self.bank = u32(data, 0x91289624+UNIT*16+SLOT*4)
        assert_equal(self.bank, 0xA100B000, "unit 1 layer 1 register base")
        for start, offsets in (
            (PORT, (0x20, 0x24, 0x2C, 0x30, 0x40, 0x54, 0x58, 0x5C, 0x80, 0x84, 0x8C,
                    *range(0x90, 0xC0, 4), 0xC8, 0xCC, 0xE0, 0xE4, 0x104, 0x10C, 0xB04)),
            (self.bank, (0x54, 0x80, 0x84, 0x88, 0x8C, 0x90, 0xA0, 0xA4)),
        ):
            for offset in offsets:
                mem.map(start+offset, bytes(4), "rw")
        for offset in (0x600, 0x620):
            mem.map(self.bank+offset, bytes(24), "rw")

    def svc(self, uc, arm, number: int) -> None:
        pc = uc.reg_read(arm.UC_ARM_REG_PC)
        fn = uc.reg_read(arm.UC_ARM_REG_R1)
        args = uc.reg_read(arm.UC_ARM_REG_R0)
        sizes = {SYS_LOCK: 3, SYS_UNLOCK: 2, SYS_WAKE: 2, SYS_WAIT: 5}
        if number != 2 or pc != SVC+4 or fn not in sizes or len(self.calls) >= 64:
            raise ProbeFault(f"undeclared service {h(fn)} interrupt {number} at {h(pc)}")
        n = sizes[fn]
        self.mem.access(args, 4*n, "r", pc)
        fields = struct.unpack(f"<{n}I", uc.mem_read(args, 4*n))
        if fn == SYS_WAIT:
            assert_equal(fields, (WAKE_ID, 0x7FFF, 0x21, SP-12, 0xFFFFFFFF), "wait arguments")
            if not self.pending:
                raise ProbeFault("would wait: no modeled wake")
            self.mem.access(fields[3], 4, "w", pc)
            uc.mem_write(fields[3], struct.pack("<I", self.pending))
            self.pending = 0
        elif fn == SYS_WAKE:
            assert_equal(fields[0], WAKE_ID, "event handle")
            self.pending |= fields[1]
        else:
            assert_equal(fields[0] in LOCK_IDS, True, "semaphore handle")
            assert_equal(fields[1:], (1, 0xFFFFFFFF) if fn == SYS_LOCK else (1,), "semaphore arguments")
        self.calls.append((fn, *fields))
        uc.reg_write(arm.UC_ARM_REG_R0, 0)

    def run(self, start: int, end: int, regs: dict, thumb=True, limit=LIMIT):
        registers = [0]*15
        registers[13:15] = [SP, RETURN | int(thumb)]
        for idx, value in regs.items():
            registers[idx] = value
        bus = self.mem
        bus.stores.clear()
        before = len(self.calls)
        uc, arm, trace = run_cpu(bus, registers, start, end, self.windows, limit=limit,
                                 interrupt=self.svc, thumb=thumb)
        for region in bus.regions:
            if "w" in region.mode:
                region.data[:] = uc.mem_read(region.base, len(region.data))
        self.regs = {
            i: uc.reg_read(getattr(arm, "UC_ARM_REG_" + name))
            for i, name in enumerate([f"R{n}" for n in range(13)] + ["SP", "LR"])
        }
        self.phases.append((start, len(trace)))
        self.last_calls = self.calls[before:]
        return self.regs[0], trace

    def initialize(self):
        mem = self.mem
        unit, _ = self.run(0x9011CFAE, 0x9011CFC0, {})
        assert_equal(unit, UNIT, "logical device 0 chooses physical driver index 1")
        self.run(0x9003A608, RETURN, {0: unit, 1: 0})
        self.run(0x9036F520, 0x9036F548, {4: PROFILE-28, 5: unit}, False)
        assert_equal(mem.read(0x10125084+UNIT, 1, 0), 1, "profile scan flag")
        assert_equal(mem.words(QUEUED, 11), (0,)*11, "no seeded dimensions or source")
        assert_equal(mem.words(ACTIVE, 6), (0,)*6, "no seeded layer enable")

        mem.write(SP+20, 4, gpu.CFG, 0)
        _, trace = self.run(0x901FAF44, 0x901FAFA4, {4: INFO, 5: 0})
        checkpoints(trace, 0x9029B26A, 0x90167038, 0x90267574, 0x9026758A)
        assert_equal(0x901FAF66 in trace, False, "no size fallback")
        packed = (480 << 16) | 640
        assert_equal(mem.words(CFG, 6), (0, packed, 0, packed, 0, 7), "LCD INFO configuration")

        # Two modeled seams: omit the layer lock and platform GPU creation.
        # Across both seams keep stock register values and RAM, not new dimensions.
        self.run(0x9012A4DC, 0x902E4C9A, {1: gpu.LAYER, 2: CFG, 3: 1})
        rc, trace = self.run(0x902E4C76, 0x901543F2, self.regs)
        assert_equal(rc, gpu.OK, "GPU configuration accepted")
        checkpoints(trace, 0x90154352, 0x9015436E, 0x90154370, 0x9015437A, 0x90154384)
        assert_equal(mem.read(self.regs[5]+20, 2, 0), 7, "input format 7, option 0")
        assert_equal(mem.read(self.regs[3], 2, 0), 3, "native format 3, option 0")
        assert_equal(mem.read(self.regs[13]+20, 4, 0), 4, "four bytes per pixel")
        self.run(0x9015448C, 0x901544FC, self.regs)

    def publish(self, source: int):
        # Re-enter after the platform swap; only the separately queried address
        # crosses this seam. Stock code writes the GPU field and marks the layer.
        self.mem.write(SP, 4, source, 0)
        rc, _ = self.run(0x9015464C, 0x90154626, {4: gpu.GPU+4, 5: gpu.OK, 6: gpu.OK})
        self.run(0x902E5162, 0x902E5174, {0: rc, 4: gpu.LAYER, 5: gpu.OK})
        assert_equal(self.mem.words(gpu.GPU+12), (source,), "selected source")
        self.mem.write(SP+4, 4, LAYER_REGISTRY, 0)
        rc, trace = self.run(PUBLISH, PUBLISHED, {10: CONTROLLER})
        assert_equal(rc, gpu.OK, "layer submission")
        assert_equal(self.mem.words(LAYER_REGISTRY+128+4*SLOT), (source,), "registry source")
        return trace

    def receive(self):
        # One stock task iteration at a time; no scheduler is implied.
        return self.run(TASK, TASK_DONE, {0: UNIT})[1]

    def irq(self, status: int):
        self.mem.write(PORT+0x2C, 4, status, 0)
        return self.run(IRQ, IRQ_DONE, {}, False)[1]

    def banks(self):
        return tuple(self.mem.words(self.bank+off, 6) for off in (0x600, 0x620))

    def armed(self):
        return (self.mem.read(READY, 1, 0), self.mem.read(PORT+32, 4, 0), *self.mem.words(SLOTS, 4))


def checkpoints(trace, *pcs):
    it = iter(trace)
    for pc in pcs:
        assert_equal(pc in it, True, f"ordered CPU checkpoint {h(pc)}")


IDLE = (4, 0, 0, 0, 0, 0)
EMPTY = (0,)*6
WIDTH, HEIGHT, STRIDE = 640, 480, 2560  # expected, never seeded


def enable(a: Replay) -> list[int]:
    mem = a.mem
    assert_equal(a.pending, 0, "inactive layer does not queue a source-only update")
    assert_equal(mem.words(QUEUED+8, 2), (WIDTH, HEIGHT), "driver width and height")
    assert_equal(mem.words(QUEUED+36), (STRIDE,), "driver byte stride")
    rc, _ = a.run(0x9003B1D0, RETURN, {0: UNIT, 1: SLOT, 2: 1})
    assert_equal(rc, 0, "DispSetLayerEn")
    assert_equal(mem.words(0x1031AF3C+4*SLOT), (1,), "deferred layer enable")
    a.run(0x9011D13E, 0x9011D14E, {5: UNIT, 6: 0})
    assert_equal(mem.words(0x1031AF2C, 4), (1, 4, 0, 0x9011CFA1), "VSync registration")
    a.run(0x9003CAC6, 0x9003CADE, {6: UNIT, 7: 1, 9: DRIVER})
    counter = 0x101250E0+UNIT*4
    counts = [mem.read(counter, 4, 0)]
    for pulse in range(4):
        trace = a.irq(2)
        checkpoints(trace, 0x903736D0)
        counts.append(mem.read(counter, 4, 0))
        assert_equal(a.pending, 4 if pulse == 3 else 0, "one-shot fourth IRQ")
        assert_equal(mem.words(STATE), (0,), "IRQ does not itself enable the layer")
    assert_equal(counts, [4, 3, 2, 1, 0], "VSync countdown")
    checkpoints(trace, 0x9003C7B4)
    checkpoints(a.receive(), 0x9003ABF8, 0x9011CFA0)
    assert_equal((mem.words(STATE), a.pending), ((1,), 2), "task enables layer and requests full update")
    checkpoints(a.receive(), 0x9003A9E2, 0x9003D532, 0x90371800, 0x903719CC)
    assert_equal(mem.read(ACTIVE+1, 1, 0), 2, "stock active layer field")
    return counts


def handoff(a: Replay, idx: int, source: int) -> dict:
    stage, complete, notify = ((0x903717D0, 0x9037104C, 0x9003CC46),
                               (0x903725C0, 0x90372274, 0x9003CC90))[idx]
    start = a.bank + 0x600 + 32*idx
    before = a.banks()
    assert_equal(before[idx], EMPTY, "no bank prefill")
    assert_equal(a.armed(), (5, 16, 1, stage, 1, 0), "first callback")
    if idx:
        armed = a.armed()
        assert_equal(0x903731AC in a.irq(64), False, "unassigned slot has no callback")
        assert_equal((a.armed(), a.banks()), (armed, before), "unrelated IRQ cannot update address")
    trace = a.irq(16)
    checkpoints(trace, 0x903731AC, stage)
    assert_equal(a.armed(), (5, 32, 0, 0, 1, complete), "completion callback")
    end = source+STRIDE*HEIGHT-1
    banks = a.banks()
    assert_equal(banks[idx], (1, source, end, STRIDE, 0, STRIDE), "bank range and pitch")
    assert_equal(banks[1-idx], before[1-idx], "other bank preserved")
    writes = {addr: pc for pc, addr, size in a.mem.stores if size == 4 and start <= addr < start+24}
    pcs = [writes[start+offset] for offset in (4, 8, 12)]
    assert_equal(pcs, ([0x9036EEF0, 0x9036EEEC, 0x9036EF1C], [0x90372548, 0x90372550, 0x90372534])[idx],
                 "stock writer PCs for start, inclusive end and stride")
    if idx:
        assert_equal((0x9037255C, a.bank+0xA4, 4) in a.mem.stores, True, "update strobe store")
    checkpoints(a.irq(32), complete, notify)
    assert_equal(a.last_calls, [(SYS_UNLOCK, LOCK_IDS[2], 1)], "completion releases third semaphore")
    assert_equal((a.armed(), a.banks()), (IDLE, banks), "idle after completion")
    return {"register_base": h(start), "start": h(banks[idx][1]), "inclusive_end": h(banks[idx][2]),
            "step_bytes": banks[idx][3], "writer_pcs": [h(pc) for pc in pcs],
            "callbacks": [h(stage), h(complete), h(notify)]}


def replay(data: bytes, pair: tuple[int, int]) -> dict:
    a = Replay(data)
    mem = a.mem
    for source in pair:
        for reg in mem.regions:
            if max(reg.base, source) < min(reg.base+len(reg.data), source+HEIGHT*STRIDE):
                raise ProbeFault("pixel backing must remain unmapped")
    a.initialize()
    checkpoints(a.publish(pair[0]), 0x9003BC50, 0x9003B8E4)
    counts = enable(a)
    first = handoff(a, 0, pair[0])

    checkpoints(a.publish(pair[1]), ENTRY)
    assert_equal(a.pending, 16, "source-only task wake")
    assert_equal([call[0] for call in a.last_calls], [SYS_LOCK, SYS_WAKE, SYS_UNLOCK], "submission")
    src = pair[1]
    row = (src, 0, src+HEIGHT*STRIDE-1, 0, STRIDE, 0)
    assert_equal(mem.words(QUEUED, 11), (src, gpu.LAYER, WIDTH, HEIGHT, 0, *row), "queued source")
    checkpoints(a.receive(), 0x9003AD52, 0x9003AB2A, 0x9003D5AA, 0x90372748)
    assert_equal((mem.words(QUEUED), mem.words(QUEUED+20)), ((0,), (0,)), "queue consumed")
    assert_equal(mem.words(SNAPSHOT, 2), (src, gpu.LAYER), "copy preserved source and cookie")
    assert_equal(mem.words(SNAPSHOT+20), (0,), "snapshot retired")
    assert_equal((mem.words(STAGE, 6), mem.words(LOW, 6)), (row, row), "staged range")
    second = handoff(a, 1, src)
    assert_equal(a.pending, 0, "no modeled wake outstanding")
    return {"vsync_countdown": counts, "initial": first, "change": second,
            "task_wakes": [h(k[2]) for k in a.calls if k[0] == SYS_WAKE],
            "phases": len(a.phases),
            "task_trace_lengths": [n for pc, n in a.phases if pc == TASK],
            "irq_trace_lengths": [n for pc, n in a.phases if pc == IRQ],
            "modeled_services": len(a.calls)}


def verify(data: bytes) -> dict:
    exact_image(data)
    outputs = pool.verify(data)["query_outputs"]
    pair = tuple(int(q["output"], 16) for q in outputs)
    assert_equal(pair, (0x2F911400, 0x2FA62C00), "stock pool-derived query outputs")
    result = replay(data, pair)
    reverse = replay(data, pair[::-1])
    return {"image": {"size": SIZE, "sha256": SHA256}, "driver_unit": UNIT, "layer": SLOT,
            "width": WIDTH, "height": HEIGHT, "format_in": 7, "native_format": 3, "bytes_per_pixel": 4,
            "task": h(TASK), "irq_dispatch": h(IRQ), "queue": h(QUEUED),
            "scenario_88_then_92": result,
            "controls": {"reverse_order_starts": [reverse[k]["start"] for k in ("initial", "change")],
                         "unassigned_irq_0x40_preserves_banks_and_slots": True},
            "caps_per_slice": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Warm stock CPU slices. Host selects swap order, platform seams and pending IRQ bits. "
                      "Memory-only registers; no pixel reads, DMA, actual VSync timing, boot or physical LCD proof."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    print(json.dumps(verify(parser.parse_args().firmware.read_bytes()), indent=2))
