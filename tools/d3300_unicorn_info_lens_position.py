#!/usr/bin/env python3
"""Verify stock text-widget coordinates relative to its actual INFO group."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_lcd_dispatch import RET, SP, arm_jump, make, thumb_jump
from d3300_unicorn_info_lens_layout import (
    READER, READER_TABLE, WARNING, WIDGET, fixture, parse, reader,
)
from d3300_unicorn_info_lens_writer import LENS_ABSENT, STATUS, fixed

OWNER, PARENT, OUT, VIEW = (0x20009000+4096*i for i in range(4))
GROUP_NAME, STATE_NAME = 0x90B8FCE5, 0x90B8FDCA
GROUP_BODY = GROUP_NAME+len(b"GR_Err_Popup_")
LIMIT = 3500


def stock_owner(data):
    windows = ((0x9160BBEC, 0x9160BBEE), (0x9160B97E, 0x9160B994),
               (0x9160B9B2, 0x9160B9C4), (0x9160B9E2, 0x9160B9EA), (0x9160B58A, 0x9160B58E),
               (0x91643290, 0x91643304))
    state, _ = reader(data, GROUP_BODY, 36)
    mem, ws = fixture(data, windows, ((READER_TABLE, 12),))
    mem.map(GROUP_BODY, read(data, GROUP_BODY, 36), "r")
    mem.map(OWNER, bytes(568), "rw")
    mem.map(READER, state, "rw")
    reg = [OWNER, READER]+[0]*11+[SP, RET|1]
    cpu, arm, start_trace = run_cpu(mem, reg, rt(0x9160BBEC), RET, ws, limit=LIMIT)
    state = bytes(cpu.mem_read(READER, 16))
    assert_equal((cpu.reg_read(arm.UC_ARM_REG_R0), struct.unpack_from("<I", state, 4)[0]),
                 (1, GROUP_BODY+8), "stock parser consumes two empty child lists")
    # Continue at the stock type-41 parser's numeric reader loop after its
    # context guard. Stop before any further initialization or child linking.
    windows = (
        (0x9162A612, 0x9162A66A), (0x91643290, 0x91643304),
        (0x9162A5CC, 0x9162A5F6), (0x9162A55E, 0x9162A588), (0x9162A4F0, 0x9162A51A),
        (0x9162A588, 0x9162A5CC), (0x9162A51A, 0x9162A55E),
        (0x9162A39E, 0x9162A3B0), (0x9162A40C, 0x9162A410), (0x91629E1A, 0x91629E1E),
        (0x91629A20, 0x91629A2C), (0x91629A8A, 0x91629A8E), (0x916299AE, 0x916299BC),
        (0x91629A18, 0x91629A1C), (0x916298F4, 0x91629902), (0x91629934, 0x9162994C),
        (0x9162999C, 0x916299A2), (0x9162C406, 0x9162C40E), (0x9162C44E, 0x9162C46A),
        (0x9162EAA6, 0x9162EAAA),
    )
    mem, ws = fixture(data, windows, ((READER_TABLE, 12),))
    mem.map(GROUP_BODY, read(data, GROUP_BODY, 36), "r")
    mem.map(READER, state, "rw")
    owner = bytearray(568)
    struct.pack_into("<2I", owner, 36, 41, 156)
    mem.map(OWNER, owner, "rw")
    reg[4], reg[9] = READER, OWNER
    cpu, _, trace = run_cpu(mem, reg, rt(0x9162A612), rt(0x9162A66A), ws, limit=LIMIT)
    populated = bytes(cpu.mem_read(OWNER, len(owner)))
    rect = struct.unpack("<4i", cpu.mem_read(SP, 16))
    anchor = struct.unpack_from("<3i", populated, 88)
    assert_equal((rect, anchor), ((-320, -240, 640, 480), (320, 240, 0)),
                 "stock owner numeric reader and setters, not assumed screen center")
    assert_equal(struct.unpack("<I", cpu.mem_read(READER+4, 4))[0], GROUP_BODY+36,
                 "stock geometry cursor")
    return populated, {"name": "GR_Err_Popup_", "id": 156, "body": loc(GROUP_BODY),
                       "local_bounds": list(rect), "anchor": list(anchor),
                       "prefix_instructions": len(start_trace), "numeric_instructions": len(trace)}


def position(data, actual_widget, owner, *, mode=2, parent_type=46, write_xy=None):
    child = bytearray(actual_widget)
    parent = bytearray(64)
    # Host links the exact observed 158→157→156 record relationship.
    struct.pack_into("<II", parent, 36, parent_type, 157)
    struct.pack_into("<I", child, 52, PARENT)
    struct.pack_into("<I", parent, 52, OWNER)
    stack = bytearray(4096)
    struct.pack_into("<I", stack, SP-0x20001000, OUT+8 if write_xy is None else 0)
    mem = make(data, (), stack=stack)
    windows = ((0x91620230, 0x91620314), (0x9161FA26, 0x9161FA2A), (0x916201FA, 0x916201FC),
               (0x9162C406, 0x9162C40E), (0x9162EAE0, 0x9162EAE4), (0x9162B1F8, 0x9162B210))
    code = tuple((rt(a), rt(b)) for a, b in windows)
    for a, b in windows:
        mem.map(rt(a), read(data, a, b-a), "x")
    mem.map(WIDGET, child, "rw")
    mem.map(PARENT, parent, "r")
    mem.map(OWNER, owner, "r")
    mem.map(OUT, bytes(12), "rw")
    args = (OUT, OUT+4) if write_xy is None else write_xy
    regs = [WIDGET, mode, *args]+[0]*9+[SP, RET|1]
    start = 0x9162029A if write_xy is None else 0x91620230
    cpu, arm, trace = run_cpu(mem, regs, rt(start), RET, code, limit=LIMIT)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 1, "stock coordinate call succeeded")
    result = (OUT if write_xy is None else WIDGET+72)
    vals = struct.unpack("<3i", cpu.mem_read(result, 12))
    return {"entry": loc(start), "mode": mode, "parent_type": parent_type,
            "output": list(vals), "instructions": len(trace)}


def row44(data):
    # Already-cached status; upstream physical origin is not asserted here.
    mem, ws = fixture(data, ((0x9160FD50, 0x9160FD58),))
    native = ((0x903DA00C, 0x903DA0E4), (0x90225654, 0x90225658))
    for a, b in native:
        mem.map(a, read(data, a, b-a), "x")
    mem.map(0x90225658, read(data, 0x90225658, 4), "r")
    mem.map(0x903DA678, read(data, 0x903DA678, 8), "r")
    mem.map(STATUS, struct.pack("<I", LENS_ABSENT), "r")
    view = bytearray(112)
    struct.pack_into("<H", view, 110, 98)
    mem.map(VIEW, view, "r")
    reg = [0]*15
    reg[8], reg[10], reg[13], reg[14] = STATUS-16, VIEW, SP, RET
    cpu, arm, trace = run_cpu(mem, reg, 0x903DA00C, 0x901E421C, (*native, *ws), thumb=False, limit=LIMIT)
    raw = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in (0, 1, 2)]
    assert_equal(raw, [VIEW, 98, 106], "original no-lens row requests screen-mode X=106")
    return {"status": h(LENS_ABSENT), "descriptor": raw[1], "requested_x": raw[2], "instructions": len(trace)}


def verify(data):
    exact_image(data)
    for addr, kind, index, name in ((GROUP_NAME, 41, 156, b"GR_Err_Popup_"),
                                    (STATE_NAME, 46, 157, b"ST_NORMAL")):
        assert_equal(struct.unpack("<3I", read(data, addr-12, 12)), (kind, index, len(name)), "asset hierarchy header")
        assert_equal(read(data, addr, len(name)), name, "actual named INFO owner/state")
    assert_equal(u32(data, 0x90B8FDE6), 3, "ST_NORMAL direct child count preceding TXT_Err_Popup")
    fixed(data, 0x9162B176, "aff6f3118160", "type-41 deserializer installed")
    thumb_jump(data, 0x9162A7AE, 0x9162A770)
    thumb_jump(data, 0x9162A776, 0x9162A5F6)
    arm_jump(data, 0x903DA07C, 0x901E421C)
    assert_equal(u32(data, 0x90225658), rt(0x9160FD50), "view-state numeric field getter")
    parsed = []
    widget = parse(data, WARNING, parsed_widget=parsed)
    obj, geometry = stock_owner(data)
    x = row44(data)
    mapped = position(data, parsed[0], obj)
    local = position(data, parsed[0], obj, mode=1)
    wrong = position(data, parsed[0], obj, parent_type=45)
    updated = position(data, parsed[0], obj, write_xy=(x["requested_x"], mapped["output"][1]))
    changed = position(data, parsed[0], obj, write_xy=(x["requested_x"]-44, mapped["output"][1]-3))
    assert_equal((mapped["output"], local["output"], wrong["output"], updated["output"], changed["output"]),
                 ([106, 430, 0], [-214, -190, 0], [-214, -190, 0], [-214, -190, 0], [-258, -187, 0]),
                 "stock position maps and no-lens X agrees with original geometry")
    return {"image": {"size": SIZE, "sha256": SHA256}, "owner": geometry,
            "parent": {"name": "ST_NORMAL", "type": 46, "id": 157, **loc(STATE_NAME-12)},
            "caption_id": widget["id"], "caption_box_wh": widget["fields_116_120"],
            "row44": x, "screen_space": mapped, "local_space": local,
            "wrong_parent_control": wrong, "native_x_write": updated,
            "different_position_control": changed,
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Real asset geometry, native owner and widget readers, bounded original coordinate "
                      "conversion; prelinked host parent pointers and warm cached status. "
                      "Coordinates are in the asset's 640x480 space, not a visible frame or cold-boot proof."}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("firmware", type=Path)
    args = cli.parse_args()
    with args.firmware.open("rb") as stream:
        try:
            print(json.dumps(verify(stream.read(SIZE+1)), indent=2))
        except (ProbeFault, ValueError) as exc:
            cli.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
