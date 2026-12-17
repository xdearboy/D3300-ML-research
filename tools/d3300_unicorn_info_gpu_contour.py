#!/usr/bin/env python3
"""Follow actual stock INFO rectangle geometry into GPU edge packets."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_background import setup_commands
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_gpu_binding import setup
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_gpu_submit import allocate
from d3300_unicorn_info_lcd_dispatch import RET, arm_jump
from d3300_unicorn_info_rectangle_path import COORDS, PATH, SEGMENTS, exercise

LIMIT, RING_MEM = 2200, 0x2000C000
PATH_CTX, LAST, RING, RING_APERTURE = 0x10128BD4, 0x10128B94, 0x10128B9C, 0x1013DBC0
SELECT, WALK = 0x916146DC, 0x916153B4
FLOAT_GETTER = 0x91614690
LINE_OPCODE, SETUP_WORD = 0x80000004, 0x45018001


def geometry_packets(corners):
    result = [SETUP_WORD, 875]
    for (x, y), (x2, y2) in zip(corners, corners[1:]):
        packed = struct.unpack("<4I", struct.pack("<4f", x, y, x2, y2))
        result += [LINE_OPCODE, *packed]
    return result


def static(data):
    assert_equal(u32(data, 0x916150F8), rt(FLOAT_GETTER), "path float-reader branch literal")
    assert_equal(u32(data, 0x91614578), PATH_CTX, "stock path coordinate state")
    assert_equal(u32(data, 0x9161457C), LAST, "stock edge protocol selector state")
    assert_equal(u32(data, 0x916154DC), 0xE12FFF32, "path parser indirect call")
    return {"selector": loc(SELECT), "float_reader": loc(FLOAT_GETTER), "outline": loc(WALK),
            "real_fill_callsite": arm_jump(data, 0x9161718C, WALK),
            "line_setup": [arm_jump(data, p, 0x9161415C)
                           for p in (0x916155D4, 0x91615630)],
            "coordinate_reader_call": loc(0x916154DC), "ring_store": loc(0x9164F424)}


def compile_edges(data, outline, ring, *, width, height, empty=False, command_memory=RING_MEM):
    # Genuine path, segment, and coordinate buffers from the stock append
    # pipeline. Only temporary cache/ring state and the empty control are host inputs.
    path, segments, coords, _ = outline
    path = bytearray(path)
    nr, nc = struct.unpack_from("<2I", path, 16)
    assert_equal((nr, nc), (5, 5), "verified rectangle path shape")
    if empty:
        struct.pack_into("<2I", path, 16, 0, 0)
    cache = bytearray(152)
    scale, bias = struct.unpack_from("<2f", path, 8)
    struct.pack_into("<2f", cache, 52, scale, bias)
    struct.pack_into("<I", cache, 144, COORDS)
    selector = ((SELECT, 0x9161471C),)
    mem, windows = setup(data, selector, (0x91614578, 0x916150F8))
    mem.map(PATH, path, "r")
    mem.map(PATH_CTX, cache, "rw")
    cpu, _, trace = run_cpu(mem, registers(PATH, thumb=False), rt(SELECT), RET, windows,
                            limit=LIMIT, thumb=False)
    selected = struct.unpack("<I", cpu.mem_read(PATH_CTX+148, 4))[0]
    assert_equal(selected, rt(FLOAT_GETTER), "real path type selects float coordinate callback")
    cache[:] = cpu.mem_read(PATH_CTX, len(cache))

    originals = ((WALK, 0x9161587C), (FLOAT_GETTER, 0x916146DC),
                 (0x916140F0, 0x916141C8), (0x916184F0, 0x91618540),
                 (0x916185A8, 0x916185D8), (0x9164F41C, 0x9164F42C))
    literals = (0x91614578, 0x9161457C, 0x91615100, 0x91617688,
                0x916188FC, 0x91618900, 0x91618908, 0x9164F6C4)
    mem, windows = setup(data, originals, literals)
    mem.map(PATH_CTX, cache, "rw")
    mem.map(PATH, path, "r")
    mem.map(SEGMENTS, segments[:nr], "r")
    mem.map(COORDS, coords[:nc*4], "r")
    mem.map(LAST, bytes(4), "rw")
    mem.map(RING, ring, "rw")
    mem.map(RING_APERTURE, struct.pack("<I", command_memory), "r")
    offset = struct.unpack_from("<I", ring)[0]
    mem.map(command_memory+offset, b"\xCC"*128, "rw")
    cpu, _, walk_trace = run_cpu(mem, registers(PATH, thumb=False), rt(WALK), RET, windows,
                                 limit=LIMIT, thumb=False, vfp=True)
    count, = struct.unpack("<I", cpu.mem_read(RING+8, 4))
    commands = bytes(cpu.mem_read(command_memory+offset, 128))
    a, b = width/2, height/2
    corners = [(-a, -b), (a, -b), (a, b), (-a, b), (-a, -b)]
    expected = [] if empty else geometry_packets(corners)
    assert_equal(count, len(expected), "only the real contour packet words are emitted")
    assert_equal(list(struct.unpack_from(f"<{count}I", commands)), expected, "real edge packet coordinate oracle")
    assert_equal(commands[4*count:], b"\xCC"*(128-4*count), "exact command region only")
    assert_equal(struct.unpack("<I", cpu.mem_read(PATH_CTX+144, 4))[0],
                 COORDS+(0 if empty else nc*4), "original reader consumes exactly registered coordinates")
    return {"selector_steps": len(trace), "outline_steps": len(walk_trace), "size": [width, height],
            "expected_corners": [] if empty else [list(point) for point in corners],
            "words": [h(word) for word in expected]}


def verify(data):
    exact_image(data)
    evidence = static(data)
    shape, _ = setup_commands(data, 0)
    width, height = struct.unpack_from("<2H", shape, 734)
    original = exercise(data, shape)[1]
    tweaked = bytearray(shape)
    struct.pack_into("<H", tweaked, 734, width//2)
    second = exercise(data, tweaked)[1]
    _, ring, _ = allocate(data)
    return {"image": {"size": SIZE, "sha256": SHA256}, "static": evidence,
            "ordinary": compile_edges(data, original, ring, width=width, height=height),
            "controls": {"different_width": compile_edges(data, second, ring, width=width//2, height=height),
                         "empty_path": compile_edges(data, original, ring, width=width, height=height, empty=True)},
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Only CPU tessellation input/graphics packets are observed. No GPU raster or LCD pixel read."}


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
