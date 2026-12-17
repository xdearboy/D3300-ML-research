#!/usr/bin/env python3
"""Trace stock first Russian warning glyph into OpenVG geometry, without devices."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, h, read, u32
from d3300_thumb_caption_probe import ProbeFault
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import rom as kernel_rom
from d3300_unicorn_hif_glyph import CONTEXT, RETURN, SP, WORK, rom, rt
from d3300_unicorn_hif_glyph import reference
from d3300_unicorn_info_gpu_submit import RING, machinery, submit
from d3300_unicorn_info_gpu_command_pool import COMMAND_BASE, SLOT_BYTES
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_gpu_contour import FLOAT_GETTER, LAST, PATH_CTX, RING_APERTURE, SELECT, WALK
from d3300_unicorn_info_gpu_binding import setup
from d3300_unicorn_info_lcd_dispatch import RET
from d3300_unicorn_info_lens_align import paragraph, stock_parameters
from d3300_unicorn_info_lens_draw import Run
from d3300_unicorn_info_lens_line import native_layout
from d3300_unicorn_info_rectangle_path import COPY_DEST

CACHE = 0x915CF93C
APPEND = 0x91625968
ARENA = 0x20011000
CAP = 70000
SECONDS = 1


def need(condition, why):
    if not condition:
        raise ProbeFault(why)


def prepare(data):
    profiles = []
    font, output = native_layout(data, profiles=profiles)
    case = output["captions"][-1]
    w, m, _ = profiles[-1]
    params, style = stock_parameters(data, w, m, case["scale_16_16"])
    f, windows, _, _ = paragraph(data, font, case, params)
    run = Run(data, f, windows)
    ctx, reg, _, _ = run.context()
    run.font_aux(ctx, reg)
    run.select_surface(*style["expanded_renderer_size"])
    font_obj = run.create_glyph_handle(reg)
    image = run.image(*style["expanded_renderer_size"])
    glyph = run.route_glyph(font, case["text"])
    # Reserve only the verified stock font contour scratch layout. No glyph
    # pixels, pbuffer-current flag, GPU status or interrupt are synthesized here.
    f.mem.map(ARENA, bytes(4096), "rw")
    for slot, item in ((8692, 4096), (8696, ARENA), (8800, WORK)):
        f.put(CONTEXT+slot, item)
    return run, glyph, font, font_obj, image


def add_geometry(run):
    for a, b in (
        (0x915CF93C, 0x915CFB0A), (0x915CF48A, 0x915CF50E), (0x915CF51A, 0x915CF5E2),
        (0x915CD06C, 0x915CD09C), (0x915C7204, 0x915C720C), (0x915C880C, 0x915C8B64),
        (0x915CBABC, 0x915CBB14), (0x91625668, 0x91625730),
        (0x9164C5F8, 0x9164C734), (0x91643040, 0x91643138), (0x9161B474, 0x9161B4F0),
        (0x91625968, 0x91625A04), (0x91642D4C, 0x91642D74), (0x9164D180, 0x9164D2CC),
        (0x91627624, 0x91627710), (0x91642CD4, 0x91642CFC),
        (0x916411B8, 0x916412CC), (0x91641498, 0x916414C8), (0x9164C754, 0x9164C764),
        (0x91625790, 0x916257F8),
    ):
        run.code(a, b)
    for a, n in ((0x915CF900, 8), (0x915CF8FC, 4), (0x91625234, 4), (0x9161B718, 4),
                 (0x9164DE88, 4), (0x9164DE90, 4)):
        try:
            run.f.mem.access(rt(a), n, "r", 0)
        except ProbeFault:
            run.literal(a, n)
    for ptr, n in ((0x100DFAF4, 13), (0x100DFB1C, 16)):
        run.f.mem.map(ptr, read(run.data, rom(ptr), n), "r")
    for lo, hi in ((0x90274B08, 0x90274B6C), (COPY_DEST, 0x90274C44)):
        run.code(lo, hi, gui=False)
    veneer = rt(0x915A926C)
    actual = kernel_rom(veneer)
    need(u32(run.data, actual+4) == COPY_DEST, "stock memcpy trampoline")
    run.f.mem.map(veneer, read(run.data, actual, 4), "x")
    run.f.mem.map(veneer+4, read(run.data, actual+4, 4), "r")
    run.windows.append((veneer, veneer+4))


def capture(run, offset, stop=APPEND):
    regs = [CONTEXT, offset]+[0]*11+[SP, RETURN|1]
    cpu, arm, trace = run_cpu(run.f.mem, regs, rt(CACHE), RETURN if stop == RETURN else rt(stop), tuple(run.windows),
                              limit=CAP, wall_seconds=SECONDS, vfp=True)
    return cpu, arm, trace


def describe(cpu, arm, run):
    handle, count, types, xy = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4)]
    need(0 < count <= 32, "bounded glyph segment range")
    run.f.mem.access(types, count, "r", 0)
    commands = list(cpu.mem_read(types, count))
    pairs = {0: 0, 2: 1, 4: 1, 10: 2}
    need(all(n in pairs for n in commands), "unexpected path segment")
    ncoords = 2*sum(pairs[n] for n in commands)
    run.f.mem.access(xy, ncoords*4, "r", 0)
    coords = list(struct.unpack(f"<{ncoords}f", cpu.mem_read(xy, ncoords*4)))
    return {"path": h(handle), "commands": commands, "coords": coords}


def oracle(outline):
    """Independent alternating on-curve/control data and circular endpoints."""
    commands, vals, words = [], [], []
    last_kind = None
    first = 0
    for end in outline["contour_ends"]:
        pts = [(x/2048.0, y/2048.0) for x, y in outline["points"][first:end+1]]
        flags = outline["flags"][first:end+1]
        need(flags == [value for _ in range(len(pts)//2) for value in (1, 0)],
             "oracle only models closed alternating quadratic contours")
        commands.append(2)
        vals.extend(pts[0])
        now = pts[0]
        for i in range(1, len(pts), 2):
            control = pts[i]
            dest = pts[(i+1)%len(pts)]
            commands.append(10)
            vals.extend(control+dest)
            if last_kind != "quad":
                words.extend((0x45018001, 880))
                last_kind = "quad"
            words.append(0x80000006)
            words.extend(struct.unpack("<6I", struct.pack("<6f", *(now+control+dest))))
            now = dest
        commands.append(0)
        if last_kind != "close":
            words.extend((0x45018001, 875))
            last_kind = "close"
        words.append(0x80000004)
        words.extend(struct.unpack("<4I", struct.pack("<4f", *(now+pts[0]))))
        first = end+1
    return commands, vals, words


def stored_path(cpu, path, run, expected):
    run.f.mem.access(path, 84, "r", 0)
    obj = bytes(cpu.mem_read(path, 84))
    count, ncoords = struct.unpack_from("<2I", obj, 16)
    coords, segs = struct.unpack_from("<2I", obj, 28)
    run.f.mem.access(coords, ncoords*4, "r", 0)
    run.f.mem.access(segs, count, "r", 0)
    actual_segments = bytes(cpu.mem_read(segs, count))
    actual_coordinates = bytes(cpu.mem_read(coords, ncoords*4))
    need((list(actual_segments), list(struct.unpack(f"<{ncoords}f", actual_coordinates))) ==
         (expected["commands"], expected["coords"]), "native append saves exact measured vectors")
    return path, obj, coords, actual_coordinates, segs, actual_segments


def fill_walk(data, geometry, *, empty=False):
    path, obj, coords, coord_bytes, segs, seg_bytes = geometry
    if empty:
        obj = obj[:16]+bytes(8)+obj[24:]
    cache = bytearray(152)
    scale, bias = struct.unpack_from("<2f", obj, 8)
    struct.pack_into("<2f", cache, 52, scale, bias)
    struct.pack_into("<I", cache, 144, coords)
    mem, windows = setup(data, ((SELECT, 0x9161471C),), (0x91614578, 0x916150F8))
    mem.map(path, obj, "r")
    mem.map(PATH_CTX, cache, "rw")
    cpu, _, selected = run_cpu(mem, registers(path, thumb=False), rt(SELECT), RET, windows,
                               limit=CAP, thumb=False)
    cache = bytes(cpu.mem_read(PATH_CTX, len(cache)))
    need(struct.unpack_from("<I", cache, 148)[0] == rt(FLOAT_GETTER), "stock selects float reader")
    code = ((WALK, 0x9161587C), (FLOAT_GETTER, 0x916146DC), (0x916140F0, 0x9161424C),
            (0x916184F0, 0x91618540), (0x916185A8, 0x916185D8), (0x9164F41C, 0x9164F42C))
    literals = (0x91614578, 0x9161457C, 0x91615100, 0x91617688,
                0x916188FC, 0x91618900, 0x91618908, 0x9164F6C4)
    mem, windows = setup(data, code, literals)
    for address, payload, mode in (
        (PATH_CTX, cache, "rw"), (path, obj, "r"), (segs, seg_bytes, "r"), (coords, coord_bytes, "r"),
        (LAST, bytes(4), "rw"), (RING_APERTURE, bytes(4), "r"),
        (RING, struct.pack("<4I", COMMAND_BASE, SLOT_BYTES//4, 0, 0), "rw"),
        (COMMAND_BASE, b"\xCC"*SLOT_BYTES, "rw"),
    ):
        mem.map(address, payload, mode)
    cpu, _, traced = run_cpu(mem, registers(path, thumb=False), rt(WALK), RET, windows, limit=CAP,
                             thumb=False, vfp=True, wall_seconds=SECONDS)
    count = struct.unpack("<I", cpu.mem_read(RING+8, 4))[0]
    need((count == 0 if empty else 0 < count <= SLOT_BYTES//4), "ring word count within exact host slot")
    stream = bytes(cpu.mem_read(COMMAND_BASE, SLOT_BYTES))
    need(stream[count*4:] == b"\xCC"*(SLOT_BYTES-count*4), "byte guards after the glyph commands unchanged")
    after_pos = struct.unpack("<I", cpu.mem_read(PATH_CTX+144, 4))[0]
    need(after_pos == coords + (0 if empty else len(coord_bytes)), "exact float path consumption")
    return {"words": struct.unpack(f"<{count}I", stream[:count*4]),
            "native_fill_walk_steps": len(traced), "selector_steps": len(selected)}


def submit_boundary(data, image, words):
    aperture = 0xA1100000
    code = ((0x916185D8, 0x916185EC), (0x91613764, 0x91613774), (0x9164F74C, 0x9164F764))
    mem, windows = machinery(data, code, (0x91617688, 0x9164F764))
    ring = struct.pack("<4I", COMMAND_BASE, SLOT_BYTES//4, len(words), 0)
    mem.map(RING, ring, "r")
    mem.map(0x1013DBBC, struct.pack("<I", aperture), "r")
    try:
        run_cpu(mem, registers(thumb=False), rt(code[0][0]), RET, windows, limit=256, thumb=False)
    except ProbeFault as exc:
        need(str(exc) == f"unmapped/protected memory at 0xA1100020 (4 bytes), PC={h(rt(0x9164F754))}",
             "expected only the real unmodeled GPU status read to block stock submit")
    else:
        raise ProbeFault("submission passed an unmodeled GPU")
    slots = struct.pack("<3I", *(int(slot, 16) for slot in image["command_slots"]))
    captured = submit(data, slots, ring, words, aperture=aperture, command_memory=0)
    return {"blocked_mmio": h(aperture+32), "status_instruction": loc(0x9164F754),
            "separate_ready_fixture": captured["writes"], "no_device_work": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stock", type=Path)
    args = p.parse_args()
    with args.stock.open("rb") as stream:
        data = stream.read(SIZE+1)
    run, glyph, font, font_obj, image = prepare(data)
    offset = int(glyph["hif_offset"], 16)
    add_geometry(run)
    cpu, arm, trace = capture(run, offset)
    geometry = describe(cpu, arm, run)
    append_steps = len(trace)
    outline = reference(font, chr(glyph["text_unit"]))
    commands, coords, words = oracle(outline)
    need((geometry["commands"], geometry["coords"]) == (commands, coords),
         "entire original append equals independent HIF contour oracle")
    cpu, arm, trace = capture(run, offset, stop=RETURN)
    address = int(font_obj["gpu_font"], 16)
    run.f.mem.access(address, 20, "r", 0)
    count, capacity, _, _, table = struct.unpack("<5I", cpu.mem_read(address, 20))
    run.f.mem.access(table, 32, "r", 0)
    glyph_index, path, kind, flags, ox, oy, ax, ay = struct.unpack("<4I4f", cpu.mem_read(table, 32))
    need((count, capacity, glyph_index, h(path), kind, flags) ==
         (1, 128, offset, geometry["path"], 1, 0), "original registration retains genuine exact path")
    advance = struct.unpack_from("<h", font, offset+4)[0]/2048.0
    need((ox, oy, ax, ay) == (0.0, 0.0, advance, 0.0), "registered origin and HIF advance")
    need(cpu.reg_read(arm.UC_ARM_REG_R0) == 0 and cpu.reg_read(arm.UC_ARM_REG_SP) == SP,
         "stock cache constructor returned success with balanced stack")
    pixels_at, image_bytes = int(image["ram"], 16), image["pitch"]*image["height"]
    run.f.mem.access(pixels_at, image_bytes, "r", 0)
    need(bytes(cpu.mem_read(pixels_at, image_bytes)) == b"\xA5"*image_bytes,
         "stock registration leaves the unmodeled aggregate at its initial fill")
    need(struct.unpack("<I", cpu.mem_read(RING+8, 4))[0] == len(image["queued_words"]),
         "font registration added no image-clear or glyph packets; native walker is a separate slice")
    stored = stored_path(cpu, path, run, geometry)
    packed = fill_walk(data, stored)
    need(packed["words"] == tuple(words) and len(words) == 165, "complete native vertex words match independent oracle")
    empty = fill_walk(data, stored, empty=True)
    need(not empty["words"], "empty path emits no GPU words")
    submission = submit_boundary(data, image, tuple(words))
    print(json.dumps({
        "stock_b": {"sha256": SHA256, "size": SIZE}, "glyph_route": glyph,
        "first_append": {**geometry, "entry": loc(APPEND), "steps": append_steps,
                         "independent_contour_ends": outline["contour_ends"]},
        "registration": {"entry": loc(0x91627624), "font": h(address), "path": h(path), "kind": kind,
                         "capacity": capacity, "origin": [ox, oy], "advance": [ax, ay],
                         "glyph_selector": h(glyph_index), "steps": len(trace)},
        "vertex_stream": {"walker": loc(WALK), "quadratic_writer": loc(0x916141C8),
                          "ring_slot": h(COMMAND_BASE), "word_count": len(words),
                          "quadratics": words.count(0x80000006), "closing_lines": words.count(0x80000004),
                          **packed, "words": [h(word) for word in words],
                          "sha256_le": hashlib.sha256(struct.pack(f"<{len(words)}I", *words)).hexdigest()},
        "empty_control": empty, "submission": submission,
        "bounds": {"max_instructions_per_glyph_slice": CAP, "max_seconds_per_glyph_slice": SECONDS,
                   "pbuffer_current": False, "device_executed": False, "pixels_produced": False}
    }, indent=2))


if __name__ == "__main__":
    main()
