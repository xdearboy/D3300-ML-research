#!/usr/bin/env python3
"""Fit real INFO captions with stock instructions and optionally reconstruct their pixels."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import zlib
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_hif_glyph import (
    CONTEXT, FONT, FONT_DESC, FONT_OBJECT, RETURN, RUNTIME_CODE, SP, VECTORS,
    Fixture, check_layout, rt, u16,
)
from d3300_unicorn_hif_raster import HEIGHT, WIDTH, RasterFixture
from d3300_unicorn_info_lens_font import font_selection, layout_abi, setup
from d3300_unicorn_info_lens_layout import WARNING, parse
from d3300_unicorn_info_lens_position import position, stock_owner
from d3300_unicorn_info_lens_scale import scale_values
from d3300_unicorn_info_lens_widget import copy_to_widget
from d3300_unicorn_info_lens_writer import LENS_ABSENT, replay

FIT, METRIC = 0x902F8B24, 0x915CB916
ADVANCE = 0x915C7ADE
OUT, CACHE, TEXT = 0x2000A200, 0x2000B000, 0x2001B000
LIMIT, SECONDS = 65000, 0.75
RASTER_SECONDS = 1.0
RAW = ((FIT, 0x902F8C28), (0x90225CC4, 0x90225CC8))
GUI = ((0x915C78C0, 0x915C7BB2), (0x915CB88E, 0x915CB9F4),
       (0x915CB212, 0x915CB2C0), (0x915CB1EA, 0x915CB212),
       (0x915CC136, 0x915CC1A8), (0x915CD38A, 0x915CD39A),
       (0x915C8C02, 0x915C8C18), (0x915CB0E4, 0x915CB128), (0x915CB12E, 0x915CB154))


class LineFixture(Fixture):
    def __init__(self, data, font, content, scale):
        super().__init__(data, font)
        self.load_font()
        for a, b in RAW:
            self.mem.map(a, read(data, a, b-a), "x")
        for a, b in GUI:
            self.mem.map(rt(a), read(data, a, b-a), "x")
        self.mem.map(0x90225CC8, read(data, 0x90225CC8, 4), "r")
        assert_equal(u32(data, 0x90225CC8), rt(METRIC)|1, "real native fit callback")
        self.mem.map(OUT, bytes(24), "rw")
        self.mem.map(CACHE, bytes(16), "rw")
        self.mem.map(TEXT, content, "r")
        self.put(FONT_DESC+8, VECTORS)
        self.put(CONTEXT+144, FONT_DESC)
        self.put(CONTEXT+152, FONT_DESC)
        self.put(CONTEXT+8680, CACHE)
        self.put(CONTEXT+32, scale[0])
        self.put(CONTEXT+48, scale[1])
        self.windows = (*RUNTIME_CODE, *RAW, *((rt(a), rt(b)) for a, b in GUI))
        self.units = len(content)//2

    def execute(self, start, args):
        registers = [0]*15
        registers[:len(args)] = args
        registers[13], registers[14] = SP, RETURN|1
        cpu, arm, trace = run_cpu(self.mem, registers, start, RETURN, self.windows,
                                  vfp=True, limit=LIMIT, wall_seconds=SECONDS)
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_SP), SP, "balanced native fit stack")
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 0, "native fit or advance succeeded")
        return bytes(cpu.mem_read(OUT, 24)), trace

    def advance(self, char):
        raw, trace = self.execute(rt(METRIC), (CONTEXT, ord(char), OUT, OUT+4))
        dx, dy = struct.unpack_from("<2i", raw)
        assert_equal(dy, 0, "stock horizontal font advance")
        assert_equal(trace.count(rt(ADVANCE)), 1, "actual HIF advance without warmed host cache")
        return dx

    def fit(self, width):
        for offset, value in enumerate((TEXT, self.units, 0, 0, width << 16, 0)):
            self.put(OUT+4*offset, value)
        # Original ABI: pointer to max extent, keep fractional advances, tracking.
        for offset, value in enumerate((OUT+16, 1, 0)):
            self.put(SP+4*offset, value)
        raw, trace = self.execute(FIT, (CONTEXT, OUT, OUT+4, OUT+8))
        cursor, remaining, count, _, extent, _ = struct.unpack("<6I", raw)
        assert_equal((cursor, remaining+count), (TEXT+2*count, self.units), "native fit cursor accounting")
        return {"width": width, "units": count, "remaining": remaining, "extent_16_16": extent,
                "instructions": len(trace), "stock_hif_advances": trace.count(rt(ADVANCE))}


def reference_advance(font, char, x_scale, metric_scale):
    # Independent parsing directly from the stock HIF character, segment and
    # glyph tables. This includes the space record, which has no outline.
    mapping, segments, glyphs = struct.unpack_from("<3I", font, 40)
    code = ord(char)
    index = next(base+code-start for start, base, span in (
        struct.unpack_from("<3H", font, mapping+2+6*i) for i in range(u16(font, mapping))
    ) if start <= code < start+span)
    cursor = segments+2
    for _ in range(u16(font, segments)):
        start, offset, count = struct.unpack_from("<HIH", font, cursor)
        if start <= index < start+count:
            address = glyphs+offset+u16(font, cursor+8+2*(index-start))
            flags = u16(font, address)
            group = (flags >> 7) & 3
            location = address+(4 if flags & 2 else 2) if group == 3 else 24+2*group
            raw = struct.unpack_from("<h", font, location)[0]
            normalized = ((raw*metric_scale) >> 16) << 4
            return (normalized*x_scale) >> 16
        cursor += 8+2*count
    raise ProbeFault(f"no stock HIF glyph for {char!r}")


def native_layout(data, *, profiles=None):
    exact_image(data)
    font = check_layout(data)
    renderer, scene, _ = setup(data)
    owner, owner_values = stock_owner(data)
    parsed, outcomes = [], []
    attr = parse(data, WARNING, parsed_widget=parsed)
    x, y, _ = position(data, parsed[0], owner)["output"]
    w, height = attr["fields_116_120"]
    box = [x, y, w, height]
    canvas = owner_values["local_bounds"][2:]
    for language in (3, 15):
        rendered, copied, forwarded, selected = [], [], [], []
        replay(data, language, LENS_ABSENT, rendered_bytes=rendered)
        copy_to_widget(data, *rendered[0], widget_state=parsed[0], copied_widget=copied)
        layout_abi(data, *copied[0], rendered[0][1], renderer, scene, *canvas, font_args=forwarded)
        choice = font_selection(data, renderer, language, *forwarded[0], selection_state=selected)
        assert_equal(choice["hif"]["rom"], h(FONT), "native callback picks this exact HIF")
        scale = scale_values(data, *selected[0])["scale_16_16"]
        raw_args = forwarded[0][0]
        assert_equal((raw_args[36:38], raw_args[39], raw_args[44]), (b"\0\0", 0, 0),
                     "actual warning style does not request tracking or the optional shadow flags")
        content = forwarded[0][2][:-1]
        message = content.decode("utf-16-le", errors="strict")
        ref = LineFixture(data, font, content, scale)
        multiplier = ref.mem.read(FONT_OBJECT+100, 4, 0)
        assert_equal(multiplier, 2 << 16, "stock HIF horizontal metric normalization")
        native = {char: ref.advance(char) for char in sorted(set(message))}
        expected = {char: reference_advance(font, char, scale[0], multiplier) for char in native}
        assert_equal(native, expected, "real native per-character advances vs independent HIF parser")
        fits = []
        for width in (w, w//2):
            result = ref.fit(width)
            cumulative = count = 0
            for char in message:
                moved = cumulative+expected[char]
                if moved >= width << 16:
                    break
                cumulative, count = moved, count+1
            assert_equal((result["units"], result["extent_16_16"]), (count, cumulative),
                         "independent prefix extent matches native fit")
            fits.append(result)
        assert_equal(fits[0]["units"], len(message), "entire caption fits the parsed stock widget width")
        if not fits[1]["remaining"]:
            raise ProbeFault("narrow-width control unexpectedly fits the whole text")
        outcomes.append({"language": language, "text": message, "scale_16_16": scale,
                         "advance_16_16": native, "fit": fits})
        if profiles is not None:
            profiles.append((copied[0][0], selected[0][0], raw_args))
    return font, {"image": {"size": SIZE, "sha256": SHA256}, "stock_viewport": canvas,
                  "stock_widget_box": box, "native_line_fit": loc(FIT), "native_advance": loc(ADVANCE),
                  "captions": outcomes, "caps": {"instructions": LIMIT, "seconds": SECONDS},
                  "limits": "Actual font selection, finite advance and stock line fit. The context matrix, "
                            "zero extra tracking and cold one-slot cache are explicit host fixtures. "
                            "Final stock scene alignment, blending and physical display are not established."}


def png(width, height, alpha, *, title="Nikon D3300 stock glyph reconstruction; host placement, not camera screenshot"):
    def chunk(typ, payload):
        return struct.pack(">I", len(payload))+typ+payload+struct.pack(">I", zlib.crc32(typ+payload))

    rows = []
    for y in range(height):
        row = bytearray(4*width+1)
        for x in range(width):
            a = alpha[y*width+x]
            if a:
                row[1+4*x:1+4*x+4] = bytes((255, 255, 255, a))
        rows.append(row)
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            +chunk(b"tEXt", b"Title\0"+title.encode("ascii"))
            +chunk(b"IDAT", zlib.compress(b"".join(rows), 9))+chunk(b"IEND", b""))


def compose(data, font, case, width, height, *, origins=None):
    # Native advances and per-glyph software renderer. Only the placement of
    # the whole line, choice of preview baseline and merge of alpha are host.
    ascent = 29
    x_scale, y_scale = case["scale_16_16"]
    margin = ((width << 16)-case["fit"][0]["extent_16_16"])//2
    output = bytearray(width*height)
    outlines = Fixture(data, font)
    outlines.load_font()
    native_outlines = {char: outlines.glyph(char) for char in set(case["text"]) if not char.isspace()}
    x = margin
    if origins is not None:
        assert_equal(len(origins), len(case["text"]), "native position for every glyph and space")
        bottom = origins[0][1]
        assert_equal(({y for _, y in origins}, bottom & 0xFFFF), ({bottom}, 0), "native integer baseline")
        ascent = height-(bottom >> 16)
    for n, char in enumerate(case["text"]):
        if origins is not None:
            x = origins[n][0]
        if not char.isspace():
            middle = (8<<16)+(x & 0xFFFF)
            fixture = RasterFixture(data, font, matrix=(x_scale, 0, middle, 0, -y_scale, 42<<16, 3),
                                    wall_seconds=RASTER_SECONDS)
            bitmap, _, _ = fixture.render(char, expected_outline=native_outlines[char])
            for index, word in enumerate(bitmap):
                a = word & 255
                if not a:
                    continue
                sx, sy = index % WIDTH, index//WIDTH
                dx, dy = (x>>16)+sx-8, ascent+sy-42
                if not 0 <= dx < width or not 0 <= dy < height:
                    raise ProbeFault(f"host preview cropped stock glyph {char!r}")
                pix = dy*width+dx
                output[pix] = max(output[pix], a)
        x += case["advance_16_16"][char]
    points = [(i%width, i//width) for i, a in enumerate(output) if a]
    assert points, "preview contains original stock alpha"
    xs, ys = zip(*points)
    return bytes(output), {"pixel_bbox": [min(xs), min(ys), max(xs), max(ys)],
                           "nonzero_pixels": len(points), "sha256_alpha": hashlib.sha256(output).hexdigest(),
                           "host_baseline": ascent}


def verify(data, *, preview=False, output_dir=None):
    font, evidence = native_layout(data)
    if preview:
        _, _, width, height = evidence["stock_widget_box"]
        for case in evidence["captions"]:
            alpha, record = compose(data, font, case, width, height)
            case["host_preview"] = record
            if output_dir is not None:
                (output_dir/f"D3300-C102-stock-warning-{case['language']}.png").write_bytes(png(width, height, alpha))
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--raster", action="store_true", help="use the independently verified full HIF runtime")
    parser.add_argument("--output-dir", type=Path, help="explicit existing directory for transparent crop PNGs")
    args = parser.parse_args()
    with args.firmware.open("rb") as f:
        try:
            result = verify(f.read(SIZE+1), preview=args.raster or args.output_dir is not None, output_dir=args.output_dir)
        except (ProbeFault, ValueError) as exc:
            parser.exit(1, f"{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
