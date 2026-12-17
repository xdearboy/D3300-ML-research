#!/usr/bin/env python3
"""C1.02 B: run a selected initializer and the exact INFO 724 read, not a boot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct

from d3300_info_boot_path import rtti, tbb, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, copied_address, h, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import OK, make
from d3300_unicorn_info_start_event import (
    BUFFER, C, COPY, LIST, M, TOP, V, pack, response, returned, top,
)

MANAGER, OPERATOR, REGISTRY = 0x103C92DC, 0x103E0428, 0x10138BF4
DESCRIPTORS, ROW, CELL = 0x9144B9E8, 0x91472F60, 0x103DE79C
TYPE12, TABLE = 0x10138BE4, 0x9158A1A8


def reset_copy(data, record, target, size):
    return copied_address(*struct.unpack("<3I", read(data, record, 12)), target, size)


def initialize(data):
    """Run only relative constructor entry #49 (zero-based), through the operator ctor."""
    # The ARM loop runs from its linked RAM addresses, not raw ROM addresses.
    loop = (0x100001A0, 0x100001D4)
    words = 0x100003A8
    windows = (loop, (0x900FA622, 0x900FA644), (0x9013777C, 0x9013779E),
               (0x9016A146, 0x9016A15E), (0x9017AB60, 0x9017AB62)) + COPY
    mem = make(data, windows[1:], ((TABLE+49*4, 4), (0x900FA6B4, 24), (0x901379E8, 4),
                                  (0x9016A3A8, 4), (0x9146BD7C, 10668), (0x9146E728, 4008)))
    for addr, size, mode in ((loop[0], loop[1]-loop[0], "x"), (words, 8, "r")):
        src = reset_copy(data, 0x903531D4, addr, size)
        mem.map(addr, read(data, src, size), mode)
    mem.map(0x103DCAD0, b"\xA5"*10668, "rw")
    mem.map(0x103DF480, b"\xA5"*4008, "rw")
    mem.map(OPERATOR, b"\xA5"*376, "rw")
    at = 0x100001C4
    cpu, arm, pre = run_cpu(mem, registers(thumb=False), loop[0], at, windows, thumb=False)
    regs = registers(thumb=False)
    regs[4:7] = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4, 7)]
    assert_equal(regs[4:7], [TABLE, 0, 102], "array bounds and initial index")
    entry = TABLE + 49*4
    assert_equal((entry+u32(data, entry)) & 0xFFFFFFFF, 0x900FA623, "signed relative slot")
    regs[5] = 49
    regs[13] = cpu.reg_read(arm.UC_ARM_REG_SP)
    cpu, _, path = run_cpu(mem, regs, at, 0x900FA644, windows, thumb=False, limit=4000)
    assert_equal(path[4], 0x900FA622, "initializer")
    operator = bytes(cpu.mem_read(OPERATOR, 8))
    assert_equal(operator, pack(0x91536404, DESCRIPTORS), "operator vptr and table pointer")
    cell = bytes(cpu.mem_read(CELL, 4))
    src = copied_address(0x9146BD7C, 0x103DCAD0, 10668, CELL, 4)
    assert_equal((src, cell), (0x9146DA48, pack(1)), "copied default")
    assert_equal(u32(data, DESCRIPTORS)+724*20, ROW, "property row")
    assert_equal(read(data, ROW, 20), pack(CELL, 0x00010C00, 0, 1, src), "type 12, count one")
    return operator, cell, len(pre)+len(path)


def register_operator(data):
    windows = ((0x9003237A, 0x90032382), (0x900406A0, 0x900406B4), (0x9028FEBC, 0x9028FEC8))
    mem = make(data, windows, ((0x900323A8, 4), (0x900406F0, 12), (0x9028FEC8, 8)))
    mem.map(0x101257D8, bytes(4), "rw")
    mem.map(REGISTRY, bytes(12), "rw")
    cpu, _, _ = run_cpu(mem, registers(), 0x9003237A, 0x90032382, windows)
    registered = bytes(cpu.mem_read(REGISTRY, 4))
    assert_equal(registered, pack(OPERATOR), "operator registration")
    return registered


def gate(data, boot, registry, *, alternate=False, foreground=False):
    """Run the same getter through its typed reader. Only mutex returns are modeled."""
    windows = TOP + LIST + BUFFER + (
        (0x90032DFA, 0x90032E0E), (0x90032E7A, 0x90032E96), (0x90032CE2, 0x90032CFC),
        (0x9025ACD4, 0x9025ACE0), (0x901FC672, 0x901FC682), (0x901FC6A4, 0x901FC6B8),
        (0x902585BA, 0x902585D2), (0x90274A7E, 0x90274A82), (0x90165FF0, 0x90165FF4),
        (0x901FAE80, 0x901FAE8E), (0x90166188, 0x901661C6), (0x901660D6, 0x90166118),
        (0x9027476A, 0x9027478E), (0x902747A0, 0x902747BE), (0x9028FEAA, 0x9028FEB0),
        (0x901698F2, 0x90169900), (0x901696DA, 0x9016976C), (0x901696A4, 0x901696B4),
        (0x901696C2, 0x901696DA), (0x9016A5D0, 0x9016A5EA),
        (0x901FB3DE, 0x901FB3F0), (0x901FB422, 0x901FB43C),
    )
    mem = make(data, windows, ((0x90033110, 16), (0x91519194+208, 4), (0x901663A8, 4),
                               (0x91516DB4, 4), (0x91524090, 4), (0x9152BCD0, 40),
                               (0x9028FEC8, 4), (0x91536408, 4), (DESCRIPTORS, 8), (ROW, 20),
                               (0x90169B20, 8), (0x901696B4, 14), (0x901FB3F0, 16)))
    operator, cell, _ = boot
    mem.map(OPERATOR, operator, "r")
    mem.map(REGISTRY, registry, "r")
    mem.map(MANAGER, pack(0x91516DB4), "r")
    mem.map(MANAGER+92, pack(1, 1), "r")
    mem.map(CELL, pack(0) if alternate else cell, "r")
    src = reset_copy(data, 0x903531F8, TYPE12, 8)
    assert_equal((src, read(data, src, 8)), (0x916C2B64, pack(0x9016A5D1, 0)), "typed method")
    mem.map(TYPE12, read(data, src, 8), "r")
    if foreground:
        # Continuation after common foreground initialization, not an actual screen transition.
        regs = registers()
        regs[4] = V
        mem.map(V, bytes(36)+pack(M)+bytes(16), "r")
        mem.map(M+128, b"\x0B", "rw")
        entry = 0x901FB3DE
    else:
        regs = registers(M, C)
        top(mem)
        mem.map(C, response(data, OK, 1)[:16], "r")
        entry = 0x90032DFA
    trace = []
    for stop, resume in ((0x90225FD8, 0x9027477A), (0x90225FE8, 0x902747B0)):
        cpu, arm, pcs = run_cpu(mem, regs, entry, stop, windows)
        trace += pcs
        regs = returned(mem, cpu, arm, 0, resume)
        entry = resume
    stop = 0x901F9E9C if alternate else 0x901FAE8E
    cpu, _, pcs = run_cpu(mem, regs, entry, stop, windows)
    trace += pcs
    assert_equal([x for x in trace if x in (0x90166188, 0x901698F2, 0x9016A5D0, 0x9016A5DA, 0x9016A5DE)],
                 [0x90166188, 0x901698F2, 0x9016A5D0, 0x9016A5DA, 0x9016A5DE], "stock typed word read")
    if foreground:
        assert_equal(bytes(cpu.mem_read(M+128, 1)), b"\0", "mode consumed")
    return {"stop": h(stop), "steps": len(trace)}


def menu_calls(data):
    """Run only the menu ID tests. Inspect the call sites, not the intervening actions."""
    out = {}
    for vt, name, thunk, handler, start, mid, pool, yes, no, call in (
            (0x9151D874, "CMENUTopMenuView", 0x900776EC, 0x90077558, 0x9007758E, 0x900775F8,
             0x9007773C, 0x90077696, 0x900776D2, 0x900776B4),
            (0x915396F4, "CMENULclzMyMenuExtendView", 0x900799E0, 0x9007985E, 0x9007988A, 0x900798F2,
             0x90079AA4, 0x9007998A, 0x900799C6, 0x900799A8),
            (0x91528380, "CMENUGuideSetTopView", 0x90082A96, 0x900829B2, 0x900829DA, 0,
             0x90082D30, 0x90082A40, 0x90082A7C, 0x90082A5E)):
        rtti(data, vt, name, {0x140: thunk, 0x144: thunk+2})
        for pc in (thunk, thunk+2):
            assert_equal(thumb_branch(data, pc), handler, "menu entry")
        assert_equal(thumb_branch(data, call-8), 0x9025A6D4, "port")
        assert_equal(thumb_branch(data, call), 0x9025BA10, "UI wrapper")
        windows = ((start, start+14), (mid, mid+12)) if mid else ((start, 0x900829FE),)
        words = ((pool, 4), (mid+12, 10)) if mid else ((pool, 4),)
        out[name] = {"call": h(call)}
        for value, stop in ((0x080000A2, yes), (0x080000A3, no)):
            run_cpu(make(data, windows, words), registers(value), start, stop, windows)
            out[name][h(value)] = h(stop)
    # Independent call guard at +20. Seed a bound service and a sample port; never issue a request.
    windows = ((0x9025BA10, 0x9025BA24), (0x902744B6, 0x902744BC))
    mem = make(data, windows, ((0x902744C8, 4), (0x9152754C+20, 4)))
    mem.map(0x101287D4, pack(0x103C30AC), "r")
    mem.map(0x103C30AC, pack(0x9152754C), "r")
    cpu, arm, _ = run_cpu(mem, registers(V, C), 0x9025BA10, 0x9004CA84, windows)
    args = tuple(cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4))
    assert_equal(args, (0x103C30AC, C, 0, 1), "command-3 caller")
    return out


def verify(data):
    exact_image(data)
    for vt, name, slots in (
            (0x91536404, "CINFOProductDataOperator", {4: 0x901698F2}),
            (0x91516DB4, "CINFOManager", {0: 0x90166188, 4: 0x901661C6}),
            (0x91516E74, "CINFOStartUp", {0: 0x90032368}),
            (0x91540550, "CINFOProductOperatorFactory", {}),
            (0x9152754C, "CSTMAProductService", {20: 0x9004CA84}),
            (0x915327A0, "CSYSCAppResumeInNormal", {8: 0x90332D3E})):
        rtti(data, vt, name, slots)
    for site, dest in ((0x901F2494, 0x901F1CEA), (0x901F1CEA, 0x901F1500),
                       (0x901F1500, 0x901F0DBC), (0x901F0DBC, 0x9025C494),
                       (0x9025C4A2, 0x90274A7E), (0x90332D7E, 0x9024153A)):
        assert_equal(thumb_branch(data, site), dest, "other property routes")
    assert_equal([tbb(data, 0x901FB3EC, i) for i in (0, 1, 8, 9, 11, 12)],
                 [0x901FB42A]*3+[0x901FB400, 0x901FB422, 0x901FB432], "mode guards")
    boot, registry = initialize(data), register_operator(data)
    paths = {}
    for foreground, name in ((False, "STMA_header"), (True, "foreground_mode_11")):
        paths[name] = {case: gate(data, boot, registry, alternate=alt, foreground=foreground)
                       for alt, case in ((False, "initialized"), (True, "host_zero_control"))}
    return {
        "input_sha256": SHA256,
        "selected_initializer": {
            "index": 49, "entry": h(0x900FA622), "steps": boot[2], "source": h(0x9146DA48),
            "cell": h(CELL), "initial": int.from_bytes(boot[1], "little"),
        },
        "routes": paths, "menu_calls": menu_calls(data),
        "limits": ["One constructor, selected factory continuation, modeled mutex returns.",
                   "Separate inputs, not an observed power-up or persisted setting."],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component_b", type=Path)
    print(json.dumps(verify(parser.parse_args().component_b.read_bytes()), indent=2))
