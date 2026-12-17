#!/usr/bin/env python3
"""Verify stock GPU command-slot allocation and submit ABI with explicit fake I/O."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, arm_lit, assert_equal, h, read
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import RESET, origin, rt
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import RET, arm_jump, make
from d3300_unicorn_info_rectangle_path import verify as rectangle

LIMIT, MMIO = 1024, 0x31000000
RING, SLOT_TABLE, MEMPOOL = 0x10128B9C, 0x103D3180, 0x10138C8C
OFFSET_BASE, FREE_NODES = 0x80, 0x2000B000


def machinery(data, rom_code, rom_words):
    mem = make(data, ())
    for lo, hi in rom_code:
        mem.map(rt(lo), read(data, lo, hi-lo), "x")
    for at in rom_words:
        mem.map(rt(at), read(data, at, 4), "r")
    return mem, tuple((rt(lo), rt(hi)) for lo, hi in rom_code)


def allocate(data):
    original = ((0x9161F160, 0x9161F204), (0x91613880, 0x91613894), (0x9163F5F8, 0x9163F654),
                (0x9163F684, 0x9163F6B4), (0x9164F9CC, 0x9164FA3C), (0x9164FA74, 0x9164FAA8),
                (0x9164FB30, 0x9164FB54))
    mem, windows = machinery(data, original, (0x91614578, 0x9161F278, 0x9161F27C, 0x9164FCE0))
    # The original allocator operates on an already initialized free-list. Each
    # node is 8 KiB and requires no host allocator callback in this scenario.
    offsets = tuple(OFFSET_BASE + jump*8192 for jump in range(3))
    nodes = [struct.pack("<4I", start, start, 8192, FREE_NODES+16*(n+1) if n<2 else 0)
             for n, start in enumerate(offsets)]
    mem.map(FREE_NODES, b"".join(nodes), "rw")
    mem.map(MEMPOOL, struct.pack("<4I", 0, FREE_NODES, 1, 0), "rw")
    mem.map(0x10128BD4, bytes(52), "rw")
    mem.map(RING, b"\xCC"*16, "rw")
    mem.map(SLOT_TABLE, bytes(12), "rw")
    mem.map(0x10138DCC, b"\xCC"*4, "rw")
    regs = registers(thumb=False)
    regs[6] = 0x10128B20
    cpu, arm, trace = run_cpu(mem, regs, rt(original[0][0]), rt(original[0][1]), windows,
                              thumb=False, limit=LIMIT)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 1, "stock initializer successful result")
    slots = bytes(cpu.mem_read(SLOT_TABLE, 12))
    ring = bytes(cpu.mem_read(RING, 16))
    assert_equal(struct.unpack("<3I", slots), offsets, "stock caller stores all three allocation offsets")
    assert_equal(struct.unpack("<4I", ring), (offsets[0], 2048, 0, 0), "real ring capacity is 2048 words")
    assert_equal(struct.unpack("<2I", cpu.mem_read(MEMPOOL, 8)), (FREE_NODES+32, 0), "free list exhausted exactly")
    return slots, ring, {"instructions": len(trace), "words_per_slot": 2048, "bytes_per_slot": 8192,
                         "slots": [h(x) for x in offsets], "initial_slot": 0}


def submit(data, slots, ring, generated, *, busy=False, empty=False, index=None, aperture=MMIO,
           command_memory=0x2000C000):
    original = ((0x916185D8, 0x916185EC), (0x91613764, 0x916137D4),
                (0x9164F74C, 0x9164F764), (0x9164F6D0, 0x9164F6EC), (0x91657BA8, 0x91657BB4))
    mem, windows = machinery(data, original, (0x91617688, 0x91614564, 0x91614568, 0x9161456C, 0x91614570,
                                             0x9164F764, 0x9164F728, 0x91657BB8))
    offset, capacity, _, slot = struct.unpack("<4I", ring)
    if index is not None:
        slot = index
        offset = struct.unpack_from("<I", slots, 4*slot)[0]
    staged = b"" if empty else struct.pack(f"<{len(generated)}I", *generated)
    command_words = len(staged)//4
    mutation = "r" if (busy or empty) else "rw"
    mem.map(RING, struct.pack("<4I", offset, capacity, command_words, slot), mutation)
    mem.map(SLOT_TABLE, slots, "r")
    mem.map(0x10138C84, b"\xCC"*4, "rw")  # software submit flag of this routine
    mem.map(0x1013DBBC, struct.pack("<I", aperture), "r")
    if not empty:
        # A declaration of immutable ready/busy status is the entire fake
        # peripheral. The two eventual writes are captured, never executed
        # against any real hardware. All other addresses remain unmapped.
        mem.map(aperture+32, struct.pack("<I", 2 if busy else 0), "r")
    mem.map(aperture+80, b"\xCC"*8, mutation)
    mem.map(command_memory+offset, staged or b"\xCC"*8, "r")
    try:
        cpu, _, trace = run_cpu(mem, registers(thumb=False), rt(original[0][0]), RET, windows,
                                thumb=False, limit=128 if busy else LIMIT)
    except ProbeFault as exc:
        if not busy or "instruction/time cap reached" not in str(exc):
            raise
        return {"result": "busy status never grants submission", "fault": str(exc)}
    if busy:
        raise ProbeFault("a busy status incorrectly advanced the GPU slot")
    registers_out = bytes(cpu.mem_read(aperture+80, 8))
    words = struct.unpack("<2I", registers_out)
    if empty:
        assert_equal(registers_out, b"\xCC"*8, "empty slot returns without touching device inputs")
        return {"instructions": len(trace), "result": "empty slot does not submit"}
    assert_equal(words, (offset, command_words-1), "stock submits slot offset and count minus one")
    next_slot = (slot+1)%3
    next_offset = struct.unpack_from("<I", slots, 4*next_slot)[0]
    assert_equal(struct.unpack("<4I", cpu.mem_read(RING, 16)), (next_offset, capacity, 0, next_slot),
                 "stock submit resets pending words and advances three-slot ring")
    assert_equal(cpu.mem_read(command_memory+offset, len(staged)), staged, "opaque command memory unchanged")
    return {"instructions": len(trace), "submitted_slot": slot, "next_slot": next_slot,
            "writes": {"0x50": h(words[0]), "0x54": words[1]}, "remaining_words": 0}


def verify(data):
    exact_image(data)
    assert_equal(read(data, origin(0x1013DBBC, RESET), 8), bytes(8),
                 "actual reset init does not supply a GPU aperture or command-memory base")
    for pc, register, expected in ((0x9161F180, 5, SLOT_TABLE), (0x91613774, 4, RING),
                                   (0x916137C4, 0, SLOT_TABLE), (0x9164F74C, 2, 0x1013DBBC)):
        assert_equal(arm_lit(data, pc, register), expected, "stock graphics globals")
    stock = {"allocation_calls": [arm_jump(data, a, 0x9163F5F8) for a in (0x9161F17C, 0x9161F1A0, 0x9161F1C0)],
             "submit_call": arm_jump(data, 0x916185E8, 0x91613764),
             "status_poll": loc(0x9164F754), "write": loc(0x9164F6E4),
             "apertures_reset_backing": loc(origin(0x1013DBBC, RESET))}
    slots, ring, allocation = allocate(data)
    generated = [int(w, 16) for w in rectangle(data)["begin_draw"]["command_words"]]
    return {"image": {"size": SIZE, "sha256": SHA256}, "stock": stock, "allocation": allocation,
            "submit": [submit(data, slots, ring, generated, index=i) for i in (0, 2)],
            "controls": {"empty": submit(data, slots, ring, generated, empty=True),
                         "busy": submit(data, slots, ring, generated, busy=True)},
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Explicit test status at offset 0x20 and captured register writes, with no GPU response or "
                      "command interpretation. Slot offsets are from a seeded free list, not camera addresses."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    args = p.parse_args()
    try:
        with args.firmware.open("rb") as f:
            print(json.dumps(verify(f.read(SIZE+1)), indent=2))
    except (ValueError, ProbeFault) as exc:
        p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
