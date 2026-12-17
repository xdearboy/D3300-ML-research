#!/usr/bin/env python3
"""Run stock D3300 C1.02 text-raster code into exact guarded host RAM.

The default row-only check works on the official 2.1.4 wheel. Full glyph mode
uses a Unicorn build with upstream #2344 to preserve Thumb IT state in memory
hooks. Neither mode boots the camera or models its display controller.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_hif_glyph import (
    CONTEXT, FONT, FONT_DESC, FONT_SIZE, RESULT, RETURN, RUNTIME_CODE, SP, WORK, Fixture,
    check_layout, reference, rom, rt,
)

ARENA, COVERAGE, SURFACE, FRAME = 0x20011000, 0x20013000, 0x20014000, 0x20015000
WIDTH, HEIGHT = 64, 64
FONT_TYPE3 = 0x100E1DC8
RENDER = CONTEXT + 196
MATRIX = (64 << 16, 0, 8 << 16, 0, -(64 << 16), 53 << 16, 3)
INSTR_CAP = 120_000
JITTER = (1, 7, 3, 5, 2, 4, 0, 6)
BLEND = 0x915C9432
SCAN = 0x915CC8DE
ROM_CODE = (
    (0x915C7204, 0x915C720C),  # reset contour workspace counters
    (0x915C880C, 0x915C8B64),  # outline-to-segment generator
    (0x915C8CE6, 0x915C8D9A),  # type-3 color preparation
    (0x915C9432, 0x915C94F4),  # type-3 white coverage-to-framebuffer writer
    (0x915CBABC, 0x915CBB14),  # two-ended path arena helpers
    (0x915CC1A8, 0x915CC702),  # line/quadratic edges and scan loop
    (0x915CC70A, 0x915CC9CE),  # rest of scan loop and renderer dispatcher
    (0x915CCCA4, 0x915CD06C),  # fixed-point path transform
    (0x915CD466, 0x915CD4DE),  # optional clipping helper
    (0x915CD808, 0x915CD83C),  # normalization for curved-edge fixed-point arithmetic
    (0x915CD8B4, 0x915CD92C),  # signed fixed-point division helpers
    (0x915CF100, 0x915CF2E4),  # scratch/edge pool initialization
    (0x915D0A6C, 0x915D0C8A),  # XOR subpixel coverage callbacks
    (0x915D0C90, 0x915D0EC0),  # other scan coverage callbacks
)
CODE = RUNTIME_CODE + tuple((rt(a), rt(b)) for a, b in ROM_CODE)


class RasterFixture(Fixture):
    def __init__(self, data: bytes, font: bytes, *, matrix=MATRIX, wall_seconds=WALL_SECONDS,
                 viewport=(WIDTH, HEIGHT), initial_frame=None):
        super().__init__(data, font)
        self.matrix, self.wall_seconds = matrix, wall_seconds
        for a, b in ROM_CODE:
            self.mem.map(rt(a), read(data, a, b-a), "x")
        for a, b in ((0x915CC702, 0x915CC70A), (0x915CC9D0, 0x915CC9F0),
                     (0x915D0EC0, 0x915D0EC4), (0x915D0C8C, 0x915D0C90),
                     (0x915CDB2C, 0x915CDB30)):
            self.mem.map(rt(a), read(data, a, b-a), "r")
        for literal in (0x915D0C8C, 0x915D0EC0):
            ptr = u32(data, literal)
            table = read(data, rom(ptr), 8)
            assert_equal(tuple(table), JITTER, "stock subpixel jitter in both callback families")
            self.mem.map(ptr, table, "r")
        dispatch = read(data, rom(FONT_TYPE3), 116)
        assert_equal(struct.unpack_from("<I", dispatch, 44)[0], rt(BLEND)|1, "white type-3 row callback")
        self.mem.map(FONT_TYPE3, dispatch, "r")
        # Extend only this host-seeded object. The font fixture ends just below
        # the software path/coverage fields. No new MMIO ranges are declared.
        next(r for r in self.mem.regions if r.base == CONTEXT).data.extend(bytes(64))
        self.mem.map(ARENA, bytes(4096), "rw")
        # Only the original glyph tile and the measured warning surface fit
        # these checked fixtures. The latter is a host software reference only.
        if viewport not in ((WIDTH, HEIGHT), (480, 40)):
            raise ProbeFault("unsupported software viewport")
        self.width, self.height = viewport
        size = self.width*self.height*4
        if initial_frame is None:
            initial_frame = bytes(size)
        if len(initial_frame) != size:
            raise ProbeFault("wrong software framebuffer size")
        descriptor = (3, self.width, self.height, self.width, FRAME)
        self.mem.map(COVERAGE, bytes((self.width+2)*8), "rw")
        self.mem.map(SURFACE, struct.pack("<5I", *descriptor), "r")
        self.mem.map(FRAME, initial_frame, "rw")
        self.put(CONTEXT+8192+500, 4096)
        self.put(CONTEXT+8192+504, ARENA)
        self.put(CONTEXT+8800, WORK)
        self.put(CONTEXT+144, FONT_DESC)
        self.put(CONTEXT+8192+600, FONT_TYPE3)
        self.put(CONTEXT+116, 0xFFFFFFFF)
        for n, value in enumerate(descriptor):
            self.put(CONTEXT+172+n*4, value)
        self.put(CONTEXT+192, 1)
        for n, value in enumerate(self.matrix):
            self.put(CONTEXT+32+4*n, value)

    def raster_call(self, entry: int, *args: int, limit: int = INSTR_CAP):
        regs = [0]*15
        regs[:len(args)] = args
        regs[4:12] = [0x32100000+n for n in range(8)]
        regs[13], regs[14] = SP, RETURN|1
        cpu, arm, trace = run_cpu(self.mem, regs, rt(entry), RETURN, CODE, limit=limit,
                                  wall_seconds=self.wall_seconds)
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_SP), SP, "stock renderer balanced stack")
        for n in range(4, 12):
            assert_equal(cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{n}")), regs[n], f"callee saved r{n}")
        for region in self.mem.regions:
            if "w" in region.mode:
                region.data[:] = cpu.mem_read(region.base, len(region.data))
        return cpu.reg_read(arm.UC_ARM_REG_R0), trace

    def pixels(self) -> tuple[int, ...]:
        count = self.width*self.height
        return struct.unpack(f"<{count}I", self.get(FRAME, count*4))

    def stock_path(self, char: str, *, expected_outline=None) -> tuple[list[tuple[int, int]], dict]:
        self.load_font()
        rc, lookup = self.call(0x915C7CF6, (FONT_DESC, ord(char), RESULT+8))
        assert_equal(rc, 0, "codepoint lookup")
        offset = self.mem.read(RESULT+8, 4, 0)
        rc, path = self.raster_call(0x915C8A16, FONT_DESC, offset, RESULT, RESULT+4)
        assert_equal(rc, 0, "stock outline-to-path")
        output = self.mem.read(FONT_DESC+24, 4, 0)
        n, contours, xy, _ = struct.unpack("<4I", self.get(output, 16))
        expected = expected_outline or reference(self.get(FONT, FONT_SIZE), char)
        assert_equal(h(offset), expected["glyph_offset"], "stock path uses the same outline resource")
        assert_equal(contours, len(expected["contour_ends"]), "stock path contour count")
        assert_equal(
            list(struct.iter_unpack("<ii", self.get(xy, n*8))),
            [(x*2, y*2) for x, y in expected["points"]],
            "HIF header supplies exact 2x font scale",
        )
        _, transform = self.raster_call(0x915CCF32, FONT_DESC, 0, 0)
        points = list(struct.iter_unpack("<ii", self.get(xy, n*8)))
        assert_equal(points, [project(x, y, self.matrix) for x, y in expected["points"]], "stock viewport transform")
        return points, {"lookup": len(lookup), "outline_to_path": len(path), "transform": len(transform)}

    def render(self, char: str, *, destination: int = FRAME, expected_outline=None):
        _, steps = self.stock_path(char, expected_outline=expected_outline)
        self.put(CONTEXT+188, destination)
        _, init = self.raster_call(0x915CF144, RENDER, self.width, COVERAGE)
        rc, trace = self.raster_call(SCAN, CONTEXT)
        assert_equal(rc, 0, "stock raster routine")
        counts = {h(pc): trace.count(rt(pc)) for pc in (0x915CC7DA, 0x915CC6D6, BLEND)}
        if not all(counts.values()):
            raise ProbeFault("stock path did not reach the exact scan and row writer")
        return self.pixels(), {**steps, "initialize": len(init), "scan_and_blend": len(trace)}, counts


def project(x: int, y: int, matrix=MATRIX) -> tuple[int, int]:
    """Reference geometry derived directly from fixed-point viewport parameters."""
    a, _, dx, _, d, dy, _ = matrix
    return ((32*x*a) >> 16)+dx, ((32*y*d) >> 16)+dy


def shade(n: int) -> int:
    return (32*n-1)*0x01010101 if n else 0


def crossings(points: list[tuple[int, int]], line: int) -> list[int]:
    """Even-odd intersections for the selected axis-aligned test glyphs."""
    result = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]+points[:1]):
        if y0 != y1:
            assert_equal(x0, x1, "pixel reference only supports axis-aligned glyphs")
            if min(y0, y1) < line <= max(y0, y1):
                result.append(x0)
        elif x0 == x1:
            raise ProbeFault("unexpected degenerate test contour segment")
    return sorted(result)


def reference_frame(points: list[tuple[int, int]]) -> tuple[int, ...]:
    pixels = []
    for row in range(HEIGHT):
        samples = [crossings(points, (row << 16)+(n << 13)) for n in range(8)]
        for x in range(WIDTH):
            count = sum(
                sum(edge < (x << 16)+(8-JITTER[n])*(1 << 13) for edge in crossings_at_y) & 1
                for n, crossings_at_y in enumerate(samples)
            )
            pixels.append(shade(count))
    return tuple(pixels)


def row_proof(data: bytes, font: bytes) -> dict:
    fixture = RasterFixture(data, font)
    points, steps = fixture.stock_path("I")
    row = 20
    for n, jitter in enumerate(JITTER):
        for edge in crossings(points, (row << 16)+(n << 13)):
            at = (edge+(jitter << 13)) >> 16
            current = fixture.mem.read(COVERAGE+at, 1, 0)
            fixture.put(COVERAGE+at, current ^ (1 << n), 1)
    # Row-only control makes an explicit host adapter from stock transformed
    # geometry to the type-3 callback's XOR span buffer. It does not claim
    # that stock scan conversion generated this one input row.
    fixture.put(RENDER+8192+228, COVERAGE)
    fixture.put(RENDER+8192+232, FRAME+row*WIDTH*4)
    _, trace = fixture.raster_call(BLEND, RENDER, 0, WIDTH-1, SURFACE)
    pixels = fixture.pixels()
    expected = reference_frame(points)[row*WIDTH:(row+1)*WIDTH]
    assert_equal(pixels[row*WIDTH:(row+1)*WIDTH], expected, "every stock composited pixel in I row")
    assert_equal(sum(bool(v) for v in pixels), sum(bool(v) for v in expected), "adjacent rows untouched")
    assert_equal(fixture.get(COVERAGE, WIDTH+2), bytes(WIDTH+2), "stock marker and coverage cleanup")
    return {
        "input": SHA256, "coverage": "explicit host conversion of stock path to XOR edge bitsets",
        "viewport": [WIDTH, HEIGHT], "glyph": "I", "row": row,
        "nonzero_pixels": sum(bool(v) for v in expected),
        "row_sha256": hashlib.sha256(struct.pack("<"+str(WIDTH)+"I", *expected)).hexdigest(),
        "instructions": {**steps, "stock_row_blend": len(trace)},
        "frame_writer": h(BLEND), "whole_stock_scan": False,
    }


def frame_proof(data: bytes, font: bytes) -> dict:
    results = []
    for char in ("I", "L", "т"):
        machine = RasterFixture(data, font)
        stock, steps, counts = machine.render(char)
        expected = reference_frame([project(x, y) for x, y in reference(font, char)["points"]])
        if stock != expected:
            first = next(i for i, (actual, desired) in enumerate(zip(stock, expected)) if actual != desired)
            raise ProbeFault(f"{char} pixel ({first%WIDTH},{first//WIDTH}): stock {h(stock[first])}, "
                             f"reference {h(expected[first])}; {sum(x != y for x, y in zip(stock, expected))} mismatches")
        nonzero = [(i%WIDTH, i//WIDTH) for i, pixel in enumerate(stock) if pixel]
        assert nonzero
        xs, ys = zip(*nonzero)
        results.append({
            "glyph": char, "instructions": steps, "stock_entries": counts,
            "pixel_count": WIDTH*HEIGHT, "nonzero_pixels": len(nonzero),
            "nonzero_bbox": [min(xs), min(ys), max(xs), max(ys)],
            "frame_sha256_le_u32": hashlib.sha256(struct.pack("<"+"I"*len(stock), *stock)).hexdigest(),
        })
    try:
        RasterFixture(data, font).render("I", destination=0xF1000000)
    except ProbeFault as exc:
        if "0xF10005" not in str(exc):
            raise
        denied = str(exc)
    else:
        raise ProbeFault("unknown destination unexpectedly accepted")
    return {
        "input_sha256": SHA256, "viewport": [WIDTH, HEIGHT], "format": "type-3 white/transparent u32",
        "matrix": list(MATRIX), "instruction_cap": INSTR_CAP, "seconds_per_call_cap": WALL_SECONDS,
        "whole_stock_scan": True, "glyphs": results, "undeclared_framebuffer_guard": denied,
        "scope": "Host-initialized viewport, software HIF raster, not Nikon boot or physical LCD.",
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    p.add_argument("--full", action="store_true", help="requires an engine with upstream #2344")
    ns = p.parse_args()
    with ns.firmware.open("rb") as f:
        try:
            data = f.read(SIZE+1)
            font = check_layout(data)
            report = frame_proof(data, font) if ns.full else row_proof(data, font)
            print(json.dumps(report, indent=2, ensure_ascii=False))
        except (ProbeFault, ValueError) as exc:
            p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
