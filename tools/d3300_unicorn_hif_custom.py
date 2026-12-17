#!/usr/bin/env python3
"""Measure a short ASCII line on the host-only D3300 C1.02 HIF reference.

python3 -B tools/d3300_unicorn_hif_custom.py "$D3300_B_FIRMWARE" "DEVO / D3VO.RU"

Use the corrected Unicorn library from reports/d3300-c102-hif-raster.md.
The host supplies new text in scratch RAM, reuses the English warning style
and selects a white type-3 surface. No firmware or image is written. Normal
INFO uses type 5; this does not verify its pixels, boot behavior or timing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import string
from pathlib import Path

from d3300_info_table_evidence import SHA256, SIZE, assert_equal
from d3300_thumb_caption_probe import ProbeFault
from d3300_unicorn_hif_glyph import FONT_OBJECT, Fixture
from d3300_unicorn_hif_raster import FRAME, RasterFixture
from d3300_unicorn_info_lens_align import measure, stock_parameters
from d3300_unicorn_info_lens_line import RASTER_SECONDS, LineFixture, native_layout, reference_advance

# Host policy, not a claim about the full alphabet of the camera.
ALPHABET = string.ascii_uppercase + string.digits + " ./-"
MAX_UNITS = 24


def expected_path(outline: dict) -> dict:
    # Within this alphabet, only '0' has adjacent off-curve controls. The
    # native path adds an implicit on-curve midpoint. Predict it from the
    # decoded outline for comparison only; never change the guest's data.
    points, ends = [], []
    start = 0
    for end in outline["contour_ends"]:
        for i in range(start, end + 1):
            point = outline["points"][i]
            if i > start and not outline["flags"][i - 1] and not outline["flags"][i]:
                sums = [a + b for a, b in zip(points[-1], point)]
                if any(v % 2 for v in sums):
                    raise ProbeFault("unsupported fractional midpoint")
                points.append(tuple(v // 2 for v in sums))
            points.append(point)
        ends.append(len(points) - 1)
        start = end + 1
    return {"glyph_offset": outline["glyph_offset"], "points": points, "contour_ends": ends}


def verify(data: bytes, text: str) -> dict:
    if not 1 <= len(text) <= MAX_UNITS or not text.strip(" "):
        raise ProbeFault("expected 1 to 24 characters with at least one visible glyph")
    if any(c not in ALPHABET for c in text):
        raise ProbeFault("unsupported character: use A-Z, 0-9, space, dot, slash or hyphen")

    profiles = []
    font, evidence = native_layout(data, profiles=profiles)  # checks exact size and digest first
    caption = evidence["captions"][0]
    assert_equal(caption["language"], 3, "English stock style")
    sx, sy = caption["scale_16_16"]
    widget, frame, _ = profiles[0]
    params, meta = stock_parameters(data, widget, frame, (sx, sy))
    visible, height = meta["widget_size"]
    width, neg_height = meta["expanded_renderer_size"]
    assert_equal((width, neg_height, visible, height), (480, -40, 416, 40), "reference geometry")

    line = LineFixture(data, font, text.encode("utf-16-le"), (sx, sy))
    multiplier = line.mem.read(FONT_OBJECT + 100, 4, 0)
    advances = {c: line.advance(c) for c in sorted(set(text))}
    for c, advance in advances.items():
        assert_equal(advance, reference_advance(font, c, sx, multiplier), "native advance vs HIF table")
    fit = line.fit(visible)
    if fit["remaining"] or fit["units"] != len(text):
        raise ProbeFault("line exceeds the 416-pixel widget; refusing partial output")

    # Use the actual paragraph matrices, not hand-chosen widths or kerning.
    case = {"text": text, "scale_16_16": (sx, sy)}
    layout = measure(data, font, case, params)
    origins = layout["glyph_origins_16_16"]
    pen = 0
    for char, (x, _) in zip(text, origins, strict=True):
        assert_equal(x, (pen + 0xFFFF) & ~0xFFFF, "observed X vs cumulative fixed-point advances")
        pen += advances[char]
    assert_equal(pen, fit["extent_16_16"], "full native line extent")
    _, left, right, bottom, top = layout["native_measured_16_16"]
    if not (0 <= left < right <= visible << 16 and 0 <= bottom < top <= height << 16):
        raise ProbeFault("line bounds outside the widget; refusing partial output")

    outlines = Fixture(data, font)
    outlines.load_font()
    records = {c: expected_path(outlines.glyph(c)) for c in advances if c != " "}
    surface = bytes(width * height * 4)
    for char, (x, y) in zip(text, origins, strict=True):
        if char == " ":
            continue
        # The host flips bottom-up Y and retains the full u32 destination.
        matrix = (sx, 0, x, 0, -sy, (height << 16) - y, 3)
        raster = RasterFixture(data, font, matrix=matrix, wall_seconds=RASTER_SECONDS,
                               viewport=(width, height), initial_frame=surface)
        raster.render(char, expected_outline=records[char])
        updated = raster.get(FRAME, len(surface))
        if updated == surface:
            raise ProbeFault("visible glyph contributed no coverage")
        surface = updated

    alpha = surface[::4]
    if any(surface[k::4] != alpha for k in range(1, 4)):
        raise ProbeFault("unexpected non-white type-3 output")
    rows = [alpha[i:i + width] for i in range(0, len(alpha), width)]
    if any(any(row[visible:]) for row in rows):
        raise ProbeFault("coverage crossed the right edge")
    crop = b"".join(row[:visible] for row in rows)
    return {
        "scope": "host-only HIF type 3; not INFO type 5, boot, LCD or timing",
        "stock_b_sha256": SHA256, "text": text, "widget": [visible, height],
        "surface": [width, height], "placed_units": layout["placed_utf16_units"],
        "draws": len(text) - text.count(" "), "advance_16_16": advances,
        "extent_16_16": pen, "origins_16_16": origins,
        "nonzero_pixels": sum(map(bool, crop)), "sha256_alpha": hashlib.sha256(crop).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("text", help="1-24 characters: uppercase ASCII, digits, space, dot, slash, hyphen")
    args = parser.parse_args()
    try:
        with args.firmware.open("rb") as src:
            result = verify(src.read(SIZE + 1), args.text)
    except (OSError, ProbeFault) as exc:
        parser.exit(1, f"{exc}\n")
    except (ValueError, StopIteration, AssertionError):
        parser.exit(1, "stock image or HIF check failed; no result\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
