#!/usr/bin/env python3
"""Replay stock ordinary INFO's target descriptors into graphics command RAM."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, arm_lit, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import rom
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_gpu_binding import (BACK, BLOCK, CTX, EGL_API, FRONT, GPU, SURFACE, SWAP_VG, VG, VG_API,
                                           VG_CTX, bind, native, reset_word, setup, stock_config)
from d3300_unicorn_info_gpu_pool import addresses, plan_pool, select_pair, serialize, surface
from d3300_unicorn_info_gpu_source import query, registers
from d3300_unicorn_info_gpu_submit import MMIO, allocate
from d3300_unicorn_info_lcd_dispatch import arm_jump

LIMIT, GPU_RAM = 1536, 0x2000C000
ENTRY, STOP = 0x9163DFF0, 0x91618FE0
RING_PTR, TARGET_WORD, IRQ_MASK = 0x1013DBC0, GPU+80, 0x10138C88
DIV_KERNEL, DIV_RAW = 0x915C4C4C, 0x915C4C54


def stock(data):
    assert_equal(rom(rt(DIV_RAW)), DIV_KERNEL, "real division branch crosses distinct ROM-RAM copies")
    assert_equal(u32(data, DIV_KERNEL), 0xE3B02000, "target starts the real division routine")
    for caller, reg, addr in ((0x9161BDC8, 4, GPU), (0x9164F41C, 2, RING_PTR)):
        assert_equal(arm_lit(data, caller, reg), addr, "renderer command globals")
    assert_equal(u32(data, 0x9161F624), 0xE51F43BC, "negative displacement renderer literal")
    assert_equal(u32(data, 0x9161F270), GPU, "command append uses same renderer state")
    return {
        "entry": loc(ENTRY), "stop": loc(STOP),
        "division": {**arm_jump(data, 0x9161BDDC, DIV_RAW),
                     "actual_rom": loc(DIV_KERNEL), "runtime": h(rt(DIV_RAW))},
        "flush": arm_jump(data, 0x9161E490, 0x9161BDC4),
        "target_accesses": [loc(a) for a in (0x9161BDFC, 0x9161BE10, 0x9161BE28)],
        "target_commands": [arm_jump(data, a, 0x9161F3BC) for a in
                            (0x9161BE08, 0x9161BE20, 0x9161BE30, 0x9161BE40, 0x9161BE50, 0x9161E510)],
        "append_store": loc(0x9164F424),
        "submit_tail": [arm_jump(data, source, target) for source, target in
                        ((0x9161E4EC, 0x91618F90), (0x91618FB4, 0x9164F74C),
                         (0x91618FCC, 0x9164F6D0), (0x91618FDC, 0x9164F6D0))],
    }


def store_packet(selector, value):
    return (0x48000001 | selector << 12, value)


def execute(data, state, ring, pair, pre_index, *, clean_targets=False, busy=False,
            aperture=MMIO, command_memory=GPU_RAM):
    original = ((0x9163DFF0, 0x9163E0B8), (0x916487F0, 0x91648818), (0x91656B0C, 0x91656B18),
                (0x9165A97C, 0x9165A99C), (0x916236B0, 0x916236D8),
                (0x9161E464, 0x9161E4F0), (0x9161E4F0, 0x9161E538),
                (0x9161BDC4, 0x9161BED0), (0x9161F3A4, 0x9161F3EC), (0x9161F48C, 0x9161F4BC),
                (0x9161F61C, 0x9161F648), (0x9164F41C, 0x9164F42C),
                (0x91618F90, 0x91618FE0), (0x9164F74C, 0x9164F764),
                (0x9164F7A8, 0x9164F7D8), (0x9164F6D0, 0x9164F6EC))
    slots = (0x9164906C, 0x91656B18, 0x9163E248, 0x9165AB68, 0x91623E2C, 0x9161DD98,
             0x9161C8B4, 0x9161F648, 0x9161F650, 0x9161F270, 0x9164F6C4,
             0x91619328, 0x9164F764, 0x9164F8F8, 0x9164F728)
    mem, windows = setup(data, original, slots)
    div_lo, div_hi = 0x915C4AFC, 0x915C4C70
    div_runtime = rt(DIV_RAW)+div_lo-DIV_KERNEL
    mem.map(div_runtime, read(data, div_lo, div_hi-div_lo), "x")
    windows += ((div_runtime, div_runtime+div_hi-div_lo),)
    assert_equal(rom(div_runtime), div_lo, "division executes actual kernel-copy bytes")
    gpu_state = bytearray(state[GPU])
    gpu_state[124:140] = ring
    flags, = struct.unpack_from("<I", gpu_state, 104)
    assert_equal(flags & 1, 1, "stock bind marks base buffer commands pending")
    if clean_targets:
        struct.pack_into("<I", gpu_state, 104, flags & ~1)
    mem.map(GPU, gpu_state, "rw")
    for addr in (FRONT, BACK, BLOCK, SURFACE, VG, VG_CTX+1108, CTX):
        mem.map(addr, state[addr], "rw" if addr in (BLOCK, SURFACE) else "r")
    mem.map(RING_PTR, struct.pack("<I", command_memory), "r")
    mem.map(RING_PTR-4, struct.pack("<I", aperture), "r")
    mem.map(IRQ_MASK, bytes(4), "r" if busy else "rw")
    mem.map(aperture+0x20, struct.pack("<I", 2 if busy else 0), "r")
    mem.map(aperture+0x0C, b"\xCC"*8, "r" if busy else "rw")
    mem.map(aperture+0x50, b"\xCC"*8, "r" if busy else "rw")
    mem.map(EGL_API, struct.pack("<I", VG_API), "r")
    mem.map(SWAP_VG, reset_word(data, SWAP_VG), "r")
    mem.map(0x10142410, bytes(4), "rw")
    offset, capacity, count, _ = struct.unpack("<4I", ring)
    assert_equal(count, 0, "stock ring starts empty")
    assert_equal(capacity, 2048, "stock allocated command space")
    mem.map(command_memory+offset, b"\xCC"*128, "rw")
    regs = registers(thumb=False)
    regs[1] = 0x3084
    regs[4:8] = [SURFACE, SURFACE, VG_API-1, CTX]
    try:
        cpu, _, trace = run_cpu(mem, regs, rt(ENTRY), rt(STOP), windows, limit=LIMIT, thumb=False)
    except ProbeFault as exc:
        poll = (h(rt(0x9164F754)), h(rt(0x9164F758)), h(rt(0x9164F75C)))
        if not busy or "instruction/time cap reached" not in str(exc) or not any(p in str(exc) for p in poll):
            raise
        return {"result": "busy device does not issue register writes",
                "poll_site": loc(0x9164F754), "stopped_in_poll": True}
    if busy:
        raise ProbeFault("busy device permitted submission")
    count, = struct.unpack("<I", cpu.mem_read(GPU+132, 4))
    cmd = bytes(cpu.mem_read(command_memory+offset, 128))
    new_index = 1-pre_index
    pitch, fmt = struct.unpack_from("<2I", gpu_state, 60)
    packed_pitch = ((pitch*8//fmt)<<16) | struct.unpack_from("<I", gpu_state, 48)[0]
    sequence = [(792, 1), (pre_index, pair[pre_index]), (new_index, pair[new_index]),
                (8, packed_pitch), (9, packed_pitch), (914, 2), (816, 3), (192, 0)]
    expected = [] if clean_targets else [word for i, v in sequence for word in store_packet(i, v)]
    select_words = (0x46041001, 0, *store_packet(33, 1 if pre_index == 0 else 65536),
                    0x46041001, 0, *store_packet(34, 1))
    expected += select_words
    assert_equal(count, len(expected), "precise original number of command words")
    assert_equal(list(struct.unpack_from(f"<{count}I", cmd)), expected, "original target, pitch and swap packet")
    assert_equal(cmd[count*4:], b"\xCC"*(128-count*4), "no writes beyond command data")
    idx = struct.unpack("<I", cpu.mem_read(SURFACE+84, 4))[0]
    target = struct.unpack("<I", cpu.mem_read(TARGET_WORD, 4))[0]
    assert_equal(idx, new_index, "stock EGL surface flip")
    assert_equal(target, pair[idx], "same original A32 swap updates target once")
    assert_equal(struct.unpack("<I", cpu.mem_read(GPU+104, 4))[0] & 1, 0, "flush clears queued address flag")
    irq_regs = struct.unpack("<2I", cpu.mem_read(aperture+0x0C, 8))
    assert_equal(irq_regs, (0x1000000, 0x1000000), "stock command IRQ mask and clear registers")
    submission = struct.unpack("<2I", cpu.mem_read(aperture+0x50, 8))
    assert_equal(submission, (offset, count-1), "stock hardware ABI submitted exact command range")
    out = query(data, "side-88" if idx else "side-92", fields=pair)
    assert_equal(out["output"], h(pair[pre_index]), "query ABI returns previous target for publication")
    return {"instructions": len(trace), "pre_index": pre_index, "new_index": idx,
            "native_pitch": pitch, "commands": [h(v) for v in expected],
            "base_and_pitch_emitted": not clean_targets, "active_target": h(target), "source_query": out["output"],
            "synthetic_registers": {"0x0C": h(irq_regs[0]), "0x10": h(irq_regs[1]),
                                    "0x50": h(submission[0]), "0x54": submission[1]},
            "stop_before": h(STOP)}


def verify(data, *, aperture=MMIO):
    exact_image(data)
    anchors = stock(data)
    state, sizes, _ = plan_pool(data)
    pool, _ = addresses(data, state, sizes)
    pair, _ = select_pair(data, pool, 0)
    attrs, _ = serialize(data, pair)
    pair, _ = surface(data, attrs)
    (width, height, bpp), _ = stock_config(data)
    desc, _ = native(data, width, height, bpp, pair)
    _, ring, info = allocate(data)
    targets = [bind(data, desc, bpp, pair, i, command_state=True)[0] for i in (0, 1)]
    return {"image": {"size": SIZE, "sha256": SHA256}, "stock": anchors,
            "ring_capacity": info["words_per_slot"],
            "flips": [execute(data, state, ring, pair, i, aperture=aperture) for i, state in enumerate(targets)],
            "negative_clean_targets": execute(data, targets[0], ring, pair, 0, clean_targets=True, aperture=aperture),
            "negative_busy": execute(data, targets[0], ring, pair, 0, busy=True, aperture=aperture),
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Warm no-depth/stencil stock CPU spans and explicit ready status/write sinks. "
                      "Stops before completion wait; no command interpretation, GPU pixels, or physical accesses."}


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
