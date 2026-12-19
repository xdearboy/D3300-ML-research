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


@dataclass(frozen=True)
class Sample:
    at_ms: int
    accepted: bool
    stock_warning: bool


@dataclass(frozen=True)
class Frame:
    at_ms: int
    accepted: bool
    screen_visible: bool
    caption: str | None


def preview(samples, *, hold_ms=HOLD_MS):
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
        if sample.accepted:
            if started_ms is None:
                started_ms = sample.at_ms
            if sample.at_ms - started_ms < hold_ms:
                caption = CUSTOM
            else:
                caption = NO_LENS if sample.stock_warning else None
        yield Frame(sample.at_ms, sample.accepted, started_ms is not None, caption)


def fixture():
    # Times from the host example, not measurements of power-on or LCD latency.
    return [
        Sample(80, False, True),
        Sample(125, True, True),
        Sample(1124, True, True),
        Sample(1125, True, True),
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
    background = bytes((156, 221, 230))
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


def render_sheet(frames, *, openvg_caption=None):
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
        node(caption_clip, "rect", x=30, y=181, width=300, height=26, rx=4)
    node(svg, "title", id="title").text = "Nikon D3300 · макет стартовой плашки"
    node(svg, "desc", id="desc").text = (
        "Хостовый макет: пустой экран, D3VO.RU, D3VO.RU, штатное предупреждение. "
        "Синтетическое время, не съёмка камеры."
    )
    node(svg, "rect", width=size, height=height, rx=18, fill="#131819")
    art = node(svg, "g", font_family="DejaVu Sans, sans-serif")
    label(art, 32, 38, "NIKON D3300  /  МАКЕТ", size=13, color="#9ab2bc")
    label(art, 32, 73, "Стартовая плашка", size=29)
    for index, frame in enumerate(frames):
        x, y = 32 + 376 * (index % 2), 100 + row_size * (index // 2)
        panel = node(art, "g", transform=f"translate({x} {y})",
                     data_at_ms=frame.at_ms, data_accepted=str(frame.accepted).lower())
        label(panel, 0, 17, f"{frame.at_ms} мс", size=17)
        explanation = ("кадр отклонён" if not frame.accepted else
                       "штатный текст" if frame.caption == NO_LENS else
                       "стартовый текст" if frame.caption == CUSTOM else
                       "без предупреждения")
        label(panel, 110, 17, explanation, size=13, color="#9ab2bc")
        node(panel, "rect", y=33, width=360, height=193, rx=12, fill="#090d0d", stroke="#324248")
        node(panel, "rect", x=8, y=41, width=344, height=177, rx=5,
             fill="#0d1316" if not frame.screen_visible else "#18364a")
        if not frame.screen_visible:
            label(panel, 180, 138, "кадр ещё не принят", color="#88a0aa", center=True)
            continue
        label(panel, 24, 66, "INFO", size=13, color="#bbdce9")
        label(panel, 180, 128, "F––", size=44, center=True)
        node(panel, "line", x1=24, y1=149, x2=336, y2=149, stroke="#7392a2")
        label(panel, 26, 169, "RAW", size=13, color="#bbdce9")
        label(panel, 277, 169, "ISO AUTO", size=13, color="#bbdce9")
        if frame.caption is None:
            continue
        node(panel, "rect", x=30, y=181, width=300, height=26, rx=4,
             fill="#e1edf0" if frame.caption == NO_LENS else "#9cdde6")
        if openvg_caption is not None and frame.caption == CUSTOM:
            rendered = node(panel, "image", x=30, y=181.5, width=300, height=25,
                            clip_path="url(#info-caption-clip)", aria_label=CUSTOM, role="img")
            rendered.set("xlink:href", openvg_caption)
        else:
            label(panel, 180, 199, frame.caption, color="#132a35", center=True)
    label(art, 32, height - 19, "Хостовая модель · не запись камеры и не замер её запуска",
          size=13, color="#9ab2bc")
    return ET.tostring(svg, encoding="unicode")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("svg", "json"), default="svg")
    parser.add_argument("--openvg-caption", type=Path, metavar="PPM",
                        help="embed actual --open-sans-info RGB output in SVG custom-caption frames")
    args = parser.parse_args()
    caption = None
    if args.openvg_caption is not None:
        if args.format != "svg":
            parser.error("--openvg-caption is only available for SVG")
        try:
            caption = openvg_caption_uri(args.openvg_caption.read_bytes())
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    frames = list(preview(fixture()))
    if args.format == "json":
        print(json.dumps({"synthetic": True, "hold_ms": HOLD_MS,
                          "frames": [asdict(frame) for frame in frames]},
                         ensure_ascii=False, indent=2))
    else:
        print(render_sheet(frames, openvg_caption=caption))


if __name__ == "__main__":
    main()
