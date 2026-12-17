#!/usr/bin/env python3
"""Run the stock INFO graphics-pool metadata path without touching pixel memory."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, adjust_offset, assert_equal, h, read, thumb_blx_imm, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_gpu_source import query, registers
from d3300_unicorn_info_lcd_dispatch import RET, SP, arm_jump, make, thumb_jump

LIMIT, SHAPES, POOL_BASE, POOL_STATE = 512, 0x9145D368, 0x2E82AC00, 0x1013D894
SIZES, OUT, NATIVE, ATTRS, SURFACE = 0x104A09F8, 0x20003000, 0x20004000, 0x20005000, 0x20006000


def static(data: bytes) -> dict:
    adjust_offset(data, 0x901692E2, 0x90169328, SHAPES)
    adjust_offset(data, 0x901692FA, 0x9016932C, POOL_BASE)
    assert_equal(read(data, 0x901692E6, 4).hex(), "06253022", "pool shape count and input size")
    assert_equal(read(data, 0x90154432, 12).hex(), "cdf80c90cdf810908df80890", "ordinary source uses type-zero list")
    assert_equal(read(data, 0x90154444, 8).hex(), "a06a407830b10128", "choose pair by graphics device")
    assert_equal(read(data, 0x90154458, 12).hex(), "0221384614f055ff03210390", "device 0 uses pool entries 2 and 3")
    assert_equal(read(data, 0x9016930A, 8).hex(), "00eb810080687047", "pool entry getter")
    assert_equal(thumb_blx_imm(data, 0x9029E7DA), 0x90225A9C, "actual graphics-surface creation veneer")
    assert_equal((u32(data, 0x90225A9C), u32(data, 0x90225AA0)),
                 (0xE51FF004, rt(0x91647C04)), "A32 relocation and dispatch")
    assert_equal(read(data, 0x91649474, 4).hex(), "fc01c5e1", "surface initializes default attribute at +56")
    assert_equal(read(data, 0x916496E0, 4).hex(), "580084e5", "surface slot +88 store")
    assert_equal(read(data, 0x91649748, 4).hex(), "5c0084e5", "surface slot +92 store")
    return {
        "pool_init": [thumb_jump(data, 0x901692F6, 0x9029EA3C),
                      thumb_jump(data, 0x90169302, 0x9029EB28)],
        "pool_layout": loc(SHAPES), "base_literal": loc(0x9016932C), "base_value": h(POOL_BASE),
        "create": [thumb_jump(data, 0x90154482, 0x9029E720),
                   thumb_jump(data, 0x9029E7CA, 0x9029EBAE),
                   arm_jump(data, 0x91647D70, 0x916493F8)],
        "attribute_parse": [loc(0x91649560), loc(0x916494C8)],
        "field_writers": [loc(0x916496E0), loc(0x91649748)],
        "unexecuted_platform_call": loc(0x9029EB80),
    }


def oracle(shapes) -> tuple:
    def align(n, unit):
        return (n+unit-1)//unit*unit
    sizes = [align(width, 8)*height*4 for width, height in shapes]
    height = max(height for _, height in shapes)
    extra = [2*align(height*512, 32), 2*align(height*4, 256), 2*align(height*8, 256), 512]
    pool = [POOL_BASE+sum(extra)+sum(sizes[:i]) for i in range(len(shapes))]
    return sizes, extra, pool


def plan_pool(data: bytes) -> tuple[bytes, bytes, dict]:
    windows = ((0x9029EA52, 0x9029EAC6), (0x9029EAEC, 0x9029EB28))
    mem = make(data, windows, ((0x9029EAC8, 4), (0x9029EAE8, 4), (SHAPES, 48)))
    mem.map(POOL_STATE, bytes(36), "rw")
    mem.map(OUT, bytes(4), "rw")
    mem.map(SIZES, bytes(80), "rw")
    regs = registers()
    regs[4:9] = [0, SHAPES, 6, 0, OUT]
    cpu, _, trace = run_cpu(mem, regs, windows[0][0], 0x9029EB26, windows, limit=LIMIT)
    state, sizes = (bytes(cpu.mem_read(addr, n)) for addr, n in ((POOL_STATE, 36), (SIZES, 80)))
    shapes = tuple(struct.iter_unpack("<2I", read(data, SHAPES, 48)))
    lens, extra, pool = oracle(shapes)
    total = struct.unpack("<I", cpu.mem_read(OUT, 4))[0]
    assert_equal(struct.unpack_from("<5I", state, 16), (6, *extra), "stock pool planner overhead")
    assert_equal(list(struct.unpack_from("<6I", sizes)), lens, "stock pool frame sizes")
    assert_equal(total, sum(extra)+sum(lens), "stock overall planned space")
    return state, sizes, {"instructions": len(trace), "allocated_shapes": [list(s) for s in shapes], "bytes": lens,
                          "overhead": extra, "total": total, "expected_entries": [h(x) for x in pool]}


def addresses(data: bytes, state: bytes, sizes: bytes, *, count=6) -> tuple[list[int], dict]:
    windows = ((0x9029EB28, 0x9029EB80), (0x9029EB84, 0x9029EBAE))
    rom = ((0x9029EC04, 8),)
    mem = make(data, windows, rom)
    mem.map(POOL_STATE, state, "rw")
    regs = registers(POOL_BASE, count, OUT)
    if count != 6:
        cpu, arm, trace = run_cpu(mem, regs, windows[0][0], RET, windows, limit=LIMIT)
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 0xFFFFFFFF, "mismatched pool count is not accepted")
        assert_equal(struct.unpack("<I", cpu.mem_read(POOL_STATE+16, 4))[0], 0, "mismatch clears pool count")
        return [], {"mismatch_instructions": len(trace)}
    cpu, arm, pre = run_cpu(mem, regs, windows[0][0], 0x9029EB80, windows, limit=LIMIT)
    regs = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(13)]
    regs += [cpu.reg_read(arm.UC_ARM_REG_SP), cpu.reg_read(arm.UC_ARM_REG_LR)]
    stack = bytes(cpu.mem_read(0x20001000, 4096))
    # The omitted platform call's return/volatile registers are deliberately
    # unusable. The stock address writer uses only the earlier preserved state.
    for i in (0, 1, 2, 3, 12):
        regs[i] = 0xA0000000+i
    mem = make(data, windows, rom, stack)
    mem.map(POOL_STATE, state, "r")
    mem.map(SIZES, sizes, "r")
    mem.map(OUT, bytes(24), "rw")
    cpu, arm, post = run_cpu(mem, regs, 0x9029EB84, RET, windows, limit=LIMIT)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_SP), SP, "stock planner restores stack")
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 0, "stock address writer returns zero")
    return list(struct.unpack("<6I", cpu.mem_read(OUT, 24))), {"pre_platform": len(pre), "post_platform": len(post)}


def select_pair(data: bytes, pool: list[int], device: int) -> tuple[tuple[int, int], int]:
    windows = ((0x90154444, 0x9015447A), (0x9016930A, 0x90169312))
    owner, descriptor, device_data = 0x20002000, 0x20002100, 0x20002300
    mem = make(data, windows)
    context = bytearray(44)
    struct.pack_into("<I", context, 40, device_data)
    mem.map(descriptor, context, "r")
    mem.map(device_data, bytes([1, device]), "r")
    mem.map(owner, struct.pack("<8I", 0, 0, *pool), "r")
    regs = registers()
    regs[4], regs[7] = descriptor, owner
    cpu, _, trace = run_cpu(mem, regs, windows[0][0], windows[0][1], windows, limit=LIMIT)
    values = struct.unpack("<2I", cpu.mem_read(SP+12, 8))
    assert_equal(values, tuple(pool[2:4] if device == 0 else pool[:2]), "stock GPU selects the device pair")
    return values, len(trace)


def serialize(data: bytes, values: tuple[int, int]) -> tuple[bytes, int]:
    windows = ((0x9029EBAE, 0x9029EC02),)
    mem = make(data, windows)
    mem.map(NATIVE, struct.pack("<3I", 0, *values), "r")
    mem.map(ATTRS, bytes(24), "rw")
    cpu, _, trace = run_cpu(mem, registers(NATIVE, ATTRS), windows[0][0], RET, windows, limit=LIMIT)
    attrs = bytes(cpu.mem_read(ATTRS, 24))
    assert_equal(struct.unpack("<6I", attrs), (0x3100, values[0], 0x3101, values[1], 0x3038, 0x3038),
                 "attribute list carries both computed pool addresses")
    return attrs, len(trace)


def surface(data: bytes, attrs: bytes) -> tuple[tuple[int, int], dict]:
    original = ((0x916494B8, 0x916495C0), (0x91649694, 0x91649750))
    windows = tuple((rt(lo), rt(hi)) for lo, hi in original)

    def mapped(stack=None, obj=None):
        mem = make(data, (), stack=stack)
        for lo, hi in original:
            mem.map(rt(lo), read(data, lo, hi-lo), "x")
        if obj is None:
            obj = bytearray(164)
            struct.pack_into("<I", obj, 56, 0x3084)  # stock constructor's default
        mem.map(SURFACE, obj, "rw")
        mem.map(ATTRS, attrs, "r")
        # The mandatory literal for this instruction range is not the pointed-to platform callback:
        mem.map(rt(0x9164A508), read(data, 0x9164A508, 4), "r")
        return mem

    regs = registers(0, 1, thumb=False)
    regs[4:6], regs[6], regs[9] = [SURFACE, SURFACE+24], 0xFFFFFFFF, ATTRS
    cpu, _, parsed = run_cpu(mapped(), regs, rt(0x916495AC), rt(0x916495C0), windows, limit=LIMIT, thumb=False)
    stack = bytes(cpu.mem_read(0x20001000, 4096))
    obj = bytes(cpu.mem_read(SURFACE, 164))
    installed = struct.unpack_from("<2I", obj, 144)
    assert_equal(installed, (1, 1), "both preconfigured buffers skip generic allocation")
    regs[1] = installed[0]
    cpu, _, stored = run_cpu(mapped(stack, obj), regs, rt(0x91649694), rt(0x91649750),
                              windows, limit=LIMIT, thumb=False)
    values = struct.unpack("<2I", cpu.mem_read(SURFACE+88, 8))
    expected = (struct.unpack_from("<I", attrs, 4)[0], struct.unpack_from("<I", attrs, 12)[0])
    assert_equal(values, expected, "original surface stores the computed source pair")
    return values, {"attribute_parser": len(parsed), "primary_and_secondary_writes": len(stored)}


def verify(data: bytes) -> dict:
    exact_image(data)
    mapping = static(data)
    state, sizes, plan = plan_pool(data)
    pool, addr = addresses(data, state, sizes)
    control = addresses(data, state, sizes, count=5)[1]
    assert_equal([h(x) for x in pool], plan["expected_entries"], "independent expected pool addresses")
    pair, select_steps = select_pair(data, pool, 0)
    other, other_steps = select_pair(data, pool, 2)
    control["different_device"] = {"instructions": other_steps, "pair": [h(x) for x in other]}
    attrs, serialize_steps = serialize(data, pair)
    fields, surface_steps = surface(data, attrs)
    return {"image": {"size": SIZE, "sha256": SHA256}, "stock_map": mapping, "pool": plan,
            "address_writers": addr, "info_pair": [h(v) for v in fields], "pair_select_steps": select_steps,
            "serializer_steps": serialize_steps,
            "surface_steps": surface_steps, "query_outputs": [query(data, key, fields=fields)
                                                               for key in ("side-88", "side-92")],
            "negative_controls": control, "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "ROM-derived address metadata only. No backing range is mapped, read, or written. "
                      "The platform display call and actual GPU draw are not modeled."}


def main() -> None:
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
