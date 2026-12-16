#!/usr/bin/env python3
"""Deserialize the original D3300 INFO warning's actual widget layout record."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import COPY, origin, rt
from d3300_unicorn_info_lcd_dispatch import RET, SP, make, thumb_jump
from d3300_unicorn_info_lens_widget import copy_to_widget
from d3300_unicorn_info_lens_writer import LENS_ABSENT, fixed, replay

READER, WIDGET, TYPES, CLASSINFO = (0x20004000 + 4096*i for i in range(4))
READER_INIT, READER_TABLE = 0x916431DC, 0x9166A8B0
TYPE8_REG, NATIVE_PARSER = 0x915D298E, 0x915CA0DC
AFTER_NAME, FINISH = 0x915CA102, 0x915CA128
LIMIT = 5500
WARNING = (0x90B8FDF6, b"TXT_Err_Popup", 158)
GUIDE = (0x90B9250C, b"TXT_Guide", 228)


def fixture(data, windows, words=()):
    mem = make(data, (), ())
    for a, b in windows:
        mem.map(rt(a), read(data, a, b-a), "x")
    for a, length in words:
        mem.map(rt(a), read(data, a, length), "r")
    return mem, tuple((rt(a), rt(b)) for a, b in windows)


def register_type(data):
    windows = ((TYPE8_REG, 0x915D29A8), (0x915D28C0, 0x915D28EA),
               (0x915CA95A, 0x915CA99C), (0x9162EAA2, 0x9162EAA6), (0x9162C34A, 0x9162C3D8),
               (0x9160BBFA, 0x9160BBFE), (0x9161FB08, 0x9161FB3A), (0x915D2020, 0x915D207A),
               (0x915CA7C4, 0x915CA7EC))
    mem, code = fixture(data, windows, ((0x915D2D3C, 12),))
    mem.map(TYPES, bytes(16*8), "rw")
    mem.map(CLASSINFO, bytes(168), "rw")
    regs = [0]*15
    regs[4], regs[5], regs[13], regs[14] = TYPES, CLASSINFO-168, SP, RET|1
    cpu, arm, trace = run_cpu(mem, regs, rt(TYPE8_REG), rt(0x915D29A8), code, vfp=True, limit=LIMIT)
    assert_equal(struct.unpack("<4I", cpu.mem_read(TYPES+112, 16)),
                 (CLASSINFO, 300, rt(0x915CA900)|1, rt(0x915CA958)|1), "native type-8 class registration")
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 1, "stock registration success")
    callback = struct.unpack("<I", cpu.mem_read(CLASSINFO+8, 4))[0]
    assert_equal(callback, rt(NATIVE_PARSER)|1, "stock type-8 class deserializer")
    return {"registration": loc(TYPE8_REG), "object_size": 300, "callback": loc(NATIVE_PARSER),
            "ram_callback": h(callback), "instructions": len(trace)}


def reader(data, content, count):
    ws = ((READER_INIT, 0x916431FC),)
    mem, code = fixture(data, ws, ((0x91643390, 4),))
    mem.map(READER, bytes(16), "rw")
    regs = [READER, content, count] + [0]*10 + [SP, RET]
    cpu, _, trace = run_cpu(mem, regs, rt(READER_INIT), RET, code, thumb=False, limit=LIMIT)
    state = bytes(cpu.mem_read(READER, 16))
    assert_equal(struct.unpack("<4I", state), (rt(READER_TABLE), content, content+count, 0),
                 "real binary reader initialization")
    return state, len(trace)


def parse(data, row, *, short=False, parsed_widget=None):
    name_at, name, identity = row
    prefix = struct.unpack("<3I", read(data, name_at-12, 12))
    assert_equal(prefix, (8, identity, len(name)), "type, serial id and exact name prefix")
    assert_equal(read(data, name_at, len(name)), name, "exact named ROM widget")
    at = name_at + len(name)
    assert_equal(read(data, at+116, 12), bytes(12), "stock text template has three empty string fields")
    # This C1.02 class instance has no variable strings in the numeric body.
    # Restrict reads to precisely this serializer's record. Truncating a word
    # at the end is a control: the original reader must set its overflow flag.
    size = 124 if short else 128
    state, init_steps = reader(data, at, size)
    ws = ((AFTER_NAME, 0x915CA12A), (0x9161FE72, 0x9161FF22),
          (0x9161F8DE, 0x9161F8E2), (0x91631FA8, 0x91631FBC), (0x91631FE8, 0x91631FEC),
          (0x91631FA4, 0x91631FA8), (0x9162EB9E, 0x9162EBA8), (0x915D20AC, 0x915D2162),
          (0x915C9FEC, NATIVE_PARSER), (0x915C9F9A, 0x915C9F9E),
          (0x9162D694, 0x9162D6A2), (0x9162D6B6, 0x9162D6C2), (0x9162D6E6, 0x9162D6EA),
          (0x9162D586, 0x9162D58A), (0x916431FC, 0x91643388))
    mem, code = fixture(data, ws, ((READER_TABLE, 24),))
    mem.map(at, read(data, at, size), "r")
    mem.map(READER, state, "rw")
    widget = bytearray(300)
    struct.pack_into("<II", widget, 36, 8, identity)
    mem.map(WIDGET, widget, "rw")
    regs = [0]*15
    regs[4], regs[5], regs[13], regs[14] = WIDGET, READER, SP, RET|1
    cpu, arm, trace = run_cpu(mem, regs, rt(AFTER_NAME), rt(FINISH), code, limit=LIMIT)
    cursor, end, overflow = struct.unpack("<3I", cpu.mem_read(READER+4, 12))
    assert_equal((cursor, end, overflow), (at+size, at+size, int(short)),
                 "strict reader exhaustion or expected overflow")
    result = {"name": name.decode(), "id": identity, "record": loc(name_at-12), "body": loc(at),
              "reader_consumed": cursor-at, "reader_overflow": bool(overflow),
              "reader_init_instructions": init_steps, "instructions": len(trace)}
    if not short:
        stage = bytes(cpu.mem_read(WIDGET, len(widget)))
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 1, "original widget parser success")
        result["fields_72_76"] = list(struct.unpack_from("<2i", stage, 72))
        result["fields_116_120"] = list(struct.unpack_from("<2i", stage, 116))
        result["style_168"] = list(struct.unpack_from("<6I", stage, 168))
        result["next_record"] = loc(cursor)
        if parsed_widget is not None:
            parsed_widget.append(stage)
    return result


def verify(data):
    exact_image(data)
    fixed(data, 0x915D29A0, "04f17000", "catalog writes slot +112, type 8")
    assert_equal(u32(data, 0x91643390), rt(READER_TABLE), "real reader table")
    assert_equal(origin(rt(READER_TABLE), COPY), READER_TABLE, "verified ROM backing")
    assert_equal(struct.unpack("<6I", read(data, READER_TABLE, 24)), tuple(
        rt(a) for a in (0x916431FC, 0x9164323C, 0x91643290, 0x91643304, 0x9164335C, 0x91643388)),
        "native little-endian stream operations")
    cls = register_type(data)
    paths = [thumb_jump(data, at, target) for at, target in ((0x915CA106, 0x9161FE72),
             (0x915CA112, 0x915D20AC), (0x915CA11E, 0x915C9FEC))]
    parsed, rendered = [], []
    warning = parse(data, WARNING, parsed_widget=parsed)
    assert_equal((warning["fields_72_76"], warning["fields_116_120"]),
                 ([-214, -190], [416, 40]), "original INFO warning record numeric geometry")
    assert_equal(struct.unpack("<3I", read(data, 0x90B8FE83, 12)), (6, 159, 15), "next exact asset record")
    assert_equal(read(data, 0x90B8FE8F, 15), b"IMG_Exclamation", "record boundary confirmed by next icon")
    guide = parse(data, GUIDE)
    assert_equal((guide["fields_72_76"], guide["fields_116_120"]), ([-110, -194], [420, 40]),
                 "separate real guide text widget control")
    replay(data, 15, LENS_ABSENT, rendered_bytes=rendered)
    text_in_parsed_widget = copy_to_widget(data, *rendered[0], widget_state=parsed[0])
    assert_equal(text_in_parsed_widget["native_byte_loop_visits"], 46, "stock text lands in the parsed warning widget")
    return {"image": {"size": SIZE, "sha256": SHA256}, "class": cls, "calls": paths,
            "warning": warning, "guide_control": guide, "truncated_control": parse(data, WARNING, short=True),
            "text_in_parsed_widget": text_in_parsed_widget,
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Stock widget-class registration and real per-record serialization. "
                      "The already-selected type/name header and ancestor scene state are fixtures; "
                      "local geometry is not screen coordinates or proof of final pixels."}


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
