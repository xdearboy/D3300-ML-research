#!/usr/bin/env python3
"""Verify the stock ordinary-INFO GPU-layer owner and source accessor."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc, rtti
from d3300_info_table_evidence import SIZE, SHA256, adjust_offset, assert_equal, h, read, thumb_blx_imm, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_lcd_dispatch import (
    DEVICES, GUI_REGISTRY, LCD, LCD_VTABLE, OK, RET, SP, arm_jump, make, tbb, thumb_jump,
)

LIMIT, CFG, LAYER, GPU = 512, 0x20002000, 0x20005000, 0x20004080
SURFACE, QUERY_OUT = 0x20006000, 0x20007000
GPU_VT, LAYER_VT = 0x91532AD4, 0x91515DD8
ATTR, GPU_STATUS = 0x3110, 0x10142410
# Opaque host-fixture values; no backing bytes mapped or claimed pixels.
FIELD_88, FIELD_92 = 0x20008000, 0x20009000


def static(data: bytes) -> dict:
    assert_equal(read(data, 0x901FAEF6, 4).hex(), "00220121", "INFO creates mode 1 on display index 0")
    assert_equal(read(data, 0x9026780C, 12).hex(), "032201214369284698476060", "LCD layer 1/type 3 creator")
    assert_equal(read(data, 0x902D455A, 2).hex(), "ec61", "store allocated layer in indexed slot")
    assert_equal(read(data, 0x902E4B2C, 6).hex(), "7d723e72bc72", "layer stores device, index, area type")
    assert_equal(read(data, 0x902E4B40, 8).hex(), "0b68214698473863", "layer installs manager at +48")
    adjust_offset(data, 0x9004043A, 0x90040448, 0x91540454)
    adjust_offset(data, 0x900F8ED4, 0x900F9068, GPU_VT)
    adjust_offset(data, 0x902E4A9E, 0x902E4E90, LAYER_VT)
    assert_equal(read(data, 0x90154210, 2).hex(), "8260", "GPU source descriptor initially null")
    assert_equal(read(data, 0x9015464C, 6).hex(), "00990220a160", "real GPU source word published")
    assert_equal(read(data, 0x90154678, 4).hex(), "08307047", "typed GPU getter returns base+8")
    assert_equal(read(data, 0x902E4A90, 12).hex(), "21f00401e162206104f10800", "layer source and invalidation")
    assert_equal(read(data, 0x9029E98C, 4).hex(), "43f21012", "query attribute 0x3110")
    assert_equal(thumb_blx_imm(data, 0x9029E990), 0x90225C50, "graphics query uses stock interworking function")
    assert_equal(u32(data, 0x90225C50), 0xE51FF004, "A32 graphics veneer")
    assert_equal(u32(data, 0x90225C54), rt(0x916484E0), "A32 query entry after verified copy")
    assert_equal(read(data, 0x9029EAD4, 15), b"DrawBuffer.cpp\0", "graphics function source label")
    assert_equal(read(data, 0x9147FB6B, 15), b"DrawBufferSwap\0", "exact stock log label")
    assert_equal(read(data, 0x901FAFE8, 2).hex(), "0021", "ordinary INFO chooses GUI index 0")
    assert_equal(read(data, 0x900EEAA8, 4).hex(), "8df80410", "GUI index stored in copied config")
    assert_equal(read(data, 0x9012F9E4, 4).hex(), "c0e90623", "GUI parameter copied into parent +44..51")
    adjust_offset(data, 0x900EEBC2, 0x900EED2C, 0x00063402)
    adjust_offset(data, 0x900EEBC6, 0x900EED30, 0x60000034)
    assert_equal((0x00063402+u32(data, 0x900EE6E0))&0xFFFFFFFF, 2, "GUI setup command TBB index")
    assert_equal(u32(data, 0x9154AE8C), 0x900EFA4B, "view +4 secondary interface slot +16")
    assert_equal(read(data, 0x900EF8EC, 12).hex(), "94f84c0001a98df810002068",
                 "mode is copied to child config data")
    assert_equal(read(data, 0x9012EC10, 6).hex(), "c968c0e90231", "child copies mode into +256")
    assert_equal(read(data, 0x9012B118, 2).hex(), "6766", "original parent layer field")
    assert_equal(read(data, 0x9012B330, 8).hex(), "606e4b4642460090", "child inherits parent layer field")
    return {
        "setup": [thumb_jump(data, 0x901FAEFA, 0x902677DC),
                  thumb_jump(data, 0x902677E8, 0x90267626)],
        "lcd": rtti(data, LCD_VTABLE, "CDPCNLCDCtrl", {20: 0x902D4532}),
        "layer": rtti(data, LAYER_VT, "CDPCNLayer", {}),
        "factory": rtti(data, 0x91540454, "CDPCNDrawAreaManagerCreater", {0: 0x90040404}),
        "creation": [thumb_jump(data, 0x902D4542, 0x902E4ADA),
                     thumb_jump(data, 0x90040436, 0x9028F2C2),
                     thumb_jump(data, 0x9004042A, 0x900F8EE6),
                     thumb_jump(data, 0x900F8F2C, 0x900F8ED4)],
        "gpu": rtti(data, GPU_VT, "CDPCNGPUDrawAreaManager", {24: 0x900F8FE6, 44: 0x900F900A}),
        "writer": [thumb_jump(data, 0x900F8FE8, 0x901545F4),
                   thumb_jump(data, 0x90154642, 0x9029E940),
                   {"query": loc(0x9029E990), "entry": loc(0x916484E0), "attribute": h(ATTR)},
                   arm_jump(data, 0x91648648, 0x9164AD74), {"store": loc(0x90154650)}],
        "getter": [thumb_jump(data, 0x900F900C, 0x90154678),
                   {"propagate": loc(0x902E4A96), "returns_layer_record": loc(0x902E4A98)}],
        "ordinary_view_configuration": {
            "construct": thumb_jump(data, 0x901FAFF8, 0x9025B750),
            "constructor_mode": loc(0x9025B76C),
            "class": rtti(data, 0x9154ADC8, "CGUICView", {0x34: 0x900EEAE6, 0x74: 0x900EF88E}),
            "setup_dispatch": tbb(data, 0x900EE322, 2, 0x900EE48C),
            "setup_thunk": thumb_jump(data, 0x900EFA4C, 0x900EF88E),
            "mode_to_child": thumb_jump(data, 0x900EFA20, 0x9012EC02),
            "layer_to_parent": thumb_jump(data, 0x900EF9F6, 0x9012B1DC),
            "layer_to_child": thumb_jump(data, 0x9012B33C, 0x9012B0E4),
        },
    }


def registers(*args: int, thumb: bool = True) -> list[int]:
    regs = [0]*15
    regs[:len(args)], regs[13:15] = args, [SP, RET | int(thumb)]
    return regs


def owner(data: bytes) -> dict:
    windows = ((0x902677DC, 0x90267816), (0x90267626, 0x90267640), (0x9012EB08, 0x9012EB1A),
               (0x900F4538, 0x900F4564), (0x900F4640, 0x900F4648))
    mem = make(data, windows, ((0x900F4648, 8), (LCD_VTABLE+20, 4)))
    mem.map(CFG, bytes(60), "r")
    mem.map(0x10128718, struct.pack("<I", 1), "r")
    mem.map(GUI_REGISTRY, struct.pack("<II", 4, DEVICES), "r")
    mem.map(DEVICES, struct.pack("<4I", LCD, 0, 0, 0), "r")
    mem.map(LCD, struct.pack("<I", LCD_VTABLE), "r")
    cpu, arm, trace = run_cpu(mem, registers(CFG, 1, 0), windows[0][0], 0x902D4532, windows, limit=LIMIT)
    vals = [cpu.reg_read(reg) for reg in (arm.UC_ARM_REG_R0, arm.UC_ARM_REG_R1, arm.UC_ARM_REG_R2)]
    assert_equal(vals, [LCD, 1, 3], "stock setup selected LCD layer 1, GPU type 3")
    return {"instructions": len(trace), "layer": vals[1], "area_type": vals[2], "stopped_before": h(0x902D4532)}


def mode(data: bytes) -> dict:
    windows = ((0x9025B750, 0x9025B794), (0x90129504, 0x9012950A))
    mem = make(data, windows, ((0x9012952C, 4),))
    mem.map(CFG, bytes(96), "rw")
    cpu, _, trace = run_cpu(mem, registers(CFG), windows[0][0], RET, windows, limit=LIMIT)
    cfg = bytes(cpu.mem_read(CFG, 96))
    assert_equal(cfg[56], 4, "ordinary INFO configuration starts in mode 4")
    send = ((0x900EEB8A, 0x900EEB94),)
    mem = make(data, send)
    mem.map(CFG, cfg, "r")
    mem.map(LAYER, bytes(116), "rw")
    regs = registers()
    regs[6:8] = CFG, LAYER
    cpu, _, span = run_cpu(mem, regs, send[0][0], send[0][1], send, limit=LIMIT)
    assert_equal(cpu.mem_read(LAYER+76, 1)[0], 4, "actual GUI packet preserves mode 4")
    return {"mode": 4, "constructor_instructions": len(trace), "packet_copy_instructions": len(span)}


def constructor(data: bytes) -> tuple[bytes, int]:
    windows = ((0x900F8ED4, 0x900F8EE6), (0x901541F8, 0x90154236))
    mem = make(data, windows, ((0x900F9068, 4),))
    mem.map(GPU, bytes(96), "rw")
    mem.map(LAYER, bytes(56), "r")
    cpu, _, trace = run_cpu(mem, registers(GPU, LAYER+8), windows[0][0], RET, windows, limit=LIMIT)
    obj = bytes(cpu.mem_read(GPU, 96))
    assert_equal(struct.unpack_from("<4I", obj), (GPU_VT, 0xFFFFFFFF, 0, 0), "real owner constructor")
    assert_equal(struct.unpack_from("<I", obj, 44)[0], LAYER+8, "GPU owner holds managed layer config")
    return obj, len(trace)


def query(data: bytes, choice: str, attribute: int = ATTR, fields=(FIELD_88, FIELD_92)) -> dict:
    original = ((0x9164AD74, 0x9164AF68), (0x91656B0C, 0x91656B18))
    windows = tuple((rt(lo), rt(hi)) for lo, hi in original)
    mem = make(data, ())
    for lo, hi in original:
        mem.map(rt(lo), read(data, lo, hi-lo), "x")
    mem.map(rt(0x91656B18), read(data, 0x91656B18, 4), "r")
    mem.map(GPU_STATUS, bytes(4), "rw")
    desc = bytearray(112)
    struct.pack_into("<3I", desc, 84, int(choice == "side-88"), *fields)
    mem.map(SURFACE, desc, "r")
    mem.map(QUERY_OUT, struct.pack("<I", 0xFFFFFFFF), "rw")
    cpu, arm, trace = run_cpu(mem, registers(0, SURFACE, attribute, QUERY_OUT, thumb=False),
                              windows[0][0], RET, windows, limit=LIMIT, thumb=False)
    output, status = (struct.unpack("<I", cpu.mem_read(addr, 4))[0] for addr in (QUERY_OUT, GPU_STATUS))
    value = fields[0 if choice == "side-88" else 1]
    expected = (value, 0x3000, 1) if attribute == ATTR else (0xFFFFFFFF, 0x3004, 0)
    assert_equal((output, status, cpu.reg_read(arm.UC_ARM_REG_R0)), expected, "stock surface selector")
    return {"choice": choice, "attribute": h(attribute), "output": h(output), "status": h(status),
            "instructions": len(trace)}


def write_gpu(data: bytes, obj: bytes, queried_value: int) -> tuple[bytes, int]:
    # Begin immediately after the embedded DrawBufferSwap call.
    # Input is the output of the separately executed original A32 selector.
    windows = ((0x9015464C, 0x90154660), (0x90154674, 0x90154678))
    stack = bytearray(4096)
    struct.pack_into("<I", stack, SP-0x20001000, queried_value)
    mem = make(data, windows, stack=stack)
    mem.map(GPU, obj, "rw")
    regs = registers()
    regs[4:7] = GPU+4, OK, OK
    cpu, _, trace = run_cpu(mem, regs, windows[0][0], 0x90154626, windows, limit=LIMIT)
    result = bytes(cpu.mem_read(GPU, len(obj)))
    assert_equal(struct.unpack_from("<I", result, 12)[0], queried_value, "stock GPU field records original query output")
    assert_equal(result[40], 2, "stock GPU phase advanced")
    return result, len(trace)


def accessor(data: bytes, obj: bytes, *, configured: bool) -> dict:
    windows = ((0x902E4A7C, 0x902E4A9E), (0x900F900A, 0x900F9010), (0x90154678, 0x9015467C))
    mem = make(data, windows, ((GPU_VT+44, 4),))
    layer = bytearray(56)
    struct.pack_into("<I", layer, 0, LAYER_VT)
    layer[8:11] = b"\1\0\3"
    struct.pack_into("<2I", layer, 44, 0x1C, GPU)
    mem.map(LAYER, layer, "rw")
    mem.map(GPU, obj, "r")
    cpu, arm, trace = run_cpu(mem, registers(LAYER), windows[0][0], RET, windows, limit=LIMIT)
    ptr = struct.unpack("<I", cpu.mem_read(LAYER+16, 4))[0]
    flags = struct.unpack("<I", cpu.mem_read(LAYER+44, 4))[0]
    assert_equal((ptr, flags), (GPU+12, 0x1C if configured else 0x18), "source validity gates pending update")
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), LAYER+8, "stock layer record address")
    return {"context": h(ptr), "source_word": h(struct.unpack_from("<I", obj, 12)[0]),
            "pending_flags": h(flags), "instructions": len(trace)}


def verify(data: bytes) -> dict:
    exact_image(data)
    static_map = static(data)
    obj, steps = constructor(data)
    queries = [query(data, "side-88"), query(data, "side-92")]
    src, write_steps = write_gpu(data, obj, int(queries[1]["output"], 16))
    return {"image": {"size": SIZE, "sha256": SHA256}, "stock_map": static_map,
            "owner": owner(data), "mode": mode(data), "gpu_constructor_steps": steps, "query_cases": queries,
            "source_write_steps": write_steps, "valid_source": accessor(data, src, configured=True),
            "controls": {"empty_source": accessor(data, obj, configured=False),
                         "wrong_attribute": query(data, "side-88", 0x3113)},
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Stock source words follow a seeded GPU-surface ABI. No GPU producer executed; "
                      "opaque host values are not rendered pixels, scanout, or actual cold boot."}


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
