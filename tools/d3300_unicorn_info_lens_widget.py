#!/usr/bin/env python3
"""Carry the actual stock no-lens bytes into the original text-widget setter."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc, signed
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import COPY, origin, rt
from d3300_unicorn_info_lcd_dispatch import RET, SP, make, thumb_jump
from d3300_unicorn_info_lens_writer import LENS_ABSENT, fixed, replay

WIDGET, RECORD, SOURCE, CONTEXT, DEST = (0x20004000 + i*4096 for i in range(5))
STACK = 0x20001000
DISPATCH, WIDGET_SETTER = 0x9163E9B8, 0x915CA9F0
ALLOCATE, RESUME = 0x916304BE, 0x9162D724
WIDGET_UPDATE, REJECT_WIDGET, REJECT_ALLOCATOR = 0x915CAA44, 0x915CA768, 0x9162D744
BYTE_COPY = 0x9160992C
LIMIT = 900


def stock(data):
    assert_equal(u32(data, 0x91610D94), 0x100DDF68, "renderer dispatch literal")
    slot_rom = origin(0x100DDF68 + 4*8, COPY)
    assert_equal(u32(data, slot_rom), rt(0x9163E84C), "real type-8 renderer callback")
    fixed(data, 0x91610098, "a0109de5cc209de53cff2fe1", "original indirect renderer call")
    fixed(data, DISPATCH, "001094e5082094e50700a0e1", "load stock text pointer and byte length")
    insn = u32(data, 0x9163E9C4)
    assert_equal(insn & 0xFE000000, 0xFA000000, "ARM BLX immediate")
    assert_equal(0x9163E9CC + signed(((insn & 0xFFFFFF)<<2) | ((insn >> 23)&2), 26),
                 WIDGET_SETTER, "ARM-to-Thumb widget call")
    return {
        "renderer_slot": {**loc(slot_rom), "ram": h(0x100DDF88), "target": loc(0x9163E84C)},
        "interworking": {"call": loc(0x9163E9C4), "target": loc(WIDGET_SETTER)},
        "widget_type_guard": fixed(data, 0x9162EAE0, "406a7047", "widget +36 supplies native type"),
        "widget_string": thumb_jump(data, 0x915CAA40, 0x9162D6EE),
        "allocator_boundary": thumb_jump(data, 0x9162D720, ALLOCATE),
        "copy": thumb_jump(data, 0x9162D72E, 0x91609926),
        "publish_widget_fields": fixed(data, 0x9162D732, "e06847552561", "byte NUL and exact length"),
    }


def memory(data, raw_windows, source, resource, widget, stack=None):
    mem = make(data, (), stack=stack)
    windows = tuple((rt(a), rt(b)) for a, b in raw_windows)
    for a, b in raw_windows:
        mem.map(rt(a), read(data, a, b-a), "x")
    mem.map(WIDGET, widget, "rw")
    mem.map(RECORD, struct.pack("<4I", SOURCE, 0, len(source), resource), "r")
    mem.map(SOURCE, source, "r")
    return mem, windows


def copy_to_widget(data, source, resource, *, subtype=8, allocate=True, widget_state=None, copied_widget=None):
    widget = bytearray(widget_state if widget_state is not None else 288)
    if widget_state is not None:
        assert_equal(struct.unpack_from("<II", widget, 220), (0, 0), "parsed string starts empty")
    struct.pack_into("<I", widget, 36, subtype)
    struct.pack_into("<I", widget, 216, CONTEXT)
    prefix = ((DISPATCH, 0x9163E9C8), (WIDGET_SETTER, 0x915CAA06), (0x915CAA2C, 0x915CAA44),
              (0x9162EAE0, 0x9162EAE4), (0x9162D6EE, RESUME))
    mem, windows = memory(data, prefix, source, resource, widget)
    regs = [0]*15
    regs[4], regs[7], regs[13], regs[14] = RECORD, WIDGET, SP, RET
    end = ALLOCATE if subtype == 8 else REJECT_WIDGET
    cpu, arm, trace = run_cpu(mem, regs, rt(DISPATCH), rt(end), windows, thumb=False, limit=LIMIT)
    before = bytes(cpu.mem_read(WIDGET, len(widget)))
    if subtype != 8:
        assert_equal(before, bytes(widget), "wrong widget type changes nothing")
        return {"result": "wrong-widget", "at": loc(end), "steps": len(trace)}
    regs = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(13)]
    regs += [cpu.reg_read(arm.UC_ARM_REG_SP), cpu.reg_read(arm.UC_ARM_REG_LR)]
    count = len(source)
    assert_equal((regs[0], regs[1], regs[5], regs[8]), (CONTEXT, count+1, count, SOURCE),
                 "stock allocator ABI preserves exact formatter byte count")
    stack = bytes(cpu.mem_read(STACK, 4096))
    tail = ((RESUME, 0x9162D73A), (0x9162D742, 0x9162D746),
            (0x91609926, 0x9160993E), (0x9162D586, 0x9162D58A))
    mem, windows = memory(data, tail, source, resource, before, stack)
    # Only the allocator return is supplied by the host. Stock code must fill
    # an initially foreign allocation with exact bytes and set widget state.
    regs[0] = DEST if allocate else 0
    if allocate:
        mem.map(DEST, bytes([0xC8])*(count+1), "rw")
    end = WIDGET_UPDATE if allocate else REJECT_ALLOCATOR
    cpu, arm, tail_trace = run_cpu(mem, regs, rt(RESUME), rt(end), windows, limit=LIMIT)
    pointer, length = struct.unpack("<II", cpu.mem_read(WIDGET+220, 8))
    visits = tail_trace.count(rt(BYTE_COPY))
    if not allocate:
        assert_equal((pointer, length, visits), (0, 0, 0), "allocation failure cannot copy or set length")
        return {"result": "allocation-failure", "at": loc(end), "steps": len(trace)+len(tail_trace)}
    actual = bytes(cpu.mem_read(DEST, count+1))
    assert_equal((pointer, length, visits, actual), (DEST, count, count, source+b"\0"),
                 "stock widget stores exact writer bytes, then one byte terminator")
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 1, "stock widget string copy returned success")
    assert_equal(bytes(cpu.mem_read(WIDGET, 208)), bytes(widget[:208]),
                 "copy preserves parsed geometry/style and object fields")
    if copied_widget is not None:
        copied_widget.append((bytes(cpu.mem_read(WIDGET, len(widget))), actual))
    return {"result": "copied", "at": loc(end), "resource": resource, "bytes": length,
            "allocator_request": count+1, "native_byte_loop_visits": visits,
            "sha256_with_terminator": hashlib.sha256(actual).hexdigest(),
            "text": actual[:-1].decode("utf-16le"),
            "before_allocator": len(trace), "after_allocator": len(tail_trace)}


def verify(data):
    exact_image(data)
    static = stock(data)
    outputs, source = [], []
    for locale in (3, 15):
        capture = []
        writer = replay(data, locale, LENS_ABSENT, rendered_bytes=capture)
        assert_equal(len(capture), 1, "original row produces a single resource")
        result = copy_to_widget(data, *capture[0])
        assert_equal((result["text"], result["resource"]), (writer["text"], 150),
                     "real writer bytes reach text widget")
        outputs.append({"locale": locale, **result})
        source.append(capture[0])
    return {"image": {"size": SIZE, "sha256": SHA256}, "static": static, "positive": outputs,
            "negative": [copy_to_widget(data, *source[0], subtype=7),
                         copy_to_widget(data, *source[0], allocate=False)],
            "caps": {"seconds_per_slice": WALL_SECONDS, "instructions_per_slice": LIMIT},
            "limits": "Warm input/widget, selected renderer callback body and host-supplied allocation; "
                      "original firmware loads, copies and commits exact bytes. No claim about frame placement, "
                      "dirty update, GPU pixels, LCD presentation or cold startup."}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("firmware", type=Path)
    args = cli.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE+1)), ensure_ascii=False, indent=2))
        except (ValueError, ProbeFault) as exc:
            cli.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
