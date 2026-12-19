#!/usr/bin/env python3
"""Synthetic INFO-screen startup preview. Never reads or writes camera firmware."""

import argparse
import base64
import json
from pathlib import Path
import struct
import zlib
from dataclasses import asdict, dataclass
from xml.etree import ElementTree as ET

CUSTOM = "D3VO.RU"
NO_LENS = "Объектив не присоединен"
HOLD_MS = 1000
STRIP_BG = "#e1edf0"
STRIP = {"x": 30, "y": 181, "width": 300, "height": 26, "rx": 4}


@dataclass(frozen=True)
class Sample:
    at_ms: int
    accepted: bool
    stock_warning: bool
    presented: bool = True


@dataclass(frozen=True)
class Frame:
    at_ms: int
    accepted: bool
    screen_visible: bool
    caption: str | None
    presented: bool
    since_first_info_ms: int | None


def preview(samples, *, hold_ms=HOLD_MS, custom_enabled=True):
    """Project samples onto a separate simulated display, not a Nikon timeline."""
    if type(hold_ms) is not int or hold_ms <= 0:
        raise ValueError("hold_ms must be a positive integer")
    previous = -1
    started_ms = None
    caption = None
    for sample in samples:
        if type(sample.at_ms) is not int or sample.at_ms <= previous:
            raise ValueError("sample times must be nonnegative and strictly increasing")
        previous = sample.at_ms
        # An accepted rendering command is not proof that INFO was shown.
        presented = sample.accepted and sample.presented
        if presented:
            if started_ms is None:
                started_ms = sample.at_ms
            if custom_enabled and sample.at_ms - started_ms < hold_ms:
                caption = CUSTOM
            else:
                caption = NO_LENS if sample.stock_warning else None
        elapsed = None if started_ms is None else sample.at_ms - started_ms
        yield Frame(sample.at_ms, sample.accepted, started_ms is not None, caption,
                    presented, elapsed)


def fixture():
    # Arbitrary simulation clock. Only offsets from first presentation are displayed.
    return [
        Sample(0, True, True, presented=False),
        Sample(1, True, True),
        Sample(1000, True, True),
        Sample(1001, True, True),
    ]


def node(parent, name, **attrs):
    return ET.SubElement(parent, name, {key.replace("_", "-"): str(value)
                                        for key, value in attrs.items()})


def label(parent, x, y, value, *, size=15, color="#e2ecef", center=False):
    attrs = {"text_anchor": "middle"} if center else {}
    node(parent, "text", x=x, y=y, font_size=size, fill=color, **attrs).text = value


def openvg_caption_uri(ppm):
    """Encode the harness's exact RGB output as an inline, dependency-free PNG."""
    w, h = 480, 40
    header = b"P6\n480 40\n255\n"
    if not ppm.startswith(header) or len(ppm) != len(header) + w * h * 3:
        raise ValueError("expected the OpenVG harness's 480×40 binary PPM")
    rgb = ppm[len(header):]
    background = bytes.fromhex(STRIP_BG[1:])
    if rgb[:3] != background or rgb == background * (w * h):
        raise ValueError("expected the harness's non-blank INFO caption, not the sample or blank mode")

    def chunk(tag, payload):
        return (struct.pack(">I", len(payload)) + tag + payload
                + struct.pack(">I", zlib.crc32(tag + payload)))

    scan = b"".join(b"\x00" + rgb[offset:offset + w * 3]
                    for offset in range(0, len(rgb), w * 3))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(scan)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def render_sheet(frames, *, openvg_caption=None, stock_reference=False):
    size = 800
    row_size = 246
    height = 120 + ((len(frames) + 1) // 2) * row_size
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg",
                     viewBox=f"0 0 {size} {height}", width=str(size), height=str(height),
                     role="img", attrib={"aria-labelledby": "title desc"})
    if openvg_caption is not None:
        svg.set("xmlns:xlink", "http://www.w3.org/1999/xlink")
        definitions = node(svg, "defs")
        caption_clip = node(definitions, "clipPath", id="info-caption-clip")
        # Leave the SVG strip's corners alone; matching raster background
        # inside this inset keeps only the lettering visible as a change.
        node(caption_clip, "rect", x=STRIP["x"] + 4, y=STRIP["y"] + 3,
             width=STRIP["width"] - 8, height=STRIP["height"] - 6)
    heading = "Штатный экран INFO" if stock_reference else "Надпись на экране INFO"
    node(svg, "title", id="title").text = f"Nikon D3300 · {heading}"
    node(svg, "desc", id="desc").text = (
        "Хостовый макет: первое INFO сразу показывает предупреждение внизу."
        if stock_reference else "Хостовый макет: D3VO.RU на первом показанном INFO, "
        "через секунду на той же полосе штатное предупреждение. Не съёмка камеры."
    )
    node(svg, "rect", width=size, height=height, rx=18, fill="#131819")
    art = node(svg, "g", font_family="DejaVu Sans, sans-serif")
    label(art, 32, 38, "NIKON D3300  /  МАКЕТ", size=13, color="#9ab2bc")
    label(art, 32, 73, heading, size=29)
    for index, frame in enumerate(frames):
        x, y = 32 + 376 * (index % 2), 100 + row_size * (index // 2)
        panel = node(art, "g", transform=f"translate({x} {y})",
                     data_at_ms=frame.at_ms, data_accepted=str(frame.accepted).lower(),
                     data_presented=str(frame.presented).lower())
        if frame.since_first_info_ms is None:
            label(panel, 0, 17, "До первого INFO", size=17)
        elif stock_reference:
            label(panel, 0, 17, "Первый показ INFO", size=17)
        else:
            label(panel, 0, 17, f"+{frame.since_first_info_ms} мс", size=17)
            explanation = ("штатный текст" if frame.caption == NO_LENS else
                           "стартовый текст" if frame.caption == CUSTOM else "без предупреждения")
            label(panel, 110, 17, explanation, size=13, color="#9ab2bc")
        node(panel, "rect", y=33, width=360, height=193, rx=12, fill="#090d0d", stroke="#324248")
        node(panel, "rect", x=8, y=41, width=344, height=177, rx=5,
             fill="#0d1316" if not frame.screen_visible else "#18364a")
        if not frame.screen_visible:
            label(panel, 180, 138, "INFO ещё не показан", color="#88a0aa", center=True)
            continue
        label(panel, 24, 66, "INFO", size=13, color="#bbdce9")
        label(panel, 180, 128, "F––", size=44, center=True)
        node(panel, "line", x1=24, y1=149, x2=336, y2=149, stroke="#7392a2")
        label(panel, 26, 169, "RAW", size=13, color="#bbdce9")
        label(panel, 277, 169, "ISO AUTO", size=13, color="#bbdce9")
        if frame.caption is None:
            continue
        node(panel, "rect", id=f"warning-strip-{index}", **STRIP, fill=STRIP_BG)
        if openvg_caption is not None and frame.caption == CUSTOM:
            rendered = node(panel, "image", x=30, y=181.5, width=300, height=25,
                            clip_path="url(#info-caption-clip)", aria_label=CUSTOM, role="img")
            rendered.set("xlink:href", openvg_caption)
        else:
            label(panel, 40, 199, frame.caption, color="#132a35")
    note = ("Хостовый макет по наблюдению владельца · без замера запуска"
            if stock_reference else "Время от первого показа INFO в модели · не замер запуска камеры")
    label(art, 32, height - 19, note, size=13, color="#9ab2bc")
    return ET.tostring(svg, encoding="unicode")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("svg", "json"), default="svg")
    parser.add_argument("--openvg-caption", type=Path, metavar="PPM",
                        help="embed actual --open-sans-info RGB output in SVG custom-caption frames")
    parser.add_argument("--stock-reference", action="store_true",
                        help="show the observed stock order without a custom caption")
    args = parser.parse_args()
    if args.stock_reference and args.openvg_caption is not None:
        parser.error("--stock-reference does not use a custom OpenVG caption")
    caption = None
    if args.openvg_caption is not None:
        if args.format != "svg":
            parser.error("--openvg-caption is only available for SVG")
        try:
            caption = openvg_caption_uri(args.openvg_caption.read_bytes())
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    samples = fixture()[:2] if args.stock_reference else fixture()
    frames = list(preview(samples, custom_enabled=not args.stock_reference))
    if args.format == "json":
        print(json.dumps({"synthetic": True, "hold_ms": 0 if args.stock_reference else HOLD_MS,
                          "frames": [asdict(frame) for frame in frames]},
                         ensure_ascii=False, indent=2))
    else:
        print(render_sheet(frames, openvg_caption=caption, stock_reference=args.stock_reference))


if __name__ == "__main__":
    main()
