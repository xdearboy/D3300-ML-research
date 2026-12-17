#!/usr/bin/env python3
"""Verify the stock conditional GUI-to-LCD command, not framebuffer scanout."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc, rtti, signed, thumb_branch
from d3300_info_table_evidence import SIZE, SHA256, adjust_offset, assert_equal, h, read, u32
from d3300_thumb_caption_probe import Memory, ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu

LIMIT, RET, SP = 512, 0x20018000, 0x20001E00
CONTEXT, LCD, MESSAGE = 0x20002000, 0x20004000, 0x20007000
MANAGER, GUI_CALLBACK = 0x10383580, 0x10385150
GUI_REGISTRY, DEVICES, TASK = 0x103C9274, 0x103DCAC0, 0x103F5A4C
CMD, PORT_TYPE = 0x20062A09, 0x6000002A
LCD_VTABLE, OK = 0x91516A40, 0xF0000000
SENDER, PACK, POST = 0x902D4368, 0x902D439C, 0x902D43E0
RECEIVER, LAYERS = 0x9028F948, 0x902D442C


def arm_jump(data: bytes, address: int, destination: int) -> dict:
    word = u32(data, address)
    assert_equal(((word >> 24) & 15) in (0xA, 0xB), True, "A32 branch class")
    assert_equal(address+8+signed((word & 0xFFFFFF) << 2, 26), destination, "A32 branch")
    return {"call": loc(address), "target": loc(destination)}


def thumb_jump(data: bytes, address: int, destination: int) -> dict:
    assert_equal(thumb_branch(data, address), destination, "Thumb branch")
    return {"call": loc(address), "target": loc(destination)}


def tbb(data: bytes, instruction: int, index: int, target: int) -> dict:
    op, slot = read(data, instruction, 4), instruction+4+index
    assert_equal(op[:2], b"\xdf\xe8", "stock PC-relative TBB")
    assert_equal(instruction+4+2*read(data, slot, 1)[0], target, "stock TBB target")
    return {"branch": loc(instruction), "index": index, "slot": loc(slot), "target": loc(target)}


def static(data: bytes) -> dict:
    assert_equal(u32(data, 0x91618D68), 0xE51FF004, "interworking veneer")
    assert_equal(u32(data, 0x91618D6C), 0x9028E45D, "stock Thumb callback wrapper")
    assert_equal(read(data, 0x9012A482, 8).hex(), "aff2070342f8243f", "install actual +36 callback")
    assert_equal(read(data, 0x9012A2DC, 6).hex(), "716812699047", "device +0x10 takes manager +4")
    adjust_offset(data, 0x902D4418, 0x902D4730, CMD+3)
    assert_equal(u32(data, 0x902D472C), (-0x20062A07)&0xFFFFFFFF, "sender command translation")
    assert_equal(u32(data, 0x9028FA50), (-0x20062A07)&0xFFFFFFFF, "matched consumer translation")
    assert_equal(u32(data, 0x902D4728), PORT_TYPE, "sender DPCN service")
    assert_equal(read(data, 0x9028F9A6, 8).hex(), "a0f1c0412a3934d1", "receiver DPCN service filter")
    adjust_offset(data, 0x900F45AA, 0x900F4654, 0x91431C77)
    assert_equal(read(data, 0x91431C77, 9), b"DPCNMAIN\0", "stock DPCN service name")
    assert_equal(read(data, 0x9028F750, 8).hex(), "896ebde870400847", "receiver tail calls slot +0x68")
    assert_equal(read(data, 0x902D446E, 10).hex(), "2bd1c6b9daf81c0010f0", "layer branch has status and zero-state guards")
    return {
        "composition": [arm_jump(data, 0x9165E820, 0x916366FC),
                        arm_jump(data, 0x9163674C, 0x91618D68),
                        thumb_jump(data, 0x9003E932, 0x9012A482),
                        thumb_jump(data, 0x9012A472, 0x9012A2A4)],
        "selected_device": tbb(data, 0x9012A2B6, 0, 0x9012A2D2),
        "controller": rtti(data, LCD_VTABLE, "CDPCNLCDCtrl",
                           {0x10: 0x902D440E, 0x68: LAYERS, 0x6C: 0x902D44D2, 0x7C: 0x902D4604}),
        "sender": [{"device_port_name": loc(0x91431C77), "lookup_literal": loc(0x900F4654)},
                   thumb_jump(data, 0x902D441E, SENDER),
                   tbb(data, 0x902D43B8, 2, 0x902D43C8)],
        "receiver": [tbb(data, 0x9028F9CC, 2, 0x9028F9EA),
                     thumb_jump(data, 0x9028F9EE, 0x9028F73A)],
        "eligible_layer_calls": [thumb_jump(data, 0x902D4486, 0x902D1EDA),
                                 thumb_jump(data, 0x902D1F54, 0x902D1B80),
                                 thumb_jump(data, 0x902D1CF4, 0x9003BE12)],
    }


def make(data: bytes, windows, words=(), stack=None) -> Memory:
    mem = Memory()
    for lo, hi in windows:
        mem.map(lo, read(data, lo, hi-lo), "x")
    for addr, size in words:
        mem.map(addr, read(data, addr, size), "r")
    mem.map(0x20001000, stack if stack is not None else bytes(4096), "rw")
    return mem


def initialize(data: bytes) -> tuple[bytes, int]:
    """Read back the original callback pointer and device context binding."""
    windows = ((0x9012A482, 0x9012A4DC),)
    mem = make(data, windows)
    mem.map(MANAGER, bytes(480), "rw")
    mem.map(GUI_CALLBACK-36, bytes(156), "rw")
    regs = [0]*15
    regs[:3] = [MANAGER, CONTEXT, GUI_CALLBACK-36]
    regs[13:15] = [SP, RET | 1]
    cpu, _, trace = run_cpu(mem, regs, windows[0][0], RET, windows, limit=LIMIT)
    cb = bytes(cpu.mem_read(GUI_CALLBACK, 4))
    assert_equal(struct.unpack("<I", cb)[0], 0x9012A47D, "original callback registered")
    assert_equal(struct.unpack("<I", cpu.mem_read(MANAGER+4, 4))[0], CONTEXT, "callback context recorded")
    return cb, len(trace)


def prepare(data: bytes, callback: bytes, *, index=0) -> dict:
    # Region +88 == 4 avoids pretending the renderer was run. Only the
    # conditional no-secondary-source control transaction is modeled here.
    windows = ((0x9028E45C, 0x9028E482), (0x902BCB56, 0x902BCB6A),
               (0x9012A3B0, 0x9012A3F0), (0x9012A462, 0x9012A482),
               (0x9012A2A4, 0x9012A2BA), (0x9012A2C0, 0x9012A2EC),
               (0x9012EB08, 0x9012EB1A), (0x900F4538, 0x900F4564),
               (0x900F4640, 0x900F4648), (0x902D440E, 0x902D442C),
               (SENDER, 0x902D4378))
    words = ((0x9028E528, 4), (0x9012A518, 8), (0x9012A2BA, 6),
             (0x900F4648, 8), (LCD_VTABLE+16, 4), (0x902D4730, 4))
    mem = make(data, windows, words)
    mem.map(CONTEXT, bytes(256), "r")
    mem.map(GUI_CALLBACK, callback, "r")
    manager = bytearray(480)
    struct.pack_into("<I", manager, 4, CONTEXT)
    manager[index*76+88], manager[index*76+132] = 4, 4
    mem.map(MANAGER, manager, "rw")
    mem.map(0x10128718, struct.pack("<I", 1), "r")
    mem.map(GUI_REGISTRY, struct.pack("<II", 4, DEVICES), "r")
    mem.map(DEVICES, struct.pack("<4I", LCD, 0, 0, 0), "r")
    mem.map(LCD, struct.pack("<5I", LCD_VTABLE, 0, 0, 0, 0), "rw")
    regs = [0]*15
    regs[:2] = [CONTEXT, index]
    regs[13:15] = [SP, RET | 1]
    cpu, arm, trace = run_cpu(mem, regs, windows[0][0], 0x902D4376, windows, limit=LIMIT)
    assert_equal(struct.unpack("<I", cpu.mem_read(LCD+16, 4))[0], CONTEXT, "stock device context")
    vals = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(13)]
    vals += [cpu.reg_read(arm.UC_ARM_REG_SP), cpu.reg_read(arm.UC_ARM_REG_LR)]
    assert_equal((vals[4], vals[6], vals[7], vals[8]), (LCD, 0, CMD, OK), "sender argument state")
    return {"regs": vals, "instructions": len(trace),
            "path": [h(point) for point in (0x9028E45C, 0x9012A47C, 0x9012A3B0, 0x9012A2A4,
                                             0x9012EB08, 0x902D440E, SENDER) if point in trace]}


def pack(data: bytes, prepared: dict) -> tuple[bytes, int]:
    # Model only successful message-buffer allocation at the chunk boundary.
    # The real stock STRD/TBB code writes the complete header and payload.
    regs = prepared["regs"][:]
    stack = bytearray(4096)
    struct.pack_into("<I", stack, regs[13]-0x20001000, MESSAGE)
    windows = ((PACK, 0x902D43BC), (0x902D43C2, POST))
    mem = make(data, windows, ((0x902D43BC, 6), (0x902D4728, 8)), stack)
    mem.map(LCD, struct.pack("<5I", LCD_VTABLE, 0, 0, 0, CONTEXT), "rw")
    mem.map(MESSAGE, bytes(24), "rw")
    cpu, _, trace = run_cpu(mem, regs, PACK, POST, windows, limit=LIMIT)
    payload = bytes(cpu.mem_read(MESSAGE, 24))
    assert_equal(struct.unpack("<6I", payload), (CMD, 0, CONTEXT, PORT_TYPE, 0, 0), "stock command structure")
    assert_equal(struct.unpack("<I", cpu.mem_read(LCD+16, 4))[0], 0, "context transferred out of device")
    assert_equal(0x902D43C8 in trace, True, "stock sender chooses command branch 2")
    return payload, len(trace)


def receive(data: bytes, payload: bytes, *, supported=True) -> dict:
    # No real runner or camera. The host delivers exactly the constructed
    # message and the stock task runs up to its actual LCD layer method.
    windows = ((RECEIVER, 0x9028F9CC), (0x9028F9CC, 0x9028F9D0), (0x9028F9D6, 0x9028FA32),
               (0x9028FA32, 0x9028FA36), (0x9028F73A, 0x9028F758),
               (0x9028F6FC, 0x9028F73A), (0x902D4604, 0x902D4652), (0x902D4502, 0x902D4506))
    words = ((0x9028F9D0, 6), (0x9028FA50, 4), (LCD_VTABLE+0x68, 4), (LCD_VTABLE+0x7C, 4))
    mem = make(data, windows, words)
    mem.map(CONTEXT, bytes(256), "r")
    task = bytearray(168)
    struct.pack_into("<I", task, 20, DEVICES)
    mem.map(TASK, task, "rw")
    dev = bytearray(40)
    struct.pack_into("<I", dev, 0, LCD_VTABLE)
    mem.map(LCD, dev, "r")
    mem.map(DEVICES, struct.pack("<4I", LCD, 0, 0, 0), "r")
    mem.map(MESSAGE, payload, "r")
    regs = [0]*15
    regs[:2], regs[13:15] = [TASK, MESSAGE], [SP, RET | 1]
    cpu, arm, trace = run_cpu(mem, regs, RECEIVER, LAYERS if supported else RET, windows, limit=LIMIT)
    received = struct.unpack("<I", cpu.mem_read(TASK+132, 4))[0]
    assert_equal(received, CONTEXT if supported else 0, "matching context registered by stock task")
    if supported:
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), LCD, "callee receives actual typed LCD object")
        assert_equal(0x9028F9EA in trace, True, "stock receiver chooses command branch 2")
    return {"instructions": len(trace), "context": h(received),
            "stops_before": h(LAYERS if supported else RET), "command_branch_seen": 0x9028F9EA in trace}


def verify(data: bytes) -> dict:
    exact_image(data)
    mapping = static(data)
    callback, init_steps = initialize(data)
    prepared = prepare(data, callback)
    received_msg, pack_steps = pack(data, prepared)
    negative = bytearray(received_msg)
    struct.pack_into("<I", negative, 12, 0)
    controls = {"wrong_service": receive(data, bytes(negative), supported=False)}
    try:
        prepare(data, callback, index=1)
    except ProbeFault as exc:
        if "0x00000000" not in str(exc):
            raise
        controls["other_device_unmapped"] = str(exc)
    else:
        raise ProbeFault("unexpected alternate display control fixture")
    return {"image": {"size": SIZE, "sha256": SHA256}, "stock_map": mapping,
            "callback_install_steps": init_steps,
            "producer": {"instructions": prepared["instructions"], "path": prepared["path"],
                         "stops_before": h(0x902D4376), "packet_assembly_steps": pack_steps,
                         "command": h(CMD), "service": h(PORT_TYPE), "device": 0, "context": h(CONTEXT)},
            "consumer": receive(data, received_msg), "negative_controls": controls,
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Stock callbacks and message ABI, with synthetic warm GUI/device state and one host "
                      "allocation/delivery boundary. Stop before the LCD layer method. The eligible "
                      "lower call chain is static; no observed cold boot, raster, or physical display."}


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
