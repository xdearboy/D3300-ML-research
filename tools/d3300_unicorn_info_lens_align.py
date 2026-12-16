#!/usr/bin/env python3
"""Compute the actual stock warning style and observe its native line matrix."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, read
from d3300_thumb_caption_probe import ProbeFault
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_hif_glyph import CONTEXT, RETURN, SP as LINE_SP, rt
from d3300_unicorn_info_lcd_dispatch import RET, SP
from d3300_unicorn_info_lens_layout import WIDGET, fixture
from d3300_unicorn_info_lens_line import TEXT, LineFixture, compose, native_layout, png

STYLE, META, RENDER, PARAM, POSITION = (0x20030000+4096*n for n in range(5))
STYLE_LIMIT, LINE_LIMIT, SECONDS = 3500, 120000, 0.9


def stock_parameters(data, widget, frame, scale):
    windows = ((0x915D2232, 0x915D224A), (0x915D2312, 0x915D2326),
               (0x9163CC4C, 0x9163CCB0), (0x9163BAB4, 0x9163BB40),
               (0x9163BA48, 0x9163BA64), (0x9163B8A4, 0x9163B994),
               (0x91618D88, 0x91618D8C), (0x91618DA8, 0x91618DAC))
    mem, code = fixture(data, windows, ((0x91618D8C, 4), (0x91618DAC, 4), (0x9163BB60, 4)))
    for begin, end in ((0x9030DD1C, 0x9030DD32), (0x9030DD3C, 0x9030DDC4)):
        mem.map(begin, read(data, begin, end-begin), "x")
        code += ((begin, end),)
    mem.map(0x9030DD32, read(data, 0x9030DD32, 10), "r")
    meta = frame[0xE10:0xE30]
    selector_bit = struct.unpack_from("<I", frame, 0xE00+40)[0]
    param = bytearray(80)
    struct.pack_into("<2i", param, 4, *scale)
    for addr, payload, perm in (
        (WIDGET, widget, "r"), (STYLE, bytes(48), "rw"), (META, meta, "r"),
        (RENDER, bytes(1400), "rw"), (PARAM, param, "rw"), (POSITION, bytes(16), "rw"),
    ):
        mem.map(addr, payload, perm)

    def run(begin, end, inputs, *, thumb=False):
        regs = [0]*15
        regs[13], regs[14] = SP, RET|int(thumb)
        for index, value in inputs.items():
            regs[index] = value
        cpu, arm, trace = run_cpu(mem, regs, rt(begin), end, code, limit=STYLE_LIMIT,
                                  thumb=thumb, vfp=True, wall_seconds=SECONDS)
        for region in mem.regions:
            if "w" in region.mode:
                region.data[:] = cpu.mem_read(region.base, len(region.data))
        return cpu, cpu.reg_read(arm.UC_ARM_REG_R0), len(trace)

    alignment = None
    for begin, offset in ((0x915D2232, 64), (0x915D2312, 148)):
        cpu, rc, _ = run(begin, RET, {0: WIDGET, 1: SP+offset, 2: SP+offset+4}, thumb=True)
        assert_equal(rc, 1, "stock parsed-widget getter")
        got = tuple(struct.unpack("<2i", cpu.mem_read(SP+offset, 8)))
        if offset == 64:
            alignment = got
        else:
            box = got

    cpu, _, box_steps = run(0x9163CC4C, rt(0x9163CCB0), {4: RENDER, 6: META})
    expanded = struct.unpack("<2i", cpu.mem_read(RENDER+948, 8))
    choose = {4: STYLE, 7: META, 9: selector_bit, 10: PARAM}
    _, _, rounding_steps = run(0x9163BA48, rt(0x9163BA64), choose)
    _, _, align_steps = run(0x9163BAB4, rt(0x9163BB40), choose)
    mem.write(SP+4, 4, POSITION, 0)
    cpu, rc, dims_steps = run(0x9163B8A4, RET, {0: RENDER, 1: PARAM, 3: META, 14: RET})
    assert_equal(rc, 1, "original A32 geometry setter")
    result = bytearray(cpu.mem_read(PARAM, 80))
    dims = struct.unpack_from("<3i", result, 12)
    align_modes = struct.unpack_from("<2I", result, 36)
    assert_equal((alignment, box, expanded, meta[15], selector_bit), ((1, 6), (416, 40), (480, -40), 0, 0),
                 "original warning profile from deserialized fields and selected metadata")
    assert_equal((dims, align_modes), ((480<<16, 40<<16, 0), (0, 0)), "stock descriptor geometry and mode")
    return result, {"widget_alignment_words": list(alignment), "widget_size": list(box),
                    "expanded_renderer_size": list(expanded), "fractional_advances": bool(dims[2]),
                    "native_font_modes": list(align_modes), "instructions": {
                        "expanded_box": box_steps, "rounding": rounding_steps,
                        "alignment": align_steps, "descriptor_dims": dims_steps}}


def paragraph(data, font, case, parameters, *, align=None):
    text = case["text"].encode("utf-16-le")
    f = LineFixture(data, font, text, case["scale_16_16"])
    raw = ((0x902F8AD4, 0x902F8B24), (0x902F8C28, 0x902F9076), (0x90225DEC, 0x90225DF0),
           (0x902259DC, 0x902259E0), (0x9030DDF0, 0x9030DE6A), (0x9030DAF8, 0x9030DB46),
           (0x9030DC74, 0x9030DCA4), (0x9030DB46, 0x9030DC08))
    gui = ((0x915CB7D6, 0x915CB856), (0x915CD384, 0x915CD38A))
    for lo, hi in raw:
        f.mem.map(lo, read(data, lo, hi-lo), "x")
    for lo, hi in gui:
        f.mem.map(rt(lo), read(data, lo, hi-lo), "x")
    for word in (0x90225DF0, 0x902259E0):
        f.mem.map(word, read(data, word, 4), "r")
    ws = (*f.windows, *raw, *((rt(a), rt(b)) for a, b in gui))
    for n, value in enumerate((65536, 0, 0, 0, 65536, 0, 3)):
        f.put(CONTEXT+32+n*4, value)
        f.put(CONTEXT+60+n*4, value)
    # The fixture preallocates exact RAM; the stock routine stores its real copy.
    actual = bytearray(parameters)
    if align is not None:
        struct.pack_into("<I", actual, 36, align)
    content, request, extents = PARAM+128, PARAM+256, POSITION+16
    struct.pack_into("<I", actual, 56, content)
    struct.pack_into("<I", actual, 68, 64)
    f.mem.map(PARAM, actual, "rw")
    f.mem.map(content, bytes(128), "rw")
    f.mem.map(request, struct.pack("<3I", TEXT, len(text)//2, 0), "r")
    f.mem.map(POSITION, bytes(8), "r")
    f.mem.map(extents, struct.pack("<5i", 0, 2147483647, -2147483648, 2147483647, -2147483648), "rw")

    def run(begin, end, args, *, snapshot=None):
        gr = [0]*15
        gr[:len(args)] = args
        gr[13], gr[14] = LINE_SP, RETURN|1
        return run_cpu(f.mem, gr, begin, end, ws, limit=LINE_LIMIT, vfp=True,
                       wall_seconds=SECONDS, snapshot=snapshot)

    cpu, arm, copy = run(0x9030DC74, RETURN, (PARAM, request))
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 0, "actual text descriptor setter succeeded")
    assert_equal(bytes(cpu.mem_read(content, len(text))), text, "native layout copies locale output verbatim")
    for region in f.mem.regions:
        if "w" in region.mode:
            region.data[:] = cpu.mem_read(region.base, len(region.data))
    return f, ws, extents, len(copy)


def measure(data, font, case, parameters, *, align=None):
    f, ws, extents, copy_steps = paragraph(data, font, case, parameters, align=align)
    f.put(LINE_SP, extents+4)
    args = (CONTEXT, PARAM, POSITION, extents)
    regs = [*args]+[0]*9+[LINE_SP, RETURN|1]
    matrices = []
    cpu, arm, full = run_cpu(f.mem, regs, 0x902F8C28, RETURN, ws, limit=LINE_LIMIT, vfp=True,
                             wall_seconds=SECONDS, snapshot=(0x902F8FBE, CONTEXT+32, 24, matrices))
    assert_equal((cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_SP)), (0, LINE_SP),
                 "the full stock paragraph measurement returns")
    assert_equal(full.count(0x902F8FBE), len(case["text"]), "all locale units reach native placement")
    values = [struct.unpack("<6i", matrix) for matrix in matrices]
    assert_equal(len(values), len(case["text"]), "one original matrix per text unit")
    for m in values:
        assert_equal((m[0], m[1], m[3], m[4]), (case["scale_16_16"][0], 0, 0, case["scale_16_16"][1]),
                     "native matrices keep the original scale")
    origins = [[m[2], m[5]] for m in values]
    assert_equal(({m[5] for m in values}, any(a[0] >= b[0] for a, b in zip(origins, origins[1:]))),
                 ({11 << 16}, False), "one left-to-right line with the native baseline")
    bounds = struct.unpack("<5i", cpu.mem_read(extents, 20))
    return {"native_first_matrix_16_16": list(values[0]), "native_measured_16_16": list(bounds),
            "glyph_origins_16_16": origins, "text_copy_instructions": copy_steps,
            "full_measure_instructions": len(full), "placed_utf16_units": full.count(0x902F8FBE)}


def verify(data, *, output_dir=None):
    profiles = []
    font, evidence = native_layout(data, profiles=profiles)
    cases = []
    for case, (widget, frame, _) in zip(evidence["captions"], profiles):
        parameters, metadata = stock_parameters(data, widget, frame, case["scale_16_16"])
        native = measure(data, font, case, parameters)
        centered = measure(data, font, case, parameters, align=1)
        running, xs = 0, []
        for char in case["text"]:
            xs.append((running+0xFFFF) & ~0xFFFF)
            running += case["advance_16_16"][char]
        assert_equal([x for x, _ in native["glyph_origins_16_16"]], xs,
                     "every original origin matches independent fixed-point rounding")
        assert_equal(native["native_first_matrix_16_16"][2], 0, "stock left first-glyph X")
        if centered["native_first_matrix_16_16"][2] <= 0:
            raise ProbeFault("changed horizontal mode did not move the first glyph")
        entry = {"language": case["language"], "profile": metadata, "native": native, "center_control": centered}
        if output_dir is not None:
            width, height = metadata["widget_size"]
            alpha, proof = compose(data, font, case, width, height, origins=native["glyph_origins_16_16"])
            title = "Nikon D3300 stock glyphs and native local positions; host composite, not camera screenshot"
            (output_dir/f"D3300-C102-native-warning-{case['language']}.png").write_bytes(png(width, height, alpha, title=title))
            entry["host_composite"] = proof
        cases.append(entry)
    return {"image": {"size": SIZE, "sha256": SHA256}, "font_params": loc(0x9163B8A4),
            "paragraph_measure": loc(0x902F8C28), "cases": cases,
            "limits": "Exact parsed stock style and native paragraph measurement in a warm fixture with "
                      "identity initial matrices, zero local origin and preallocated RAM. Final renderer "
                      "surface compositing and presentation remain unproved."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    p.add_argument("--output-dir", type=Path, help="recreate crops with the original placement matrices")
    args = p.parse_args()
    with args.firmware.open("rb") as f:
        try:
            print(json.dumps(verify(f.read(SIZE+1), output_dir=args.output_dir), indent=2))
        except (ProbeFault, ValueError) as exc:
            p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
