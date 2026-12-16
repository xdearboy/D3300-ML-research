#!/usr/bin/env python3
"""Execute the stock command pool and submit from its actual address range."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, assert_equal, h, read, thumb_blx_imm, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_background import setup_commands
from d3300_unicorn_info_gpu_binding import bind, native, setup, stock_config
from d3300_unicorn_info_gpu_contour import compile_edges
from d3300_unicorn_info_gpu_flip import execute
from d3300_unicorn_info_gpu_irq import initialize, static as irq_map
from d3300_unicorn_info_gpu_pool import POOL_BASE, addresses, plan_pool, select_pair, serialize, surface
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_gpu_submit import MEMPOOL, RING, SLOT_TABLE, submit
from d3300_unicorn_info_lcd_dispatch import RET, arm_jump, make, thumb_jump
from d3300_unicorn_info_rectangle_path import exercise

LIMIT = 1024
BASE_INIT, BASE_STOP = 0x901692CE, 0x901692D4
COMMAND_BASE, EXTENT, SLOT_BYTES = 0x2DD00000, 0xB2AC00, 8192
HEAP_CTRL, HEAP = 0x101388B0, 0x2000B000


def stock(data):
    assert_equal(thumb_blx_imm(data, 0x9029EA34), 0x90225AAC, "Thumb stock memory initializer")
    assert_equal((u32(data, 0x90225AAC), u32(data, 0x90225AB0)),
                 (0xE51FF004, rt(0x9164FCCC)), "original interworking loader")
    assert_equal(u32(data, 0x90169324), COMMAND_BASE, "stock start literal")
    assert_equal(u32(data, 0x9164FCE4), EXTENT, "stock lazy free region extent")
    assert_equal(u32(data, 0x9016932C), COMMAND_BASE+EXTENT, "stock surface pool begins just past GPU workspace")
    assert_equal(COMMAND_BASE+EXTENT, POOL_BASE, "command and display pool do not overlap")
    assert_equal(u32(data, 0x91618E44), 0x9030DAC1, "stock allocator arm-to-Thumb veneer")
    assert_equal(u32(data, 0x9030DAF4), HEAP_CTRL, "actual CPU metadata heap anchor")
    return {"init": [thumb_jump(data, 0x901692D0, 0x9029EA32), loc(0x9029EA34),
                     loc(0x90225AAC), loc(0x9164FCCC)],
            "base_literal": loc(0x90169324), "size_literal": loc(0x9164FCE4),
            "heap_call": [arm_jump(data, x, 0x91618E40) for x in (0x9164F940, 0x9164FAAC)],
            "heap_implementation": loc(0x902A3FB6),
            "fill_submit_callsite": arm_jump(data, 0x916171CC, 0x916185D8)}


def load_base(data):
    code = ((BASE_INIT, BASE_STOP), (0x9029EA32, 0x9029EA3C), (0x90225AAC, 0x90225AB0))
    mem = make(data, code, ((0x90169324, 4), (0x90225AB0, 4)))
    original = (0x9164FCCC, 0x9164FCE0)
    mem.map(rt(original[0]), read(data, original[0], original[1]-original[0]), "x")
    mem.map(rt(0x9164FCE0), read(data, 0x9164FCE0, 12), "r")
    mem.map(MEMPOOL, bytes(16), "rw")
    windows = code+((rt(original[0]), rt(original[1])),)
    cpu, _, trace = run_cpu(mem, registers(), BASE_INIT, BASE_STOP, windows, limit=LIMIT)
    state = bytes(cpu.mem_read(MEMPOOL, 16))
    assert_equal(struct.unpack("<4I", state), (0, 0, 0, COMMAND_BASE), "stock initializer authors workspace")
    return state, len(trace)


def allocate(data, base_state):
    original = ((0x9161F160, 0x9161F204), (0x91613880, 0x91613894), (0x9163F5F8, 0x9163F654),
                (0x9163F684, 0x9163F6B4), (0x9164F920, 0x9164F978), (0x9164F9CC, 0x9164FB54),
                (0x91618E40, 0x91618E44))
    literals = (0x91614578, 0x9161F278, 0x9161F27C, 0x9164FCE0, 0x9164FCE4, 0x91618E44)
    mem, windows = setup(data, original, literals)
    for lo, hi in ((0x9030DAC0, 0x9030DAC8), (0x902A3FB6, 0x902A3FF0)):
        mem.map(lo, read(data, lo, hi-lo), "x")
        windows += ((lo, hi),)
    mem.map(0x9030DAF4, read(data, 0x9030DAF4, 4), "r")
    mem.map(HEAP_CTRL, struct.pack("<2I", HEAP, HEAP_CTRL), "rw")
    # Small clean CPU metadata heap: stock Thumb malloc splits a real free
    # node four times. The GPU arena base/extent are not supplied by this fixture.
    mem.map(HEAP, struct.pack("<2I", 0, 16)+bytes(248), "rw")
    mem.map(MEMPOOL, base_state, "rw")
    mem.map(0x10128BD4, bytes(52), "rw")
    mem.map(RING, b"\xCC"*16, "rw")
    mem.map(SLOT_TABLE, bytes(12), "rw")
    mem.map(0x10138DCC, b"\xCC"*4, "rw")
    regs = registers(thumb=False)
    regs[6] = 0x10128B20
    cpu, arm, trace = run_cpu(mem, regs, rt(original[0][0]), rt(original[0][1]), windows,
                              limit=LIMIT, thumb=False)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 1, "stock real-address slot allocator returns success")
    slots = struct.unpack("<3I", cpu.mem_read(SLOT_TABLE, 12))
    expected = tuple(COMMAND_BASE+i*SLOT_BYTES for i in range(3))
    assert_equal(slots, expected, "stock first three locations from the initialized reserved block")
    ring = bytes(cpu.mem_read(RING, 16))
    assert_equal(struct.unpack("<4I", ring), (COMMAND_BASE, 2048, 0, 0), "stock ring begins empty")
    used_head, free_head, inited, start = struct.unpack("<4I", cpu.mem_read(MEMPOOL, 16))
    assert_equal((used_head, free_head, inited, start), (HEAP+144, HEAP+240, 1, COMMAND_BASE),
                 "actual Thumb allocator returns all four bounded metadata chunks")
    assert_equal(struct.unpack("<4I", cpu.mem_read(free_head, 16)),
                 (COMMAND_BASE, COMMAND_BASE+3*SLOT_BYTES, EXTENT-3*SLOT_BYTES, 0),
                 "physical workspace remains contiguous after three stock allocations")
    return ring, slots, {"steps": len(trace), "allocations": [h(v) for v in slots],
                         "free_after": h(COMMAND_BASE+3*SLOT_BYTES), "bytes_left": EXTENT-3*SLOT_BYTES}


def no_arena(data):
    original = ((0x9164F9CC, 0x9164FA00), (0x9164FB38, 0x9164FB40))
    mem, windows = setup(data, original, (0x9164FCE0,))
    mem.map(MEMPOOL, bytes(16), "r")
    cpu, arm, trace = run_cpu(mem, registers(SLOT_BYTES, 32, thumb=False), rt(original[0][0]), RET,
                              windows, limit=LIMIT, thumb=False)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 0xFFFFFFFF, "reset region has no command allocation")
    return {"steps": len(trace), "result": "no slot without the stock area initializer"}


def verify(data):
    exact_image(data)
    mapping = stock(data)
    base, steps = load_base(data)
    ring, slots, allocation = allocate(data, base)
    aperture, _ = irq_map(data)
    initialized, _ = initialize(data, aperture)
    ring_mapping = struct.unpack_from("<I", initialized, 8)[0]
    assert_equal(ring_mapping, 0, "original driver writer treats stock pool words as absolute RAM")
    state, sizes, _ = plan_pool(data)
    display_pool, _ = addresses(data, state, sizes)
    pair, _ = select_pair(data, display_pool, 0)
    attrs, _ = serialize(data, pair)
    pair, _ = surface(data, attrs)
    (width, height, bpp), _ = stock_config(data)
    desc, _ = native(data, width, height, bpp, pair)
    target, _ = bind(data, desc, bpp, pair, 0, command_state=True)
    commands = execute(data, target, ring, pair, 0, aperture=aperture, command_memory=ring_mapping)
    assert_equal(commands["synthetic_registers"]["0x50"], h(COMMAND_BASE), "stock submission uses real pool slot")
    shape, _ = setup_commands(data, 0)
    outline = exercise(data, shape)[1]
    contour = compile_edges(data, outline, ring, width=width, height=height, command_memory=ring_mapping)
    native_words = [int(word, 16) for word in contour["words"]]
    draw_submit = submit(data, struct.pack("<3I", *slots), ring, native_words,
                         aperture=aperture, command_memory=ring_mapping)
    assert_equal(draw_submit["writes"], {"0x50": h(COMMAND_BASE), "0x54": 21}, "same captured contour submitted")
    return {"image": {"size": SIZE, "sha256": SHA256}, "static": mapping, "init_steps": steps,
            "command_workspace": [h(COMMAND_BASE), h(COMMAND_BASE+EXTENT-1)],
            "allocation": allocation, "real_slot_submission": commands,
            "rectangle_packet_submission": {"words": len(native_words), "submit": draw_submit},
            "negative_no_arena": no_arena(data),
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Stock command memory and device addresses in isolated Unicorn. The warm host fixture supplies "
                      "only CPU metadata heap, stock-compatible renderer context, and modeled ready status. "
                      "No physical RAM/GPU accesses, no acceleration or scanout output."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    args = p.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE+1)), indent=2))
        except (ValueError, ProbeFault) as exc:
            p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
