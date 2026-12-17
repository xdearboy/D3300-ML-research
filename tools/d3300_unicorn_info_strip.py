#!/usr/bin/env python3
"""Replay a one-second INFO caption and restoration on the host. No firmware output."""
from __future__ import annotations

import argparse
import copy
import json
import struct
from pathlib import Path

from d3300_info_overlay_gate import StartupOverlay
from d3300_info_table_evidence import SHA256, SIZE, assert_equal
from d3300_thumb_caption_probe import ProbeFault, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_hif_custom import ALPHABET, MAX_UNITS
from d3300_unicorn_hif_glyph import check_layout
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_lcd_dispatch import RET, SP
from d3300_unicorn_info_lens_align import measure, paragraph, stock_parameters
from d3300_unicorn_info_lens_draw import Run
from d3300_unicorn_info_lens_font import ATTACHED, SCENE, font_selection, render_call, setup
from d3300_unicorn_info_lens_layout import WARNING, fixture, parse
from d3300_unicorn_info_lens_line import LineFixture
from d3300_unicorn_info_lens_position import OWNER, PARENT, position, stock_owner
from d3300_unicorn_info_lens_scale import scale_values
from d3300_unicorn_info_lens_widget import (
    ALLOCATE, BYTE_COPY, CONTEXT, DEST, RESUME, SOURCE, WIDGET,
)
from d3300_unicorn_info_lens_writer import ADJACENT, LENS_ABSENT
from d3300_unicorn_info_property596 import FIRST, callback_pointer, row45
from d3300_unicorn_info_strip_dispatch import TEXT_COMMAND, TEXT_RECORD as RECORD, dispatch

EMPTY = 0x78000050
RU = 15
START, END = 0x9163E98C, 0x9163EA0C
RELEASE, FREED, VISIBLE = 0x916304DE, 0x9162D742, 0x91620974
UPDATE = (
    (START, 0x9163E9CC), (0x9163E9D8, END), (0x91618D70, 0x91618D74),
    (0x915CAC80, 0x915CAC9A), (0x9162CE6C, 0x9162CEAC), (0x9162EAE0, 0x9162EAE4),
    (0x9162C406, 0x9162C40E), (0x915CA9F0, 0x915CAA06), (0x915CAA2C, 0x915CAA60),
    (0x9162D6EE, 0x9162D74A), (0x91609926, 0x9160993E), (0x9162D586, 0x9162D58A),
    (0x915CA7EC, 0x915CA80A), (0x915CB09A, 0x915CB0B0), (0x9162C4D4, 0x9162C4E6),
    (0x915E62FC, 0x915E6306), (VISIBLE, 0x916209B0), (0x9162050C, 0x9162052C),
)


class Strip:
    """One parsed widget across frames, two alternating host allocation slots."""

    def __init__(self, data):
        exact_image(data)
        self.data = data
        parsed = []
        info = parse(data, WARNING, parsed_widget=parsed)
        owner, bounds = stock_owner(data)
        self.canvas = bounds["local_bounds"][2:]
        self.box = position(data, parsed[0], owner)["output"][:2] + info["fields_116_120"]
        assert_equal(self.box, [106, 430, 416, 40], "native INFO warning box")
        self.widget, self.parent, self.owner = bytearray(parsed[0]), bytearray(64), bytearray(owner)
        self.renderer, scene, _ = setup(data)
        self.scene = bytearray(scene)
        # Host supplies links and selects the deferred redraw environment.
        struct.pack_into("<I", self.widget, 52, PARENT)
        struct.pack_into("<I", self.widget, 104, ATTACHED)
        struct.pack_into("<I", self.widget, 216, CONTEXT)
        struct.pack_into("<II", self.parent, 36, 46, 157)
        struct.pack_into("<I", self.parent, 52, OWNER)
        struct.pack_into("<I", self.owner, 48, SCENE)
        self.scene[208] = 1
        self.content = b""

    def update(self, source, resource, command):
        self.widget, route = dispatch(self.data, command, self.widget, self.parent, self.owner)
        assert_equal(bool(source), command == TEXT_COMMAND, "stock command and payload agree")
        if not source:
            # The stock type-1 callback hides both elements, not a zero-length replacement.
            retained = struct.unpack_from("<I", self.widget, 224)[0]
            return {"bytes": retained, "release_requested": False, "visible": False,
                    "dirty": bool(route["hide_calls"]), "route": route}
        old, length = struct.unpack_from("<II", self.widget, 220)
        prior = old if length else None
        destination = DEST if prior != DEST else DEST+0x3000
        mem, windows = fixture(self.data, UPDATE, ((0x91618D74, 4),))
        mem.map(WIDGET, self.widget, "rw")
        mem.map(PARENT, self.parent, "r")
        mem.map(OWNER, self.owner, "rw")
        mem.map(SCENE, self.scene, "r")
        mem.map(RECORD, struct.pack("<4I", SOURCE, 0, len(source), resource), "r")
        mem.map(SOURCE, source, "r")
        if prior:
            mem.map(prior, self.content, "r")
        trace, regs = [], [0]*15
        regs[4], regs[7], regs[13], regs[14] = RECORD, WIDGET, SP, RET

        def step(begin, end):
            cpu, arm, part = run_cpu(mem, regs, rt(begin), end, windows, limit=1800, thumb=begin != START)
            trace.extend(part)
            for region in mem.regions:
                if "w" in region.mode:
                    region.data[:] = cpu.mem_read(region.base, len(region.data))
            regs[:13] = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(13)]
            regs[13:] = cpu.reg_read(arm.UC_ARM_REG_SP), cpu.reg_read(arm.UC_ARM_REG_LR)
            return cpu

        step(START, rt(ALLOCATE))
        assert_equal((regs[0], regs[1], regs[14]), (CONTEXT, len(source)+1, rt(RESUME)|1),
                     "native allocation request")
        mem.map(destination, b"\xCC"*(len(source)+1), "rw")
        regs[0], begin = destination, RESUME
        if prior:
            step(begin, rt(RELEASE))
            assert_equal((regs[0], regs[1], regs[14]), (CONTEXT, prior, rt(FREED)|1),
                         "native release request for prior buffer")
            # A subsequent read from the released allocation must fault, not pass on stale bytes.
            mem.regions[:] = [region for region in mem.regions if region.base != prior]
            regs[0], begin = 0, FREED
        cpu = step(begin, rt(END))
        assert_equal((regs[0], regs[13], cpu.mem_read(WIDGET+112, 1)[0]), (1, SP, 1),
                     "native renderer selected visible text")
        widget = bytes(cpu.mem_read(WIDGET, len(self.widget)))
        actual = bytes(cpu.mem_read(destination, len(source)+1))
        assert_equal((struct.unpack_from("<II", widget, 220), actual, trace.count(rt(BYTE_COPY))),
                     ((destination, len(source)), source+b"\0", len(source)), "native live replacement")
        assert_equal((widget[112], widget[280], cpu.mem_read(OWNER+56, 1)[0]),
                     (1, 0, 1), "native visibility, deferred flag and dirty owner")
        assert_equal(struct.unpack_from("<I", widget, 284)[0], RECORD+12, "native record selector")
        assert_equal((self.owner[56], trace.count(rt(0x915CA804))), (0, 1),
                     "native setter took deferred redraw on a clean host owner")
        self.widget, self.content = widget, actual
        self.dirty_owner = bytes(cpu.mem_read(OWNER, len(self.owner)))
        self.metadata_steps = trace.index(rt(0x9162CE6C)) - trace.index(rt(0x915CAC80))
        return {"bytes": len(source), "release_requested": bool(prior), "visible": bool(widget[112]),
                "dirty": True, "steps": len(trace), "route": route}

    def render(self, resource):
        dest = struct.unpack_from("<I", self.widget, 220)[0]
        pointers = dict(destination=dest, metadata=RECORD+12)
        args, selected = [], []
        abi = render_call(self.data, self.widget, self.content, resource, self.renderer, self.scene,
                          *self.canvas, metadata_steps=self.metadata_steps, font_args=args, **pointers,
                          deferred=((PARENT, self.parent), (OWNER, self.dirty_owner)))
        font_selection(self.data, self.renderer, RU, *args[0], selection_state=selected, **pointers)
        scale = scale_values(self.data, *selected[0], resource=resource)["scale_16_16"]
        params, style = stock_parameters(self.data, self.widget, selected[0][0], scale)
        raw = args[0][2][:-1]
        text = raw.decode("utf-16le")
        font = check_layout(self.data)
        fit = LineFixture(self.data, font, raw, scale).fit(self.box[2])
        if fit["remaining"] or fit["units"] != len(text):
            raise ProbeFault("line exceeds the 416-pixel INFO widget")
        case = {"text": text, "scale_16_16": scale}
        layout = measure(self.data, font, case, params)
        _, left, right, bottom, top = layout["native_measured_16_16"]
        if not (0 <= left < right <= self.box[2] << 16 and 0 <= bottom < top <= self.box[3] << 16):
            raise ProbeFault("glyphs outside INFO strip")
        line, windows, _, _ = paragraph(self.data, font, case, params)
        run = Run(self.data, line, windows)
        context, registry, _, _ = run.context()
        run.font_aux(context, registry)
        surface = run.select_surface(*style["expanded_renderer_size"])
        run.create_glyph_handle(registry)
        glyph = run.route_glyph(font, text)
        return {"text": text, "operation": abi["operation"], "surface_type": surface["type"],
                "extent_16_16": fit["extent_16_16"], "placed": layout["placed_utf16_units"],
                "first_glyph": glyph}


def validate(text):
    if not 1 <= len(text) <= MAX_UNITS or text[0] == " " or any(c not in ALPHABET for c in text):
        raise ProbeFault("expected 1-24 characters from A-Z, 0-9, space, ./-; start with a visible glyph")


class Replay:
    """Host clock and policy. Only stock no-lens/empty fixtures permit the splash."""

    def __init__(self, data, text):
        validate(text)
        self.strip = Strip(data)
        self.cb = callback_pointer(data)
        self.timer = StartupOverlay(text)
        self.timer.begin_boot(1, 0)
        self.last = None

    def frame(self, now_ms, status, *, bank=None, present=None):
        """Compose and check a native candidate before calling a host-only sink.

        Return None if the sink declines it. Do not retain the candidate widget
        or consume the one-shot on a declined presentation.
        """
        if status not in (LENS_ABSENT, EMPTY, ADJACENT):
            raise ProbeFault("unsupported INFO fixture")
        observed = []
        steps = row45(self.strip.data, self.cb, cache=FIRST if bank is None else None, status=status,
                      language=RU, bank=bank, selected=observed)
        eligible, (stock, resource), command = observed[0]
        # Restrict the custom branch to verified no-lens and empty cases.
        timer = copy.copy(self.timer)
        timer.observe("ordinary-info-output", 1, now_ms, accepted=True)
        if not eligible or (status, resource) not in ((LENS_ABSENT, 150), (EMPTY, 0)):
            timer.observe("screen-replaced", 1, now_ms)
        overlay = timer.text_at(1, now_ms)
        if overlay:
            # 150 selects the measured locale/style. The custom bytes do not replace a ROM resource.
            source, selector = overlay.encode("utf-16le"), 150
        else:
            source, selector = stock, resource
        frame = {"ms": now_ms, "stock_resource": resource or None, "formatter_steps": steps,
                 "mode": "overlay" if overlay else "warning" if stock else "blank",
                 "text": source.decode("utf-16le") if source else None}
        candidate = self.strip
        if self.last != (source, selector):
            # Reject the entire candidate (e.g. overflow) before publishing any partial host state.
            candidate = copy.copy(self.strip)
            frame["widget"] = candidate.update(source, selector, TEXT_COMMAND if overlay else command)
            if source:
                frame["draw"] = candidate.render(selector)
                assert_equal(frame["draw"]["text"], frame["text"], "selected bytes reached native layout")
        if present is not None and not present(frame):
            self.timer.observe("ordinary-info-output", 1, now_ms, accepted=False)
            return None
        self.strip, self.last, self.timer = candidate, (source, selector), timer
        return frame


def verify(data, text, *, restore="warning"):
    run = Replay(data, text)
    status = {"warning": LENS_ABSENT, "blank": EMPTY}[restore]
    frames = [run.frame(0, LENS_ABSENT), run.frame(999, status), run.frame(1000, status)]
    assert_equal([f["mode"] for f in frames], ["overlay", "overlay", restore], "host clock transition")
    assert_equal(("widget" in frames[1], frames[2]["widget"]["release_requested"]),
                 (False, restore == "warning"), "no duplicate rewrite; release only on replacement")
    return {"image": SHA256, "widget": "TXT_Err_Popup", "id": WARNING[2], "box": run.strip.box,
            "frames": frames, "limits": "Host clock relative to first accepted INFO event. Seeded status, "
            "widget links, heap returns and deferred scene. Stock calls in slices; first glyph reaches "
            "OpenVG, no GPU pixels, physical LCD, actual boot or camera modification."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("text")
    parser.add_argument("--restore", choices=("warning", "blank"), default="warning")
    args = parser.parse_args()
    try:
        with args.firmware.open("rb") as stream:
            result = verify(stream.read(SIZE+1), args.text, restore=args.restore)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (ValueError, ProbeFault, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
