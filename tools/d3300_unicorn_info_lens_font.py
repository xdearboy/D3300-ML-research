#!/usr/bin/env python3
"""Resolve the real INFO text renderer and capture its original callback arguments."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_full_text import OBJECT, WINDOWS, memory_for
from d3300_unicorn_hif_glyph import FONT, FONT_SIZE
from d3300_unicorn_info_descriptor import REGISTRY, RESET, origin, rt
from d3300_unicorn_info_lcd_dispatch import RET, SP, arm_jump, thumb_jump
from d3300_unicorn_info_lens_layout import WARNING, fixture, parse
from d3300_unicorn_info_lens_position import stock_owner
from d3300_unicorn_info_lens_widget import DEST, WIDGET, copy_to_widget
from d3300_unicorn_info_lens_writer import LANGUAGE, LENS_ABSENT, fixed, locale_hook, replay

RENDER, SCENE, VIEW, ATTACHED, LINK, SURFACE, METADATA = (0x20020000+4096*i for i in range(7))
RENDER_TABLE, CALLBACK = 0x9166A6E0, 0x9163BCBC
FONT_ROUTE, STYLE_BIND = 0x9163B6A4, 0x916333D8
LIMIT = 3200
FONT_ARGS, FONT_CALLER, FONT_STACK, LOCALE_OBJECT = (0x20028000+4096*i for i in range(4))


def setup(data):
    mem, code = fixture(data, ((FONT_ROUTE, 0x9163B6C4),), ((0x9163BB54, 4),))
    mem.map(RENDER, bytes(1396), "rw")
    regs = [0]*15
    regs[4], regs[7], regs[8], regs[13] = RENDER, 0, 1, SP
    cpu, _, init = run_cpu(mem, regs, rt(FONT_ROUTE), rt(0x9163B6C4), code, thumb=False, limit=LIMIT)
    renderer = bytes(cpu.mem_read(RENDER, 1396))
    assert_equal(struct.unpack_from("<I", renderer)[0], rt(RENDER_TABLE), "stock renderer vtable installed")
    assert_equal(struct.unpack_from("<I", renderer, 1220)[0], 1, "stock constructor active bit")

    ws = ((STYLE_BIND, 0x916333EC), (0x91621C16, 0x91621C2E),
          (0x915E5A0A, 0x915E5A1C), (0x915E5A38, 0x915E5A44))
    mem, code = fixture(data, ws, ((0x91633DA4, 4),))
    mem.map(0x10128724, struct.pack("<II", 0, RENDER), "r")
    mem.map(VIEW, struct.pack("<5I", 0, 0, SCENE, 0, 0), "rw")
    mem.map(SCENE, bytes(280), "rw")
    regs = [VIEW]+[0]*12+[SP, RET]
    cpu, _, bind = run_cpu(mem, regs, rt(STYLE_BIND), rt(0x915E518C), code, thumb=False, limit=LIMIT)
    scene = bytes(cpu.mem_read(SCENE, 280))
    assert_equal(struct.unpack_from("<2I", scene, 160), (RENDER, 2), "actual scene bind selects mode two")
    return renderer, scene, {"renderer_constructor": loc(FONT_ROUTE), "slot": loc(RENDER_TABLE),
                             "callback": loc(CALLBACK), "factory_steps": len(init), "bind_steps": len(bind)}


def layout_abi(data, stock_widget, content, resource, renderer, scene, width, height, *, font_args=None):
    widget = bytearray(stock_widget)
    struct.pack_into("<I", widget, 104, ATTACHED)
    native = ((0x915CAC80, 0x915CAC92),)
    mem, code = fixture(data, native)
    mem.map(WIDGET, widget, "rw")
    mem.map(METADATA, struct.pack("<I", resource), "r")
    regs = [WIDGET, METADATA]+[0]*11+[SP, RET|1]
    cpu, _, meta = run_cpu(mem, regs, rt(0x915CAC80), rt(0x9162CE6C), code, limit=LIMIT)
    widget = bytearray(cpu.mem_read(WIDGET, len(widget)))
    assert_equal(struct.unpack_from("<I", widget, 284)[0], METADATA, "stock metadata setter holds renderer selector")

    return render_call(data, widget, content, resource, renderer, scene, width, height,
                       metadata_steps=len(meta), font_args=font_args)


def render_call(data, widget, content, resource, renderer, scene, width, height, *,
                metadata_steps, font_args, deferred=None, destination=DEST, metadata=METADATA):
    """Reuse the guarded mode-2 call, optionally entering via the original deferred refresh."""
    ws = ((0x915CA352, 0x915CA480), (0x915CA48C, 0x915CA496), (0x915E5704, 0x915E570C),
          (0x915CA1FA, 0x915CA204), (0x915CA21E, 0x915CA228), (0x915CA242, 0x915CA274),
          (0x915CA274, 0x915CA27E), (0x915CA29A, 0x915CA2AE), (0x915CA2AE, 0x915CA2BC),
          (0x915CA2D8, 0x915CA2E6), (0x915CA300, 0x915CA30E), (0x915CA32A, 0x915CA338),
          (0x9162D58E, 0x9162D596), (0x9162D5CA, 0x9162D5CE), (0x9160B240, 0x9160B26A),
          (0x9162D74C, 0x9162D75A), (0x915D2282, 0x915D22A2), (0x9161FF42, 0x9161FF46),
          (0x915D1B36, 0x915D1B62), (0x915E754C, 0x915E7576))
    if deferred is not None:
        ws += ((0x915CA684, 0x915CA6E6), (0x915CB09A, 0x915CB0B0), (0x915E62FC, 0x915E6306),
               (0x9162C406, 0x9162C40E), (0x9162C4D4, 0x9162C4E6), (0x9162EAE0, 0x9162EAE4))
    mem, code = fixture(data, ws, ((RENDER_TABLE, 8), (0x9162DB4C, 4)))
    mem.map(WIDGET, widget, "rw")
    mem.map(destination, content, "r")
    mem.map(RENDER, renderer, "r")
    mem.map(SCENE, scene, "r")
    linked = bytearray(28)
    struct.pack_into("<I", linked, 24, LINK)
    mem.map(ATTACHED, linked, "r")
    mem.map(LINK, struct.pack("<II", LINK+4, SURFACE), "r")
    surface = bytearray(277)
    struct.pack_into("<II", surface, 76, width, height)
    mem.map(SURFACE, surface, "r")
    mem.map(metadata, struct.pack("<I", resource), "r")
    error = 0x10128720
    mem.map(error, read(data, origin(error, RESET), 4), "rw")
    if deferred is None:
        entry, operation = 0x915CA352, 4
        regs = [WIDGET, SCENE, operation]+[0]*10+[SP, RET|1]
    else:
        entry, operation = 0x915CA6BE, 1
        regs = [WIDGET]+[0]*12+[SP, RET|1]
        for address, payload in deferred:
            mem.map(address, payload, "r")
    cpu, arm, trace = run_cpu(mem, regs, rt(entry), rt(CALLBACK), code, limit=LIMIT)
    reg = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4)]
    render, call_style, surface_args, caller = reg
    raw = bytes(cpu.mem_read(call_style, 56))
    got = struct.unpack_from("<14I", raw)
    out = struct.unpack("<6I", cpu.mem_read(surface_args, 24))
    state = struct.unpack("<5I", cpu.mem_read(caller, 20))
    assert_equal((render, got[:2], out[:4], state[:4]),
                 (RENDER, (destination, len(content)-1), (WIDGET+288, 0, width, height),
                  (WIDGET, 0, metadata, operation)), "stock renderer receives exact original text and parameters")
    assert_equal(got[12], 38, "stock widget passes first serialized style word unchanged")
    assert_equal(bytes(cpu.mem_read(got[0], got[1]+1)), content, "native UTF-16 bytes reach callback")
    if font_args is not None:
        font_args.append((raw, bytes(cpu.mem_read(caller, 20)), content, resource))
    return {"entry": loc(CALLBACK), "selector": resource, "caption_bytes": got[1],
            "first_style_word": got[12], "surface_size_fixture": list(out[2:4]), "operation": state[3],
            "native_metadata_setter_instructions": metadata_steps, "native_layout_call_instructions": len(trace)}


def font_selection(data, renderer, locale, call_args, caller, content, resource, *, selection_state=None,
                   destination=DEST, metadata=METADATA):
    # Starts at the actual A32 renderer's prepared argument handling, after
    # drawing-environment setup. No graphics hardware call is modeled here.
    mem = memory_for(data, None)
    rom_direct = ((0x902BCC4E, 0x902BCC68), (0x9012AE72, 0x9012AE8A))
    gui = ((0x9163BD20, 0x9163BD88), (0x9163BE24, 0x9163BE3C), (0x9163BE50, 0x9163BE6C),
           (0x91618EB0, 0x91618EB4))
    for start, stop in rom_direct:
        mem.map(start, read(data, start, stop-start), "x")
    for start, stop in gui:
        mem.map(rt(start), read(data, start, stop-start), "x")
    for address, size in ((0x902BCCBC, 8), (0x9012AEC4, 4), (0x9154AD7C, 4)):
        mem.map(address, read(data, address, size), "r")
    mem.map(rt(0x91618EB4), read(data, 0x91618EB4, 4), "r")
    ptr, _ = locale_hook(data)
    mem.map(REGISTRY-156+100, ptr, "r")
    mem.map(LANGUAGE, struct.pack("<I", locale), "r")
    mem.map(0x101273BC, struct.pack("<I", LOCALE_OBJECT), "r")
    text = bytearray(mem.read(OBJECT+n, 1, 0) for n in range(12))
    struct.pack_into("<I", text, 0, 0x9154AD70)
    mem.map(LOCALE_OBJECT, text, "r")
    mem.map(RENDER, renderer, "rw")
    mem.map(FONT_ARGS, call_args, "r")
    mem.map(FONT_CALLER, caller, "r")
    mem.map(FONT_STACK, bytes(4096), "rw")
    mem.map(destination, content, "r")
    mem.map(metadata, struct.pack("<I", resource), "r")
    reg = [0]*15
    sp = FONT_STACK + 0xE00
    reg[4], reg[5], reg[7], reg[13] = RENDER, FONT_ARGS, FONT_CALLER, sp
    code = (*WINDOWS, *rom_direct, *((rt(a), rt(b)) for a, b in gui))
    cpu, arm, trace = run_cpu(mem, reg, rt(0x9163BD20), rt(0x9163BE6C), code, thumb=False, limit=LIMIT)
    source = cpu.reg_read(arm.UC_ARM_REG_R10)
    size = struct.unpack("<I", cpu.mem_read(sp+216, 4))[0]
    font_at, font_size = struct.unpack("<II", cpu.mem_read(sp+16, 8))
    assert_equal((source, size, font_at, font_size, trace.count(0x90165AE8)),
                 (destination, len(content)-1, FONT, FONT_SIZE, 1),
                 "native renderer retains the exact UTF-16 span and resolves stock HIF")
    if selection_state is not None:
        selection_state.append((bytes(cpu.mem_read(FONT_STACK, 4096)),
                                bytes(cpu.mem_read(RENDER, len(renderer))), call_args))
    return {"entry": loc(0x9163BD20), "hif": loc(font_at), "hif_size": font_size,
            "native_renderer_instructions": len(trace), "preserved_utf16_bytes": size}


def verify(data):
    exact_image(data)
    assert_equal(u32(data, 0x9163BB54), rt(RENDER_TABLE), "original renderer vtable literal")
    assert_equal(u32(data, RENDER_TABLE), rt(CALLBACK), "original A32 renderer virtual slot zero")
    arm_jump(data, 0x9163307C, 0x9163B63C)
    fixed(data, 0x91633080, "040084e5", "initialized font renderer instance stored in global +4")
    fixed(data, 0x915CA47E, "b847", "stock text widget calls renderer virtual callback")
    thumb_jump(data, 0x915CA6BC, 0x915CA352)
    renderer, scene, setup_evidence = setup(data)
    parsed = []
    parse(data, WARNING, parsed_widget=parsed)
    _, owner = stock_owner(data)
    outcomes = []
    for language in (3, 15):
        actual, copied, forwarded = [], [], []
        replay(data, language, LENS_ABSENT, rendered_bytes=actual)
        copy_to_widget(data, *actual[0], widget_state=parsed[0], copied_widget=copied)
        abi = layout_abi(data, *copied[0], actual[0][1], renderer, scene, *owner["local_bounds"][2:],
                         font_args=forwarded)
        selection = font_selection(data, renderer, language, *forwarded[0])
        outcomes.append({"language": language, **abi, "font_selection": selection})
    return {"image": {"size": SIZE, "sha256": SHA256}, "binding": setup_evidence,
            "cases": outcomes, "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Stock renderer pointer installation, original native mode-2 widget ABI and its "
                      "real character/font selection branch. Allocation, frame context and callback prologue "
                      "are fixtures. No glyph placement, first visible frame or LCD presentation."}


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
