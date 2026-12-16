#!/usr/bin/env python3
"""Run C1.02 INFO background commands up to a stock graphics API boundary."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, adjust_offset, assert_equal, h, read, thumb_blx_imm, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import COPY, REGISTRY, descriptor, origin, rt
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import RET, arm_jump, make, thumb_jump

GROUP, BUILTIN = 0x16C, 0x100EFF5C
STREAMS, GROUPS, TRIPLETS, EXTRA = 0x9097AF78, 0x909814D0, 0x9097E224, 0x90988870
PHASES = (0x9163D160, 0x9163D18C, 0x9163D1BC)
OBJ, DRAW_LIST, CTX, OUTER, RENDERER = 0x20002000, 0x20004000, 0x20004100, 0x20004200, 0x20005000
COLOR, CACHE, LIMIT = 0x20006000, 0x20006100, 512
FLAGS, API_STATE = 0x1038512C, 0x91623A20
SCRIPT7, SCRIPT13 = 0x91667AF0, 0x91667D24
DIRECT_FILL, EPILOGUE = 0x91600EA4, 0x9160096A


def address(phase, data, group=GROUP):
    phase_group = u32(data, GROUPS+4*group)
    index = u32(data, TRIPLETS+12*phase_group+4*phase)
    at = u32(data, STREAMS+4*index)
    return phase_group, index, at


def script(data: bytes, at: int) -> list[dict]:
    entries = []
    for i in range(16):
        op, arg = struct.unpack("<2I", read(data, at+8*i, 8))
        if op == 1:
            return entries
        if op >= 0xF0000:
            slot = EXTRA+4*(op-0xF0000)
            pointer = rom = u32(data, slot)
        else:
            slot = origin(BUILTIN+4*op, COPY)
            pointer = u32(data, slot)
            rom = origin(pointer, COPY)
        entries.append({"opcode": h(op), "payload": h(arg), "slot": loc(slot),
                        "call": {**loc(rom), "runtime": h(pointer)}})
    raise ProbeFault("unbounded graphics command stream")


def static(data: bytes) -> dict:
    assert_equal(descriptor(data, 278, 1, 2)["group"], GROUP, "actual ordinary INFO state-1 group")
    for pc, literal, result in zip((0x9002158E, 0x90021592, 0x90021596, 0x9002159A),
                                   (0x9002161C, 0x90021620, 0x90021624, 0x90021628),
                                   (STREAMS, GROUPS, TRIPLETS, EXTRA)):
        adjust_offset(data, pc, literal, result)
    assert_equal(u32(data, 0x9163D1EC), BUILTIN, "built-in graphics dispatch table")
    assert_equal(u32(data, 0x9163D1F0), REGISTRY, "same actual GUI registry")
    assert_equal(read(data, 0x91632D14, 8).hex(), "b000d0e1bc07c6e1", "state installs group into object +636")
    assert_equal(read(data, 0x9163D0DC, 20).hex(), "000050e30110a0e30100a0030100a0111eff2fe1",
                 "active path always enters phase 1 arm")
    assert_equal((u32(data, 0x91618D60), u32(data, 0x91618D64)), (0xE51FF004, 0x9028E4E7),
                 "dimension callback veneer")
    for start, dest in ((0x91604022, 0x9160731E), (0x91604036, 0x916010FC),
                        (0x9160119A, DIRECT_FILL)):
        thumb_jump(data, start, dest)
    assert_equal(thumb_blx_imm(data, 0x916010D0), 0x91625FA4, "later stock path draw entry")
    for start, dest in ((0x91633428, 0x91622476), (0x91633450, 0x916224EC)):
        # LLVM shows A32 BLX immediate; H bit is handled by the decoder here.
        word = u32(data, start)
        assert_equal(word >> 25, 0x7D, "A32 BLX immediate")
        raw = ((word & 0xFFFFFF) << 2) | ((word >> 23) & 2)
        assert_equal(start + 8 + ((raw ^ 0x2000000)-0x2000000), dest, "interworking destination")
    destinations = {i: script(data, address(i, data)[2]) for i in range(3)}
    assert_equal([int(ent["opcode"], 16) for ent in destinations[0]], [2, 28, 3, 5, 6, 11, 0xF0015], "phase 0")
    assert_equal([int(ent["opcode"], 16) for ent in destinations[1]], [7, 0xF0005, 13, 0xF0006, 0xF000A], "phase 1")
    assert_equal([int(ent["opcode"], 16) for ent in destinations[2]], [7, 12], "phase 2")
    return {"group": GROUP, "streams": [{"phase": p, "script": loc(address(p, data)[2]), "commands": c}
                                        for p, c in destinations.items()],
            "group_write": loc(0x91632D18),
            "setup_phase_0": [arm_jump(data, 0x91632EA4, 0x916366B0), arm_jump(data, 0x916366F4, PHASES[0])],
            "active_phase_1_2": [arm_jump(data, 0x9165E820, 0x916366FC),
                                 arm_jump(data, 0x91636768, PHASES[1]), arm_jump(data, 0x91636778, PHASES[2])],
            "rectangle_renderer": [arm_jump(data, 0x91667D5C, 0x91634388), arm_jump(data, 0x916343A4, 0x91633404)],
            "static_later_path_draw": {"call": loc(0x916010D0), "target": loc(0x91625FA4),
                                       "backend": arm_jump(data, 0x91625FF8, 0x91616D08)}}


def fixtures(data: bytes, relocated, code=(), words=()):
    memory = make(data, code, words)
    for lo, hi in relocated:
        memory.map(rt(lo), read(data, lo, hi-lo), "x")
    return memory, (*code, *((rt(lo), rt(hi)) for lo, hi in relocated))


def setup_commands(data: bytes, phase: int) -> tuple[bytes, dict]:
    selection = ((0x9163D104, 0x9163D1EC),)
    plain, words = (), ()
    if phase == 0:
        selection += ((0x916679E0, 0x91667A14), (0x916682BC, 0x916682C4),
                      (0x91667A8C, 0x91667AB0), (0x91618D60, 0x91618D64))
        plain, words = ((0x9028E4E6, 0x9028E4FC),), ((0x9028E528, 4),)
    memory, windows = fixtures(data, selection, plain, words)
    memory.map(rt(0x9163D1EC), read(data, 0x9163D1EC, 8), "r")
    if phase == 0:
        memory.map(rt(0x91618D64), read(data, 0x91618D64, 4), "r")
        memory.map(FLAGS+52, bytes(4), "r")  # explicitly unregistered size callback uses stock fallback
    phase_group, index, stream = address(phase, data)
    memory.map(REGISTRY+20, struct.pack("<4I", STREAMS, GROUPS, TRIPLETS, EXTRA), "r")
    for at, length in ((GROUPS+4*GROUP, 4), (TRIPLETS+12*phase_group, 12), (STREAMS+4*index, 4),
                       (stream, {0: 64, 1: 48, 2: 24}[phase])):
        memory.map(at, read(data, at, length), "r")
    for op in ((2, 28, 3, 5) if phase == 0 else (7,)):
        slot = BUILTIN+4*op
        memory.map(slot, read(data, origin(slot, COPY), 4), "r")
    memory.map(OBJ, bytes(4808), "rw")
    stop = rt(0x91667ABC if phase == 0 else SCRIPT7)
    cpu, arm, trace = run_cpu(memory, registers(OBJ, GROUP, thumb=False), rt(PHASES[phase]), stop, windows,
                              thumb=False, limit=LIMIT)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R5), stream, "stock script selected for the correct phase")
    if phase == 0:
        dims = struct.unpack("<2H", cpu.mem_read(OBJ+734, 4))
        color = struct.unpack("<I", cpu.mem_read(OBJ+744, 4))[0]
        mode = struct.unpack("<I", cpu.mem_read(OBJ+780, 4))[0]
        assert_equal((dims, color, mode), ((640, 480), 0xFF000000, 1), "stock logical dimensions, black, mode")
    return bytes(cpu.mem_read(OBJ, 4808)), {"phase": phase, "instructions": len(trace),
                                          "stream": loc(stream), "stop_before": h(stop)}


def composition_fixture(data: bytes, object_bytes: bytes, *, attached=True, cache=None):
    # These are the minimal derived ABI and warm object, not captured hardware state.
    relocated = ((0x9163D118, 0x9163D14C), (SCRIPT13, 0x91667D68), (0x91634388, 0x916343B0),
                 (0x91633404, 0x91633458), (0x91622476, 0x91622494), (0x9162E940, 0x9162E948),
                 (0x915E6DDE, 0x915E6DE2), (0x915E6DE6, 0x915E6DFA), (0x91603FC0, 0x91603FD0),
                 (0x91600E80, 0x91600E8E), (0x915E8788, 0x915E87B4), (0x916224EC, 0x91622522),
                 (0x91604000, 0x9160403A), (0x9160731E, 0x91607324), (0x915E0982, 0x915E09AE),
                 (0x916008CC, 0x916008F6), (0x916010FC, 0x91601126), (0x91601184, 0x9160119E),
                 (0x916010E0, 0x916010FC), (DIRECT_FILL, 0x91600EFE), (0x91600F12, 0x91600F4A),
                 (EPILOGUE, EPILOGUE+4))
    rom = ((0x9163D1EC, 4), (0x91600FC4, 4))
    memory, windows = fixtures(data, relocated)
    for at, size in rom:
        memory.map(rt(at), read(data, at, size), "r")
    stream = address(1, data)[2]
    memory.map(stream, read(data, stream, 48), "r")
    slot = BUILTIN+4*13
    memory.map(slot, read(data, origin(slot, COPY), 4), "r")
    obj = bytearray(object_bytes)
    struct.pack_into("<I", obj, 788, DRAW_LIST)
    memory.map(OBJ, obj, "rw")
    memory.map(DRAW_LIST, struct.pack("<2I", 0, CTX), "r")
    memory.map(CTX, struct.pack("<2I", 0, OUTER), "r")
    # At outer+124 a stock helper returns a pointer whose +12 names the parent
    # of the renderer subobject at +3112. Those addresses are host-only.
    memory.map(OUTER+136, struct.pack("<I", RENDERER-3112), "r")
    renderer = bytearray(100)
    for offset, value in ((8, int(attached)), (84, COLOR), (96, CACHE)):
        struct.pack_into("<I", renderer, offset, value)
    memory.map(RENDERER, renderer, "rw")
    memory.map(COLOR, bytes(196), "rw")
    if cache is None:
        memory.map(CACHE+32, bytes([2]), "r")  # explicit warm graphics object; no API output injected
    else:
        memory.map(CACHE, cache, "rw")
    regs = registers(0, 0, 13, thumb=False)
    regs[4:7] = [2, stream, OBJ]  # active interpreter loop, stepping over earlier setup ops outside this slice
    return memory, windows, regs


def compose(data: bytes, object_bytes: bytes, *, attached=True, before=API_STATE) -> dict:
    memory, windows, regs = composition_fixture(data, object_bytes, attached=attached)
    end = rt(before if attached else EPILOGUE)
    cpu, arm, trace = run_cpu(memory, regs, rt(0x9163D118), end, windows, thumb=False, vfp=True, limit=LIMIT)
    r = lambda i: cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}"))
    rgba = bytes(cpu.mem_read(COLOR+32, 5))
    assert_equal(rgba, b"\0\0\0\xff\xff", "original color writer stores black and opacity")
    if not attached:
        assert_equal(r(0), 0, "stock fill rejects missing draw attachment")
        assert_equal(rt(API_STATE) in trace, False, "missing draw attachment cannot issue graphics state")
        return {"instructions": len(trace), "result": "no color-transform request", "stop_before": h(end)}
    if before == DIRECT_FILL:
        frame = struct.unpack("<4I", cpu.mem_read(cpu.reg_read(arm.UC_ARM_REG_SP), 16))
        assert_equal((r(0), r(1), r(2), r(3), frame), (RENDERER, 0xFF000000, 320, 240, (640, 480, 1, 0)),
                     "original rectangle dimensions/center and opaque black")
        return {"instructions": len(trace), "rgb_alpha": list(rgba[:4]), "width": frame[0], "height": frame[1],
                "center": [r(2), r(3)], "stop_before": h(end)}
    assert_equal((r(0), r(1)), (0x1170, 0), "stock opaque paint disables color transformation")
    return {"instructions": len(trace), "api_parameter": h(r(0)), "api_value": r(1), "stop_before": h(end)}


def verify(data: bytes) -> dict:
    exact_image(data)
    stock = static(data)
    obj, setup = setup_commands(data, 0)
    return {"image": {"size": SIZE, "sha256": SHA256}, "stock": stock,
            "selected_prefixes": [setup, setup_commands(data, 1)[1], setup_commands(data, 2)[1]],
            "rectangle_abi": compose(data, obj, before=DIRECT_FILL), "graphics_state_abi": compose(data, obj),
            "negative_no_attachment": compose(data, obj, attached=False),
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Phase 0 is executed through its pure setup prefix. Phase 1 is re-entered at its drawn "
                      "rectangle opcode using a declared warm host object; earlier setup and asset operations are not "
                      "played. No GPU API response, frame writes, scanout, or real-camera boot order established."}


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
