"""Publish all 79 D3300 C1.02 INFO fields in a post-lock, zero-subscriber host fixture."""
from __future__ import annotations

import struct

from d3300_info_table_evidence import assert_equal, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import RESET, origin
from d3300_unicorn_info_property596 import FACTORY, OPERATOR, STORAGE, constructors, fixture, words

UPDATE, GROUP, BLOCK = 0x103861E8, 0x104929D0, 0x104B9044
ROWS, RECORDS = 0x914ED324, 0x9146F6D0
START, STOP = 0x9016626C, 0x9016627E


def publish_group(data: bytes, normalized: bytes) -> bytes:
    """Return the 4,008-byte property bank, stopping before the notification flush."""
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
    mem.map(BLOCK, normalized, "r")
    # Optional history disabled. A stock update-operator layout with no subscribers.
    mem.map(OPERATOR, obj+words(UPDATE, 0, 0, 0), "r")
    mem.map(UPDATE, words(0x91545B18, 0, 128, 4), "r")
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

    regs[4], regs[7] = 0xF0000000, GROUP
    cpu, arm, trace = run_cpu(mem, regs, START, STOP, windows, limit=14000)
    assert_equal((cpu.reg_read(arm.UC_ARM_REG_R4), trace.count(0x90169A5E),
                  trace.count(0x9016A3AC), trace.count(0x9016A2CA), trace.count(0x9016A2F2)),
                 (0xF0000000, 79, 75, 3, 1), "complete successful group loop and typed dispatch")
    bank = bytes(cpu.mem_read(STORAGE, 4008))
    assert_equal(bank == expected, True, "entire property bank vs independent row projection")
    return bank
