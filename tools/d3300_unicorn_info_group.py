"""Publish all 79 D3300 C1.02 INFO fields with a stock empty notification list."""
from __future__ import annotations

import struct

from d3300_info_table_evidence import assert_equal, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import RESET, RET, origin
from d3300_unicorn_info_property596 import (
    FACTORY, MANAGER, OPERATOR, STORAGE, cinfo_mutex, constructors, fixture, words,
)

UPDATE, GROUP, BLOCK = 0x103861E8, 0x104929D0, 0x104B9044
ROWS, RECORDS = 0x914ED324, 0x9146F6D0
START, STOP = 0x9016626C, 0x9016627E


def empty_notifier(data):
    windows = ((0x900FA6F0, 0x900FA706), (0x90132A54, 0x90132A74), (0x90164C78, 0x90164C84),
               (0x90164C5A, 0x90164C72), (0x900F44A4, 0x900F44AE))
    mem, regs = fixture(data, windows, ((0x900FA718, 4), (0x90132A78, 4), (0x90164C98, 4),
                                        (0x90164C74, 4), (0x900F4510, 4)))
    mem.map(UPDATE, bytes(72), "rw")
    regs[0] = UPDATE
    cpu, _, _ = run_cpu(mem, regs, windows[0][0], RET, windows, limit=120)
    return bytes(cpu.mem_read(UPDATE, 72))


def run_worker(data, mem, regs, windows, snapshot, normalized):
    assert_equal(len(snapshot), 52, "source snapshot size")
    extra, calls, mutex = cinfo_mutex(data, mem)
    direct = ((0x9019CD66, 0x9019DF80), (0x90274B08, 0x90274B6C),
              (0x90166252, 0x9016626C), (0x9016627E, 0x90166296), (0x90166132, 0x90166136),
              (0x9028FEB6, 0x9028FEBC), (0x90132984, 0x901329AC), (0x901329D8, 0x90132A04),
              (0x90132884, 0x90132888), (0x90164BD0, 0x90164BD6), (0x90164C1E, 0x90164C2A),
              (0x90164C54, 0x90164C56))
    for lo, hi in direct:
        mem.map(lo, read(data, lo, hi-lo), "rx" if lo == 0x9019CD66 else "x")
    for addr in (0x9019DF80, 0x91516DC0, 0x9152F7A0, 0x9152F7B0):
        mem.map(addr, read(data, addr, 4), "r")
    node, source = 0x20003000, 0x20004000
    mem.map(BLOCK, bytes(316), "rw")
    mem.map(FACTORY+8, words(UPDATE), "r")
    mem.map(GROUP-8, words(node), "rw")
    mem.map(GROUP+4, words(MANAGER), "r")
    mem.map(node, words(node, node, 0, source), "r")
    mem.map(source, bytes(snapshot), "r")
    regs[0] = GROUP-0x2BC
    cpu, arm, trace = run_cpu(mem, regs, 0x9019CD66, 0x9019DE68, windows+extra+direct,
                              limit=15000, wall_seconds=1, interrupt=mutex)
    assert_equal((len(calls), cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R6)),
                 (2, 0xF0000000, 0xF0000000), "worker publication and decoder status")
    assert_equal(trace.count(0x901329D8), 1, "empty notification flush")
    assert_equal(bytes(cpu.mem_read(BLOCK, 316)) == normalized, True, "decoder vs isolated copy")
    return cpu, trace


def publish_group(data: bytes, normalized: bytes, *, snapshot: bytes | None = None) -> bytes:
    """With a snapshot, decode and publish in one run. Otherwise test just the post-lock writer."""
    exact_image(data)
    assert_equal(len(normalized), 316, "normalized INFO group size")
    pointer, obj, _, _ = constructors(data)
    windows = ((START, STOP), (0x9028FEAA, 0x9028FEB0), (0x90169A28, 0x90169A74),
               (0x9016994E, 0x90169952), (0x903513AC, 0x903513B6), (0x9016976C, 0x90169866),
               (0x9016A2CA, 0x9016A31A), (0x9016A3A2, 0x9016A3A4), (0x9016A3AC, 0x9016A3DA),
               (0x9013291C, 0x90132984), (0x900FA70E, 0x900FA716))
    mem, regs = fixture(data, windows, ((0x9028FEC8, 4), (0x9152826C, 4), (0x903513B8, 4),
                                        (0x90169B20, 8), (0x9144B9E8, 4), (0x91545B18, 4),
                                        (0x90132A48, 4), (ROWS, 79*12)))
    mem.map(FACTORY, pointer, "r")
    mem.map(GROUP, words(0x9152826C), "r")
    # Optional history disabled. A stock update-operator layout with no subscribers.
    mem.map(OPERATOR, obj+words(UPDATE, 0, 0, 0), "r")
    mem.map(UPDATE, empty_notifier(data), "r")
    for kind in (2, 3, 12):
        slot = 0x10138B14 + 8*kind
        mem.map(slot, read(data, origin(slot, RESET), 8), "r")
    default = read(data, 0x9146E728, 4008)
    mem.map(STORAGE, default, "rw")
    expected = bytearray(default)
    for i in range(79):
        key, size, source = struct.unpack("<3I", read(data, ROWS+12*i, 12))
        row = RECORDS+20*key
        mem.map(row, read(data, row, 20), "r")
        mem.map(UPDATE+0x48+16*key, bytes(16), "r")
        offset = u32(data, row)-STORAGE
        assert_equal((source, size in (1, 4), 0 <= offset <= len(default)-size),
                     (BLOCK+4*i, True, True), "source, size and destination bounds")
        expected[offset:offset+size] = normalized[4*i:4*i+size]

    if snapshot is None:
        mem.map(BLOCK, normalized, "r")
        regs[4], regs[7] = 0xF0000000, GROUP
        cpu, arm, trace = run_cpu(mem, regs, START, STOP, windows, limit=14000)
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R4), 0xF0000000, "group return status")
    else:
        cpu, trace = run_worker(data, mem, regs, windows, snapshot, normalized)
    assert_equal((trace.count(0x90169A5E), trace.count(0x9016A3AC),
                  trace.count(0x9016A2CA), trace.count(0x9016A2F2)),
                 (79, 75, 3, 1), "complete successful group loop and typed dispatch")
    bank = bytes(cpu.mem_read(STORAGE, 4008))
    assert_equal(bank == expected, True, "entire property bank vs independent row projection")
    return bank
