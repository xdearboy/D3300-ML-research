#!/usr/bin/env python3
"""Verify C1.02 INFO's pure OpenVG-style rectangle geometry, not GPU pixels."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, arm_lit, assert_equal, h, read, thumb_blx_imm, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import rom
from d3300_unicorn_info_background import CACHE, composition_fixture, setup_commands
from d3300_unicorn_info_descriptor import COPY, origin, rt
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import RET, arm_jump, make

LIMIT = 1600
VG_GLOBAL, VG_CTX, REGISTRY = 0x101273F4, 0x20007000, 0x20007800
PATH, SEGMENTS, COORDS = 0x20008020, 0x20008100, 0x20008200
COPY_FRAGMENT, COPY_DEST = 0x915A926C, 0x90274BBC
START, STOP = 0x9163D118, 0x91600F9E
DRAW, DRAW_END = 0x91625FA4, 0x91616D88
GPU_COMMANDS, GPU_MMIO = 0x20009000, 0x31000000

GRAPHICS = (
    (0x91600F4A, 0x91600F9E), (0x91623A20, 0x91623A74),
    (0x91639518, 0x91639708), (0x916397B0, 0x916397B8), (0x916397FC, 0x91639834),
    (0x91639CCC, 0x91639CFC), (0x91639E60, 0x91639E6C), (0x91639EAC, 0x91639EB4),
    (0x91625730, 0x91625790), (0x91642D4C, 0x91642D74), (0x9164C734, 0x9164C754),
    (0x9165D570, 0x9165D608), (0x91623988, 0x916239B4), (0x9165D29C, 0x9165D428),
    (0x916245E8, 0x91624650), (0x916246FC, 0x91624730), (0x9164C7B0, 0x9164C8A8),
    (0x9162474C, 0x916247B4), (0x91624860, 0x91624894), (0x91625968, 0x91625A04),
    (0x9164C71C, 0x9164C724), (0x9164D180, 0x9164D2CC),
)
GRAPHICS_LITERALS = (0x91623E2C, 0x91625234, 0x91639834, 0x916248B0, 0x9165D774, 0x9164DE90, 0x9164DE88)
ROM_TABLES = ((0x100DFAF4, 13), (0x100DFB1C, 16), (0x100EF8B2, 5))


def prerequisites(data):
    for pc, target in ((0x91600F46, 0x91623A20), (0x91600F68, 0x91625730), (0x91600F96, 0x9165D570)):
        assert_equal(thumb_blx_imm(data, pc), target, "confirmed Thumb to A32 graphics call")
    assert_equal(arm_lit(data, 0x9164D188, 2), 0x100DFAF4, "path-segment argument count table")
    assert_equal(arm_lit(data, 0x9164D21C, 10), 0x100DFB1C, "path coordinate format table")
    assert_equal(arm_lit(data, 0x9165D5C4, 2), 0x100EF8B2, "real rectangle segment sequence")
    # The relative branch at runtime enters the independent kernel copy.
    # Disassembling at the source ROM address alone would name the next veneer.
    memcpy_rom = rom(rt(COPY_FRAGMENT))
    assert_equal((u32(data, memcpy_rom), u32(data, memcpy_rom+4)), (0xE51FF004, COPY_DEST),
                 "cross-copy branch reaches the A32 libc copy routine")
    return {"clear": arm_jump(data, 0x9162576C, 0x9164C734),
            "shape": arm_jump(data, 0x9165D5D8, 0x9165D29C),
            "append": [arm_jump(data, 0x9165D378, 0x91625968), arm_jump(data, 0x916259DC, 0x9164D180)],
            "memcpy": {"rom": loc(memcpy_rom), "runtime": h(rt(COPY_FRAGMENT)), "target": loc(COPY_DEST)}}


def exercise(data, obj, *, in_cache=False):
    w, height = struct.unpack_from("<2H", obj, 734)
    cache = bytearray(96)
    cache[32] = 2
    struct.pack_into("<3I", cache, 64, w if in_cache else 0, height if in_cache else 0, PATH)
    mem, windows, regs = composition_fixture(data, obj, cache=cache)
    for lo, hi in GRAPHICS:
        mem.map(rt(lo), read(data, lo, hi-lo), "x")
    for addr in GRAPHICS_LITERALS:
        mem.map(rt(addr), read(data, addr, 4), "r")
    for address, n in ROM_TABLES:
        mem.map(address, read(data, origin(address, COPY), n), "r")
    libc = ((0x90274B08, 0x90274B6C), (COPY_DEST, 0x90274C44))
    for lo, hi in libc:
        mem.map(lo, read(data, lo, hi-lo), "x")
    veneer = rt(COPY_FRAGMENT)
    mem.map(veneer, read(data, rom(veneer), 4), "x")
    mem.map(veneer+4, read(data, rom(veneer)+4, 4), "r")
    windows += (*libc, (veneer, veneer+4), *((rt(lo), rt(hi)) for lo, hi in GRAPHICS))
    globals_block = struct.pack("<3I", 0, 0, VG_CTX)
    mem.map(VG_GLOBAL, globals_block, "r")
    vg = bytearray(1256)
    struct.pack_into("<I", vg, 1120, REGISTRY)
    struct.pack_into("<I", vg, 1240, 1)  # initial transform enabled: stock opaque draw must turn it off
    mem.map(VG_CTX, vg, "rw")
    idx = (PATH >> 4) & 127
    mem.map(REGISTRY+1024+4*idx, struct.pack("<I", PATH), "r")
    path = bytearray(84)
    struct.pack_into("<2I2f", path, 0, 0, 3, 1.0, 0.0)  # standard float path, unit scale/zero bias
    struct.pack_into("<2I", path, 28, COORDS, SEGMENTS)
    struct.pack_into("<2I", path, 64, 16, 32)
    mem.map(PATH, path, "rw")
    mem.map(SEGMENTS, b"\xCC"*16, "rw")
    mem.map(COORDS, b"\xCC"*32, "rw")
    cpu, _, trace = run_cpu(mem, regs, rt(START), rt(STOP), windows,
                           thumb=False, vfp=True, limit=LIMIT)
    response = bytes(cpu.mem_read(PATH, 84))
    nseg, ncoord = struct.unpack_from("<2I", response, 16)
    assert_equal(struct.unpack("<I", cpu.mem_read(VG_CTX+1240, 4))[0], 0, "real color-transform flag")
    assert_equal(struct.unpack("<I", cpu.mem_read(VG_CTX+196, 4))[0], 8193, "real renderer blend parameter")
    assert_equal(struct.unpack("<2I", cpu.mem_read(CACHE+64, 8)), (w, height), "stored geometry dimensions")
    if in_cache:
        assert_equal((nseg, ncoord), (0, 0), "matching dimensions do not rebuild path")
        assert_equal(bytes(cpu.mem_read(SEGMENTS, 16)), b"\xCC"*16, "control has no geometry writes")
        return {"instructions": len(trace), "result": "cached geometry skips primitive append"}, None
    assert_equal((nseg, ncoord), (5, 5), "exact sizes from original path append")
    segments = bytes(cpu.mem_read(SEGMENTS, 16))
    coord_data = bytes(cpu.mem_read(COORDS, 32))
    assert_equal(segments[:nseg], bytes((2, 6, 8, 6, 0)), "MOVE_TO, HLINE_TO, VLINE_TO, HLINE_TO, CLOSE_PATH")
    expected = (-w/2, -height/2, w/2, height/2, -w/2)
    points = struct.unpack_from("<5f", coord_data)
    assert_equal(points, expected, "independent rectangle coordinate oracle")
    assert_equal(segments[nseg:] + coord_data[ncoord*4:], b"\xCC"*23, "writes never cross exact payload")
    return ({"instructions": len(trace), "segments": list(segments[:nseg]), "coordinates": list(points),
             "logical_shape": [w, height], "stop_before": h(rt(STOP))},
            (response, segments, coord_data, bytes(cpu.mem_read(VG_CTX, 1256))))


def begin_draw_backend(data, geometry, *, registered=True, capacity=8):
    """Pass the real emitted path into the original draw ABI in a second warm run."""
    assert_equal(thumb_blx_imm(data, 0x916010D0), DRAW, "known later draw wrapper call")
    original = ((DRAW, 0x91626020), (0x91642D4C, 0x91642D74), (0x91616D08, DRAW_END),
                (0x9161BF34, 0x9161BFEC), (0x9161B84C, 0x9161B87C),
                (0x9161B9AC, 0x9161B9B4), (0x9161BA40, 0x9161BA54), (0x91643530, 0x91643544),
                (0x9164365C, 0x91643660), (0x91641684, 0x91641690),
                (0x916185A8, 0x916185D8), (0x91618520, 0x91618540), (0x916184F0, 0x91618520),
                (0x9164F41C, 0x9164F42C), (0x91613764, 0x91613774), (0x9164F74C, 0x9164F764))
    literals = (0x91625234, 0x91616C04, 0x91616C08, 0x91617678, 0x9161767C, 0x9161C8B4, 0x9161AA34, 0x91643B0C,
                0x91618908, 0x91617688, 0x91618900, 0x916188FC, 0x9164F6C4, 0x9164F764)
    mem = make(data, ())
    for lo, hi in original:
        mem.map(rt(lo), read(data, lo, hi-lo), "x")
    for at in literals:
        mem.map(rt(at), read(data, at, 4), "r")
    windows = tuple((rt(lo), rt(hi)) for lo, hi in original)
    mem.map(VG_GLOBAL, struct.pack("<3I", 0, 1, VG_CTX), "r")
    path, segments, coords, vg_ctx = geometry
    vg = bytearray(vg_ctx)
    struct.pack_into("<I", vg, 36, 4)  # pending transform, the state set by stock affine helpers
    struct.pack_into("<I", vg, 1120, REGISTRY)
    mem.map(VG_CTX, vg, "rw")
    mem.map(PATH, path, "r")
    mem.map(SEGMENTS, segments, "r")
    mem.map(COORDS, coords, "r")
    mem.map(REGISTRY+1024+4*((PATH>>4)&127), struct.pack("<I", PATH if registered else 0), "r")
    mem.map(0x10138C9C, struct.pack("<I", 1), "r")  # no other pending resource batch in this fixture
    mem.map(GPU_COMMANDS, b"\xCC"*32, "rw")
    mem.map(0x1013DBBC, struct.pack("<2I", GPU_MMIO, GPU_COMMANDS), "r")
    # The ring globals reside within the shared structure; initialize them in
    # the same host region, not as overlapping virtual machine allocations.
    state = bytearray(180)
    for at, value in ((0x10128B30, VG_CTX), (0x10128BBC, 0), (0x10128B9C, 0),
                      (0x10128BA0, capacity), (0x10128BA4, 0)):
        struct.pack_into("<I", state, at-0x10128B20, value)
    mem.map(0x10128B20, state, "rw")
    regs = registers(PATH, 2, thumb=False)
    if capacity < 2:
        try:
            run_cpu(mem, regs, rt(DRAW), rt(DRAW_END), windows, thumb=False, vfp=True, limit=LIMIT)
        except ProbeFault as exc:
            if h(GPU_MMIO+32) not in str(exc) or h(rt(0x9164F754)) not in str(exc):
                raise
            return {"fault": str(exc), "meaning": "stock submission polls offset 0x20; device not modeled"}
        raise ProbeFault("GPU submission continued without a modeled device")
    end = rt(DRAW_END) if registered else RET
    cpu, _, trace = run_cpu(mem, regs, rt(DRAW), end, windows, thumb=False, vfp=True, limit=LIMIT)
    results = bytes(cpu.mem_read(GPU_COMMANDS, 32))
    error = struct.unpack("<I", cpu.mem_read(VG_CTX+1112, 4))[0]
    if not registered:
        assert_equal(results, b"\xCC"*32, "unregistered path reaches no GPU command memory")
        assert_equal(error, 0x1000, "stock bad handle error")
        return {"instructions": len(trace), "error": h(error)}
    assert_equal(error, 0, "registered path is accepted by the stock draw ABI")
    words = struct.unpack_from("<2I", results)
    assert_equal(words, (0x4501C001, 0), "stock initial draw command word and value")
    assert_equal(results[8:], b"\xCC"*24, "writes only two command words")
    assert_equal(struct.unpack("<I", cpu.mem_read(0x10128BA4, 4))[0], 2, "stock GPU command append index")
    return {"instructions": len(trace), "command_words": [h(w) for w in words], "stop_before": h(end)}


def verify(data):
    exact_image(data)
    stock = prerequisites(data)
    obj, _ = setup_commands(data, 0)
    primitive, geometry = exercise(data, obj)
    return {"image": {"size": SIZE, "sha256": SHA256}, "stock": stock, "primitive": primitive,
            "negative_cached": exercise(data, obj, in_cache=True)[0],
            "begin_draw": begin_draw_backend(data, geometry),
            "negative_bad_handle": begin_draw_backend(data, geometry, registered=False),
            "device_boundary": begin_draw_backend(data, geometry, capacity=1),
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "A warm registered path and its declared pure RAM buffers are the fixture. A separate run "
                      "hands real generated geometry to the original draw ABI with a seeded graphics context. "
                      "It stages initial graphics commands only; no real device, raster or scanout is modeled."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    try:
        with args.firmware.open("rb") as f:
            print(json.dumps(verify(f.read(SIZE+1)), indent=2))
    except (ValueError, ProbeFault) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
