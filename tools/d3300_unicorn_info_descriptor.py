#!/usr/bin/env python3
"""Resolve stock INFO menu descriptors and execute their first A32 dispatch."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc, rtti, thumb_branch
from d3300_info_table_evidence import SIZE, SHA256, adjust_offset, arm_lit, assert_equal, h, read, thumb_blx_imm, u32
from d3300_thumb_caption_probe import Memory, ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu

COPY = (0x915C70C0, 0x1003CD60, 0xE02DC)
RESET = (0x916A73A0, 0x1011D420, 0x28B3C)
DESCRIPTORS, REGISTRY = 0x91253D9C, 0x103851C8
EXTRA_ACTIONS, BUILTIN_ACTIONS = 0x1011F0B4, 0x100DDFA8
INIT, EVENT, FONT_CB = 0x91632F1C, 0x91632C48, 0x902BCCAC
OBJECT, STACK, SCRATCH = 0x20002000, 0x20001000, 0x20010000
SP, RET, LIMIT = STACK+0xE00, 0x20018000, 512
ROWS = ((5, 278), (9, 639), (10, 640), (32, 641), (46, 288), (47, 289), (83, 954))


def rt(rom: int) -> int:
    return COPY[1] + rom - COPY[0]


def origin(ram: int, copied: tuple[int, int, int]) -> int:
    src, dst, size = copied
    if not dst <= ram <= dst+size-4:
        raise ProbeFault(f"pointer {h(ram)} not in independently verified copy")
    return src + ram-dst


def stock_init(data: bytes) -> dict:
    assert_equal(thumb_branch(data, 0x9002112A), 0x90021528, "GUI boot plugin init")
    plugin = u32(data, 0x91532D28)
    assert_equal(plugin, 0x90021125, "stock plugin startup callback")
    assert_equal(thumb_branch(data, 0x90021568), 0x900E8BA4, "get GUI singleton")
    adjust_offset(data, 0x9002157E, 0x9002160C, DESCRIPTORS)
    adjust_offset(data, 0x90021586, 0x90021614, EXTRA_ACTIONS)
    assert_equal(read(data, 0x90021580, 2), bytes.fromhex("0190"), "table written to init block +4")
    assert_equal(read(data, 0x90021588, 2), bytes.fromhex("0390"), "actions written to block +12")
    assert_equal(read(data, 0x900215DA, 8).hex(), "2068426820469047", "caller invokes slot +4")
    assert_equal(read(data, 0x9003E98A, 4).hex(), "60682890", "block field +4 is copied unmodified")
    assert_equal(read(data, 0x9003E992, 4).hex(), "e0682a90", "block field +12 is copied unmodified")
    assert_equal(thumb_branch(data, 0x9003E9E8), 0x9012AEC8, "apply GUI setup")
    adjust_offset(data, 0x9012AEDA, 0x9012B2C4, REGISTRY-156)
    assert_equal(read(data, 0x9012AEDC, 6).hex(), "602221469c30", "second copy writes 96-byte registry")
    assert_equal(thumb_blx_imm(data, 0x9012AEE2), 0x90225EB4, "stock copy veneer")
    assert_equal(tuple(arm_lit(data, 0x90353074+4*i, i) for i in range(3)), RESET, "reset action table backing")
    assert_equal(u32(data, 0x91633018), REGISTRY, "descriptor dispatch registry")
    assert_equal(u32(data, 0x91633020), BUILTIN_ACTIONS, "built-in dispatch table")
    return {
        "boot_plugin_slot": loc(0x91532D28), "boot_initializer": loc(0x90021528),
        "gui_entry": rtti(data, 0x91515E84, "CGUICEntry", {4: 0x9003E8BC}),
        "descriptor_literal": loc(0x9002160C), "descriptor_source": loc(DESCRIPTORS),
        "copy_call": loc(0x9012AEE2), "destination": h(REGISTRY), "span": 96,
        "external_actions_reset_copy": [h(v) for v in RESET],
    }


def descriptor(data: bytes, resource: int, state: int, event: int) -> dict:
    table_at = DESCRIPTORS+20*resource
    state_at = u32(data, table_at+8)+16*state
    group, _, words, events = struct.unpack("<4I", read(data, state_at, 16))
    slot = events+2*event
    token = struct.unpack("<H", read(data, slot, 2))[0]
    start = words+2*(token & 255)
    ops = struct.unpack("<"+"H"*(token >> 8), read(data, start, 2*(token >> 8)))
    resolved = []
    for op in ops:
        if op & 0x8000:
            assert_equal(op, 0xA001, "only tested immediate state opcode")
            resolved.append({"word": h(op), "transition": 1, "nested_event": 2})
        else:
            external = op >= 142
            table = EXTRA_ACTIONS+4*(op-142) if external else BUILTIN_ACTIONS+4*op
            source = origin(table, RESET if external else COPY)
            pointer = u32(data, source)
            if pointer < 0x11000000:
                dest = origin(pointer, COPY)
            else:
                dest = pointer
            resolved.append({"word": h(op), "slot": {**loc(source), "ram": h(table)},
                             "target": {**loc(dest), "runtime": h(pointer)}})
    return {
        "resource": resource, "state": state, "event": event, "group": group,
        "table_row": loc(table_at), "state_descriptor": loc(state_at), "event_record": loc(slot),
        "command_words": loc(start), "commands": resolved, "encoded_event": h(token),
    }


def first_dispatch(data: bytes, desc: dict, *, registry: bool = True) -> dict:
    mem = Memory()
    code = ((rt(EVENT), rt(INIT+0x40)),)
    mem.map(rt(EVENT), read(data, EVENT, INIT+0x40-EVENT), "x")
    mem.map(rt(0x91633018), read(data, 0x91633018, 12), "r")
    mem.map(STACK, bytes(4096), "rw")
    index, state, event = (desc[key] for key in ("resource", "state", "event"))
    table = int(desc["table_row"]["rom"], 16)
    body = int(desc["state_descriptor"]["rom"], 16)
    op_pc = int(desc["command_words"]["rom"], 16)
    event_pc = int(desc["event_record"]["rom"], 16)
    first = desc["commands"][0]
    mem.map(table, read(data, table, 20), "r")
    mem.map(body, read(data, body, 16), "r")
    mem.map(event_pc, read(data, event_pc, 2), "r")
    mem.map(op_pc, read(data, op_pc, 2), "r")
    mem.map(int(first["slot"]["ram"], 16), read(data, int(first["slot"]["rom"], 16), 4), "r")
    if registry:
        mem.map(REGISTRY, struct.pack("<4I", 0, DESCRIPTORS, 0, EXTRA_ACTIONS), "r")
    obj = bytearray(4808)
    if state:
        struct.pack_into("<IIIH", obj, 0, table, index, body, state)
    mem.map(OBJECT, obj, "rw")
    regs = [0]*15
    regs[0], regs[1] = OBJECT, event if state else index
    regs[13], regs[14] = SP, RET
    exit_pc = int(first["target"]["runtime"], 16)
    cpu, arm, trace = run_cpu(mem, regs, rt(EVENT if state else INIT), exit_pc, code,
                              limit=LIMIT, thumb=False)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), OBJECT, "first action receives the original object ABI")
    assert_equal(struct.unpack("<IIIHH", cpu.mem_read(OBJECT, 16)),
                 (table, index, body, state, event), "stock object contains exact descriptor/state/event")
    return {"resource": index, "state": state, "event": event, "instructions": len(trace),
            "dispatch_pc": h(trace[-1]), "stopped_before": h(exit_pc)}


def font_callback(data: bytes) -> dict:
    """Execute the two stock setup and callback routines, not a fake frame present."""
    windows = ((0x9012AEA2, 0x9012AEBE), (FONT_CB, FONT_CB+14),
               (0x9012AE54, 0x9012AE68), (0x90165BC6, 0x90165BCC))
    mem = Memory()
    for lo, hi in windows:
        mem.map(lo, read(data, lo, hi-lo), "x")
    mem.map(STACK, bytes(4096), "rw")
    mem.map(SCRATCH, bytes(156), "rw")
    regs = [0]*15
    regs[1], regs[13], regs[14] = SCRATCH, SP, RET | 1
    cpu, _, setup_trace = run_cpu(mem, regs, windows[0][0], RET, windows, limit=LIMIT)
    callback = bytes(cpu.mem_read(SCRATCH+148, 4))
    assert_equal(struct.unpack("<I", callback)[0], 0x9012AE55, "stock registered slot +148")
    mem.map(REGISTRY-156+148, callback, "r")
    for lo in (0x902BCCBC, 0x9012AEC4, 0x9154AD84):
        mem.map(lo, read(data, lo, 4), "r")
    mem.map(0x101273BC, struct.pack("<I", OBJECT), "r")
    mem.map(OBJECT, struct.pack("<3I", 0x9154AD70, 0, 0), "rw")
    regs[:2] = SCRATCH+12, SCRATCH+28
    cpu, _, callback_trace = run_cpu(mem, regs, FONT_CB, RET, windows, limit=LIMIT)
    assert_equal(struct.unpack("<3I", cpu.mem_read(OBJECT, 12)),
                 (0x9154AD70, *regs[:2]), "callback only binds two stock CGUICText fields")
    return {"slot": h(REGISTRY-8), "installed_thumb": h(0x9012AE55), "setup_instructions": len(setup_trace),
            "callback_instructions": len(callback_trace), "called_text_store": loc(0x90165BC6),
            "result": "two CGUICText scratch pointers; no LCD submission"}


def verify(data: bytes) -> dict:
    exact_image(data)
    init = stock_init(data)
    built = []
    ordinary = None
    for row, index in ROWS:
        addr = 0x91691AEC+40*row
        present, _, kind, found = struct.unpack("<4I", read(data, addr, 16))
        assert_equal((present, kind in (1, 4), found), (1, True, index), "eligible INFO row")
        entry = descriptor(data, index, 0, 0)
        follow = descriptor(data, index, 1, 2)
        assert_equal([int(i["word"], 16) for i in entry["commands"]],
                     [0x218, 0x23, 0x25, 0xBB, 0xA001], "real initial event words")
        assert_equal([int(i["word"], 16) for i in follow["commands"]],
                     [4, 0x2E, 2], "real active-state event words")
        if ordinary is None:
            ordinary = (entry, follow)
        else:
            assert_equal(entry["commands"], ordinary[0]["commands"], "shared entry-action targets")
            assert_equal(follow["commands"], ordinary[1]["commands"], "shared active-action targets")
        built.append({"predicate": row, "row": loc(addr), "row_type": kind, "resource": index,
                      "entry": {key: value for key, value in entry.items() if key not in ("commands", "resource")},
                      "active": {key: value for key, value in follow.items() if key not in ("commands", "resource")}})
    assert ordinary is not None
    warning = descriptor(data, 150, 0, 0)
    assert_equal([int(i["word"], 16) for i in warning["commands"]],
                 [0x23, 0x25, 0xBB, 0xA001], "resource 150 is not interchangeable")
    proofs = [first_dispatch(data, case) for case in (*ordinary, warning)]
    try:
        first_dispatch(data, ordinary[0], registry=False)
    except ProbeFault as exc:
        fault = str(exc)
        if "0x103851CC" not in fault:
            raise
    else:
        raise ProbeFault("missing descriptor registry did not trap")
    return {"image": {"size": SIZE, "sha256": SHA256}, "setup": init, "descriptors": built,
            "shared_actions": {"entry": ordinary[0]["commands"], "active": ordinary[1]["commands"]},
            "resource_150_control": warning, "first_dispatch": proofs,
            "early_callback": font_callback(data), "no_registry_guard": fault,
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Actual ROM-backed event actions resolved; CPU stops before first action body. "
                      "The active-state call is separately seeded, not a reconstructed cold boot or scanout."}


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
