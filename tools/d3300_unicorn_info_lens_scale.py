#!/usr/bin/env python3
"""Read the original warning's per-axis font scale from the native renderer."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import Memory, ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import rom as kernel_rom
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_lcd_dispatch import arm_jump
from d3300_unicorn_info_lens_font import (
    FONT_ARGS, FONT_STACK, RENDER, font_selection, layout_abi, setup,
)
from d3300_unicorn_info_lens_layout import WARNING, parse
from d3300_unicorn_info_lens_position import stock_owner
from d3300_unicorn_info_lens_widget import copy_to_widget
from d3300_unicorn_info_lens_writer import LENS_ABSENT, replay

SCALE_DESC, SP = 0x2002C000, FONT_STACK+0xE00
LIMIT = 3500


def memory(data, stock, frame, args, *, scale=False):
    windows = ((0x9163BE6C, 0x9163BE74),) if not scale else (
        (0x9163BF18, 0x9163BF50), (0x9163BB64, 0x9163BCBC), (0x91618DA8, 0x91618DAC))
    mem = Memory()
    for lo, hi in windows:
        mem.map(rt(lo), read(data, lo, hi-lo), "x")
    code = tuple((rt(lo), rt(hi)) for lo, hi in windows)
    mem.map(FONT_STACK, frame, "rw")
    mem.map(FONT_ARGS, args, "rw")
    render = bytearray(stock)
    struct.pack_into("<I", render, 972, SCALE_DESC)
    mem.map(RENDER, render, "rw")
    if scale:
        for literal in (0x9163BB60, 0x91618DAC):
            mem.map(rt(literal), read(data, literal, 4), "r")
        left, right = rt(0x915C4AD8), rt(0x915C4C48)
        assert_equal((kernel_rom(left), kernel_rom(right)), (0x915C4AD0, 0x915C4C40),
                     "division routed into independent kernel copy")
        mem.map(left, read(data, kernel_rom(left), right-left), "x")
        mem.map(0x9030DD90, read(data, 0x9030DD90, 52), "x")
        mem.map(SCALE_DESC, bytes(76), "rw")
        code += ((left, right), (0x9030DD90, 0x9030DDC4))
    return mem, code


def scale_values(data, frame, renderer, args, *, percent=None, resource=150):
    actual = bytearray(args)
    if percent is not None:
        struct.pack_into("<hh", actual, 52, *percent)
    assert_equal(actual[45], 1, "warning uses two-axis style parameters")
    mode = 0x9163BE6C
    steps = 0
    for scale in (False, True):
        mem, code = memory(data, renderer, frame, actual, scale=scale)
        regs = [0]*15
        regs[4], regs[5], regs[13] = RENDER, FONT_ARGS, SP
        start, end = ((0x9163BF18, 0x9163BF50) if scale else (mode, mode+8))
        cpu, arm, trace = run_cpu(mem, regs, rt(start), rt(end), code, limit=LIMIT, thumb=False, vfp=scale)
        actual = bytearray(cpu.mem_read(FONT_ARGS, len(args)))
        renderer = bytes(cpu.mem_read(RENDER, len(renderer)))
        frame = bytes(cpu.mem_read(FONT_STACK, 4096))
        steps += len(trace)
    size = struct.unpack_from("<I", actual, 48)[0]
    percentages = struct.unpack_from("<hh", actual, 52)
    factors = tuple(frame[SP-FONT_STACK+n] for n in (164, 165))
    pair = struct.unpack("<2i", cpu.mem_read(SCALE_DESC+4, 8))
    valid = struct.unpack("<I", cpu.mem_read(SCALE_DESC+72, 4))[0]
    expected_factors = {150: (75, 100), 154: (74, 100)}[resource]
    assert_equal((size, factors, valid, cpu.reg_read(arm.UC_ARM_REG_R0)), (36, expected_factors, 1, 1),
                 "native overrides style size and applies actual locale factors")
    expected = tuple((p*65536*size // 100)*f // 100 for p, f in zip(percentages, factors))
    assert_equal(pair, expected, "independent signed fixed-point scale calculation")
    assert_equal(struct.unpack("<2i", cpu.mem_read(SP+136, 8)), pair, "native stored scale equals call output")
    return {"style_word_before_locale": struct.unpack_from("<I", args, 48)[0],
            "native_size_after_locale": size, "style_percent": list(percentages),
            "locale_axis_percent": list(factors), "scale_16_16": list(pair),
            "scale_units": [round(p/65536, 6) for p in pair], "instructions": steps}


def verify(data):
    exact_image(data)
    graph = [arm_jump(data, a, d) for a, d in ((0x9163BF4C, 0x9163BB64),
             (0x9163BBF0, 0x915C4AD8), (0x9163BC98, 0x91618DA8))]
    assert_equal(u32(data, 0x9163BB60), 0x47800000, "scale literal 65536.0")
    assert_equal(u32(data, 0x91618DAC), 0x9030DD91, "actual descriptor scale setter")
    renderer, scene, _ = setup(data)
    _, owner = stock_owner(data)
    parsed, inputs, copied, forwarded, selected = [], [], [], [], []
    parse(data, WARNING, parsed_widget=parsed)
    replay(data, 15, LENS_ABSENT, rendered_bytes=inputs)
    copy_to_widget(data, *inputs[0], widget_state=parsed[0], copied_widget=copied)
    layout_abi(data, *copied[0], inputs[0][1], renderer, scene, *owner["local_bounds"][2:],
               font_args=forwarded)
    font_selection(data, renderer, 15, *forwarded[0], selection_state=selected)
    result = scale_values(data, *selected[0])
    alternate = scale_values(data, *selected[0], percent=(80, 125))
    assert_equal(result["scale_16_16"], [27*65536, 36*65536], "native original font scale")
    assert_equal(alternate["scale_16_16"], [1415577, 45*65536], "changed percentages are not ignored")
    return {"image": {"size": SIZE, "sha256": SHA256}, "calls": graph,
            "actual_numeric_helper": loc(0x915C4AD0), "numeric_helper_runtime": h(rt(0x915C4AD8)),
            "stock": result, "percent_control": alternate,
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Font scale at original CPU descriptor initialization; separate safe slices "
                      "preserve stock metadata. No text placement, paint, or LCD presentation."}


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
