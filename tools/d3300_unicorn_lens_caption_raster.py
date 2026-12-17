#!/usr/bin/env python3
"""Resolve and rasterize every distinct glyph in two original Nikon captions."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from collections import Counter
from pathlib import Path

from d3300_info_table_evidence import SIZE, SHA256, assert_equal, h
from d3300_thumb_caption_probe import ProbeFault, exact_image
from d3300_unicorn_full_text import call
from d3300_unicorn_hif_glyph import FONT, FONT_SIZE, Fixture, check_layout
from d3300_unicorn_hif_raster import HEIGHT, INSTR_CAP, JITTER, WIDTH, RasterFixture, project

MATRIX = (24 << 16, 0, 9 << 16, 0, -(24 << 16), 34 << 16, 3)
CALL_SECONDS = 0.75
SUBDIVISIONS = 24


def contour_lines(points, flags):
    """Approximate a quadratic outline using independent polygon segments."""
    start = flags.index(1)
    points = points[start:]+points[:start+1]
    flags = flags[start:]+flags[:start+1]
    current = points[0]
    result = []
    i = 1
    while i < len(points):
        if flags[i]:
            result.append((current, points[i]))
            current = points[i]
            i += 1
            continue
        control, lookahead = points[i:i+2]
        if flags[i+1]:
            end = lookahead
            i += 2
        else:
            end = tuple((x+y)/2 for x, y in zip(control, lookahead))
            i += 1
        last, start_point = current, current
        for step in range(1, SUBDIVISIONS+1):
            t = step / SUBDIVISIONS
            node = tuple((1-t)**2*a+2*(1-t)*t*b+t*t*c for a, b, c in zip(start_point, control, end))
            result.append((last, node))
            last = node
        current = end
    return result


def independent_mask(outline):
    """Independent OpenVG-style geometric spot oracle, not stock antialias math."""
    pixels = [tuple(v/65536 for v in project(x, y, MATRIX)) for x, y in outline["points"]]
    start, lines = 0, []
    for stop in outline["contour_ends"]:
        end = stop+1
        lines.extend(contour_lines(pixels[start:end], outline["flags"][start:end]))
        start = end
    assert_equal(start, len(pixels), "every vertex is assigned to one closed contour")
    mask = []
    for row in range(HEIGHT):
        rows = []
        for step, _ in enumerate(JITTER):
            y = row + step/8
            rows.append([x0+(y-y0)*(x1-x0)/(y1-y0)
                         for (x0, y0), (x1, y1) in lines if min(y0, y1) < y <= max(y0, y1)])
        for col in range(WIDTH):
            mask.append(sum(sum(x < col+(8-jitter)/8 for x in cut) % 2
                            for cut, jitter in zip(rows, JITTER)))
    return mask


def glyph(data, font, outlines, char):
    outline = outlines.glyph(char)
    pix, steps, count = RasterFixture(data, font, matrix=MATRIX, wall_seconds=CALL_SECONDS).render(
        char, expected_outline=outline,
    )
    assert all(p == (p & 255)*0x01010101 for p in pix), "every native type-3 pixel is gray/alpha"
    multipliers = {(32*n - 1) if n else 0: n for n in range(9)}
    actual = [multipliers[p & 255] for p in pix]
    modeled = independent_mask(outline)
    measured = sum(actual)
    assert measured > 0, "expected real visible stock glyph"
    area_error = abs(measured-sum(modeled))/measured
    difference = sum(abs(a-b) for a, b in zip(actual, modeled))/measured
    # The independent quadratic approximation need not reproduce the
    # accelerator/software scan's boundary rounding. It must preserve
    # overall area and largely overlap the actual stock glyph.
    if area_error > 0.07 or difference > 0.16:
        raise ProbeFault(f"{char}: approximate reference disagrees: area {area_error:.3f}, coverage {difference:.3f}")
    positions = [(i%WIDTH, i//WIDTH) for i, n in enumerate(actual) if n]
    xs, ys = zip(*positions)
    bbox = [min(xs), min(ys), max(xs), max(ys)]
    assert 0 < bbox[0] <= bbox[2] < WIDTH-1 and 0 < bbox[1] <= bbox[3] < HEIGHT-1, "not cropped"
    return {"glyph": char, "codepoint": h(ord(char)), "contours": len(outline["contour_ends"]),
            "pixel_bbox": bbox, "nonzero_pixels": len(positions), "subpixel_area": measured,
            "curve_reference_area_error": round(area_error, 5), "curve_reference_coverage_error": round(difference, 5),
            "digest_le_u32": hashlib.sha256(struct.pack(f"<{len(pix)}I", *pix)).hexdigest(),
            "steps": steps, "stock_raster_entries": count}


def verify(data):
    exact_image(data)
    font = check_layout(data)
    messages = [call(data, variant, 150)[0] for variant in (3, 15)]
    for row in messages:
        assert_equal((int(row["font_data_pointer"], 16), int(row["font_metadata_word"], 16)),
                     (FONT, FONT_SIZE), "stock locale lookup chooses the exact HIF font")
    unique = sorted({char for row in messages for char in row["text"] if not char.isspace()})
    outlines = Fixture(data, font)
    outlines.load_font()
    bitmaps = {char: glyph(data, font, outlines, char) for char in unique}
    assert_equal(bitmaps["o"]["digest_le_u32"], bitmaps["о"]["digest_le_u32"], "equal stock o outlines agree")
    assert_equal(bitmaps["e"]["digest_le_u32"], bitmaps["е"]["digest_le_u32"], "equal stock e outlines agree")
    assert_equal(bitmaps["c"]["digest_le_u32"], bitmaps["с"]["digest_le_u32"], "equal stock c outlines agree")
    summary = [{"selector": row["selector"], "text": row["text"], "lookup_steps": row["instructions"],
                "glyph_occurrences": dict(sorted(Counter(c for c in row["text"] if not c.isspace()).items())),
                "whitespace_occurrences": sum(c.isspace() for c in row["text"])} for row in messages]
    return {"image": {"size": SIZE, "sha256": SHA256}, "font_pointer": h(FONT), "resource": 150,
            "viewport": [WIDTH, HEIGHT], "matrix": list(MATRIX), "messages": summary, "bitmaps": bitmaps,
            "caps": {"per_raster_call_seconds": CALL_SECONDS, "instructions": INSTR_CAP},
            "limits": "Original locale lookup and stock per-glyph software rasterization into bounded host RAM. "
                      "Diagnostic transform/matrix; no stock phrase layout, GUI selection, GPU or LCD frame."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    args = p.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE+1)), ensure_ascii=False, indent=2))
        except (ValueError, ProbeFault) as exc:
            p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
