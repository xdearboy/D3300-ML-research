#!/usr/bin/env python3
"""Replay actual stock INFO no-lens formatter and locale lookup in a guarded fixture."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, adjust_offset, assert_equal, h, read, u32
from d3300_lens_warning_evidence import CODE_UNITS, decode_units, read_layout
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_full_text import OBJECT, OUTPUT, SCRATCH_BYTES, STACK_TOP, WINDOWS, memory_for
from d3300_unicorn_info_descriptor import REGISTRY, RESET, origin, rt
from d3300_unicorn_info_lcd_dispatch import RET, arm_jump

CALLBACKS, SLOT, WRITER = 0x1011F958, 0x1011F9B4, 0x903D9F70
BLOCKS, SYMBOLS, MODELS = 0x9127E68C, 0x9123A21C, 0x9102A814
GRAPHICS, PAYLOAD, TEXT_RECORD, PRIVATE = (0x20007000 + 4096 * i for i in range(4))
STATUS, LANGUAGE = 0x101246E4, 0x101273E8
LENS_ABSENT, ADJACENT = 0x7800005C, 0x7800005D
ELIGIBLE_PROPERTY_VALUE = 0x800003F1
FIXTURE_ROW = 0x91231A8C
LIMIT = 1600


def fixed(data, at, hex_bytes, meaning):
    expected = bytes.fromhex(hex_bytes)
    assert_equal(read(data, at, len(expected)), expected, meaning)
    return {**loc(at), "observed": meaning}


def layout(data):
    adjust_offset(data, 0x90021582, 0x90021610, BLOCKS)
    adjust_offset(data, 0x900215B6, 0x90021644, SYMBOLS)
    adjust_offset(data, 0x900215CE, 0x9002165C, CALLBACKS)
    assert_equal(CALLBACKS + 4 * (28-5), SLOT, "type 28 pointer offset")
    assert_equal(u32(data, origin(SLOT, RESET)), WRITER, "reset-copied writer")
    rows = []
    for template in (0x1A3, 0x1A4, 0x238, 0x239, 0x23C, 0x23D):
        metadata = u32(data, MODELS + template*44 + 40)
        name = u32(data, metadata+24)
        assert_equal(read(data, name, 14), b"ScrPSD_Screen\0", "real base INFO objects")
        script = u32(data, BLOCKS + 4*template)
        ids, n = struct.unpack("<2I", read(data, SYMBOLS+8*template, 8))
        assert_equal(n > 45, True, "widget rows in actual template")
        for role, index, symbol in (("warning geometry", 44, 0x800003A1), ("localized text", 45, 0x800003A2)):
            assert_equal(struct.unpack("<3I", read(data, script+12*index, 12)),
                         (0xFFFFFFFF, 28, 0), "registered callback type 28")
            assert_equal(struct.unpack("<2I", read(data, ids+8*index, 8)),
                         (symbol, 0xFFFFFFFF), "original 8-byte formatter input")
            rows.append({"template": h(template), "index": index, "role": role,
                         "script": loc(script+12*index), "input": loc(ids+8*index), "symbol": h(symbol)})
    fixed(data, 0x9003E9DA, "606f3c90", "callback list transferred to GUI registry +84")
    fixed(data, 0x9165E5CC, "547091e5", "load custom formatter table at registry +84")
    fixed(data, 0x9165E6B0, "00018720f02c9f350830a0e114c01025", "type-5+ indexes custom formatters")
    fixed(data, 0x9165E6CC, "3cff2fe1", "invoke the registered formatter")
    assert_equal(read(data, 0x901E4428, 14), b"TXT_Err_Popup\0", "actual named warning object")
    fixed(data, 0x901E422C, "7d1f8fe2", "geometry helper names TXT_Err_Popup")
    fixed(data, 0x903DA128, "220381e25c0050e29640a003", "status 0x7800005C maps to localized resource 150")
    assert_equal(u32(data, 0x903DA670)+16, STATUS, "formatter reads absolute cached status field")
    assert_equal(u32(data, 0x903DA61C), ELIGIBLE_PROPERTY_VALUE, "accepted view-property value")
    arm_jump(data, 0x903DA07C, 0x901E421C)
    arm_jump(data, 0x903DA260, 0x902256EC)
    arm_jump(data, 0x9160DF1C, 0x91618EB0)
    return {"callback_slot": {**loc(origin(SLOT, RESET)), "ram": h(SLOT), "writer": loc(WRITER)},
            "rows": rows, "scene_geometry_object": loc(0x901E4428), "language_call": loc(0x903DA260)}


def locale_hook(data):
    from d3300_thumb_caption_probe import Memory

    windows = ((0x9012AEA2, 0x9012AEBE),)
    memory = Memory()
    memory.map(windows[0][0], read(data, windows[0][0], 28), "x")
    scratch = 0x20003000
    memory.map(scratch, bytes(160), "rw")
    regs = [0]*15
    regs[1], regs[13], regs[14] = scratch, STACK_TOP, RET|1
    cpu, _, trace = run_cpu(memory, regs, windows[0][0], RET, windows, limit=LIMIT)
    pointer = bytes(cpu.mem_read(scratch+100, 4))
    assert_equal(struct.unpack("<I", pointer)[0], 0x9012AE73, "original installed locale callback")
    return pointer, len(trace)


def replay(data, selector, status, *, enabled=True, callback_live=True, rendered_bytes=None,
           run_formatter=run_cpu):
    configured, configure_steps = locale_hook(data)
    mem = memory_for(data, None)
    actual_text = bytearray(mem.read(OBJECT+n, 1, 0) for n in range(12))
    struct.pack_into("<I", actual_text, 0, 0x9154AD70)
    # Replace the host-only CGUICText fixture vptr while preserving its original scratch buffers.
    text_vptr = 0x2000B000
    mem.map(text_vptr, actual_text, "r")
    plain = ((WRITER, 0x903DA288), (0x902257B4, 0x902257B8), (0x9022578C, 0x90225790),
             (0x9022574C, 0x90225750), (0x902256EC, 0x902256F0), (0x902BCC4E, 0x902BCC68),
             (0x902BCC30, 0x902BCC34), (0x9012AE72, 0x9012AE8A))
    relocated = ((0x9160F37C, 0x9160F384), (0x9160F570, 0x9160F57C),
                 (0x9160F514, 0x9160F518), (0x9160F51C, 0x9160F56C),
                 (0x916362EC, 0x91636344), (0x9160DF10, 0x9160DF20),
                 (0x91618EB0, 0x91618EB4))
    for a, b in plain:
        mem.map(a, read(data, a, b-a), "x")
    for a, b in relocated:
        mem.map(rt(a), read(data, a, b-a), "x")
    for addr, n in ((0x903DA61C, 4), (0x903DA668, 0x28),
                    (0x902257B8, 4), (0x90225790, 4), (0x90225750, 4),
                    (0x902256F0, 4), (0x902BCCBC, 8), (0x9012AEC4, 4), (0x9154AD7C, 4),
                    (FIXTURE_ROW, 8)):
        mem.map(addr, read(data, addr, n), "r")
    mem.map(rt(0x91618EB4), read(data, 0x91618EB4, 4), "r")
    mem.map(REGISTRY-156+100, configured if callback_live else bytes(4), "r")
    mem.map(LANGUAGE, struct.pack("<I", selector), "r")
    mem.map(0x101273BC, struct.pack("<I", text_vptr), "r")
    mem.map(STATUS, struct.pack("<I", status), "r")
    obj = bytearray(320)
    struct.pack_into("<I", obj, 4, 98)
    struct.pack_into("<I", obj, 268, PRIVATE)
    struct.pack_into("<H", obj, 308, 596)
    struct.pack_into("<I", obj, 312, ELIGIBLE_PROPERTY_VALUE if enabled else 0)
    mem.map(GRAPHICS, obj, "r")
    mem.map(PAYLOAD, struct.pack("<3I", 0, TEXT_RECORD, 0), "rw")
    mem.map(TEXT_RECORD, bytes(16), "rw")
    mem.map(PRIVATE, bytes(4), "rw")
    regs = [0]*15
    regs[:4] = GRAPHICS, FIXTURE_ROW, 0, PAYLOAD
    regs[13], regs[14] = STACK_TOP, RET
    windows = (*WINDOWS, *plain, *((rt(a), rt(b)) for a, b in relocated))
    cpu, _, trace = run_formatter(mem, regs, WRITER, RET, windows, thumb=False, limit=LIMIT)
    command, _ = struct.unpack("<2I", cpu.mem_read(PAYLOAD, 8))
    ptr, _, length, resource = struct.unpack("<4I", cpu.mem_read(TEXT_RECORD, 16))
    status_out = struct.unpack("<I", cpu.mem_read(PRIVATE, 4))[0]
    content = None
    if ptr:
        assert_equal(OUTPUT <= ptr < ptr+length <= OUTPUT+SCRATCH_BYTES, True, "original text scratch bounds")
        native = bytes(cpu.mem_read(ptr, length))
        content = native.decode("utf-16le")
        if rendered_bytes is not None:
            rendered_bytes.append((native, resource))
    return {"locale": selector, "status": h(status), "eligible_property": enabled,
            "registered_callback": callback_live, "command": h(command), "resource": resource,
            "text": content, "raw_status_in_object": h(status_out),
            "instructions": len(trace), "locale_installer_steps": configure_steps,
            "localized_calls": trace.count(0x90165AE8)}


def verify(data):
    exact_image(data)
    static = layout(data)
    cases = [replay(data, k, LENS_ABSENT) for k in (3, 15)]
    alternate = replay(data, 3, ADJACENT)
    known = ((cases[0], 1, 150), (cases[1], 11, 150), (alternate, 1, 154))
    for result, language, identifier in known:
        _, start, offsets = read_layout(data, language)
        encoded = read(data, start+offsets[identifier], offsets[identifier+1]-offsets[identifier])
        expected = decode_units(encoded, lambda n: struct.unpack("<H", read(data, CODE_UNITS+2*n, 2))[0])
        assert_equal((result["command"], result["resource"], result["text"], result["localized_calls"]),
                     (h(0x3000005), identifier, expected, 1), "stock status-to-renderer text payload")
    controls = [replay(data, 3, 0), replay(data, 3, LENS_ABSENT, enabled=False),
                replay(data, 3, LENS_ABSENT, callback_live=False)]
    for observed, resource in zip(controls, (0, 0, 150)):
        assert_equal((observed["command"], observed["resource"], observed["text"], observed["localized_calls"]),
                     (h(0x800000), resource, None, 0), "missing status/gate/locale callback cannot produce text")
    return {"image": {"size": SIZE, "sha256": SHA256}, "static": static,
            "positives": cases, "adjacent_status": alternate, "controls": controls,
            "caps": {"seconds": WALL_SECONDS, "instructions": LIMIT},
            "limits": "Authentic descriptor rows, original writer and locale decoder. Sensor status, property "
                      "cache and widget storage are warm fixtures; no text position, GPU writes or startup order."}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("firmware", type=Path)
    args = cli.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE+1)), ensure_ascii=False, indent=2))
        except (ValueError, ProbeFault) as exc:
            cli.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
