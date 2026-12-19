#!/usr/bin/env python3
"""Compare original CPU contour staging for the first stock and custom INFO glyphs.

Use the same pinned Unicorn and exact C1.02 B input as the caption comparison.
This replays a split warm CPU path, not receipt by the accelerator or LCD output.
"""

import hashlib
import json
import struct
import sys
from pathlib import Path

import d3300_unicorn_info_lens_draw as lens
from d3300_unicorn_info_caption_compare import BeforeDevice

import probe_glyph_geometry as geom

def geometry_only(data, label):
    profiles = []
    font, evidence = lens.native_layout(data, profiles=profiles)
    case = {**evidence["captions"][-1], "text": label}
    widget, meta, _ = profiles[-1]
    params, style = lens.stock_parameters(data, widget, meta, case["scale_16_16"])
    fixture, windows, *_ = lens.paragraph(data, font, case, params)
    run = BeforeDevice(data, fixture, windows)
    ctx, reg, *_ = run.context()
    run.font_aux(ctx, reg)
    run.select_surface(*style["expanded_renderer_size"])
    font_obj = run.create_glyph_handle(reg)
    image = run.image(*style["expanded_renderer_size"])
    glyph = run.route_glyph(font, label)
    fixture.mem.map(geom.ARENA, bytes(4096), "rw")
    for slot, item in ((8692, 4096), (8696, geom.ARENA), (8800, geom.WORK)):
        fixture.put(geom.CONTEXT + slot, item)
    offset = int(glyph["hif_offset"], 16)
    geom.add_geometry(run)
    cpu, arm, trace = geom.capture(run, offset)
    geometry = geom.describe(cpu, arm, run)
    cpu, arm, trace = geom.capture(run, offset, stop=geom.RETURN)
    stored = geom.stored_path(cpu, int(geometry["path"], 16), run, geometry)
    packed = geom.fill_walk(data, stored)
    address = int(font_obj["gpu_font"], 16)
    run.f.mem.access(address, 20, "r", 0)
    count, capacity, _, _, table = struct.unpack("<5I", cpu.mem_read(address, 20))
    run.f.mem.access(table, 32, "r", 0)
    selector, path, kind, flags, ox, oy, ax, ay = struct.unpack("<4I4f", cpu.mem_read(table, 32))
    advance = struct.unpack_from("<h", font, offset + 4)[0] / 2048
    geom.need((count, capacity, selector, path, kind, flags) ==
              (1, 128, offset, stored[0], 1, 0), "registered native path and selector")
    geom.need((ox, oy, ax, ay) == (0, 0, advance, 0), "registered origin and advance")
    geom.need(cpu.reg_read(arm.UC_ARM_REG_R0) == 0 and
              cpu.reg_read(arm.UC_ARM_REG_SP) == geom.SP, "stock cache constructor returned")
    geom.need(not geom.fill_walk(data, stored, empty=True)["words"], "empty-path control")
    geom.need(struct.unpack("<I", cpu.mem_read(geom.RING + 8, 4))[0] ==
              len(image["queued_words"]), "registration did not stage glyph words")
    return geometry, packed, geom.reference(font, label[0])



def oracle(outline):
    """Build absolute line/quad commands from independently decoded simple HIF outlines."""
    verbs, coords, words = [], [], []
    mode = None
    start = 0

    def emit(state, *xy):
        nonlocal mode
        if mode != state:
            words.extend((0x45018001, state))
            mode = state
        words.append(0x80000000 | len(xy))
        words.extend(struct.unpack(f"<{len(xy)}I", struct.pack(f"<{len(xy)}f", *xy)))

    for end in outline["contour_ends"]:
        points = [(x / 2048, y / 2048) for x, y in outline["points"][start:end + 1]]
        flags = outline["flags"][start:end + 1]
        geom.need(flags[0] == 1, "oracle requires contours with an on-curve first point")
        first = current = points[0]
        verbs.append(2)
        coords.extend(first)
        points.append(first)
        flags.append(1)
        idx = 1
        while idx < len(points):
            if flags[idx]:
                dest = points[idx]
                verbs.append(4)
                coords.extend(dest)
                emit(875, *current, *dest)
                idx += 1
            else:
                geom.need(flags[idx + 1] == 1, "oracle does not support adjacent off-curve points")
                control, dest = points[idx:idx + 2]
                verbs.append(10)
                coords.extend(control + dest)
                emit(880, *current, *control, *dest)
                idx += 2
            current = dest
        verbs.append(0)
        emit(875, *current, *first)
        start = end + 1
    return verbs, coords, tuple(words)


def main():
    with Path(sys.argv[1]).open("rb") as stream:
        data = stream.read(geom.SIZE + 1)
    result = {}
    for case, expected_count in (("Объектив не присоединен", 165), ("D3VO.RU", 134)):
        actual, packed, outline = geometry_only(data, case)
        verbs, coordinates, words = oracle(outline)
        geom.need((actual["commands"], actual["coords"]) == (verbs, coordinates), "independent HIF geometry")
        geom.need(packed["words"] == words and len(words) == expected_count, "exact mixed line/quad encoding")
        result[case[0]] = {
            "hif_selector": outline["glyph_offset"],
            "contour_ends": outline["contour_ends"],
            "quadratics": verbs.count(10),
            "explicit_lines": verbs.count(4),
            "closes": verbs.count(0),
            "staged_words": len(words),
            "staged_sha256_le": hashlib.sha256(struct.pack(f"<{len(words)}I", *words)).hexdigest(),
        }
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} path/to/b860_102.bin")
    main()
