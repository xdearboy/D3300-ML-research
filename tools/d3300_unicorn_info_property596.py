#!/usr/bin/env python3
"""Verify INFO property 596's stock source, fallback and row-45 display gate offline."""
from __future__ import annotations

import argparse
import json
import struct
from itertools import product
from pathlib import Path

import d3300_unicorn_info_lens_writer as writer
from d3300_info_boot_path import thumb_branch
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import Memory, ProbeFault, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import SVC, rom
from d3300_unicorn_info_descriptor import (
    COPY, OBJECT, REGISTRY, RESET, RET, SCRATCH, SP, STACK, origin, rt, stock_init,
)

FACTORY, OPERATOR, STORAGE, VALUE = 0x10138BF4, 0x103E0428, 0x103DF480, 0x103DF4BC
MANAGER, APPLICATION = 0x103C92DC, 0x2000C000
KEY, PROP, FIRST = 44, 596, 0x800003F1
SLOT = REGISTRY - 156 + 80


def words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def word(cpu, addr):
    return struct.unpack("<I", cpu.mem_read(addr, 4))[0]


def fixture(data, windows, literals):
    mem = Memory()
    for lo, hi in windows:
        mem.map(lo, read(data, lo, hi-lo), "x")
    for lo, count in literals:
        mem.map(lo, read(data, lo, count), "r")
    mem.map(STACK, bytes(4096), "rw")
    regs = [0]*15
    regs[13:] = SP, RET | 1
    return mem, regs


def constructors(data):
    windows = ((0x900FA630, 0x900FA644), (0x90274B08, 0x90274B6C),
               (0x9013777C, 0x9013779E), (0x9016A146, 0x9016A15E), (0x9017AB60, 0x9017AB62))
    mem, regs = fixture(data, windows, ((0x900FA6BC, 16), (0x9146E728, 0xFA8),
                                        (0x901379E8, 4), (0x9016A3A8, 4)))
    mem.map(OPERATOR, bytes(0x178), "rw")
    mem.map(STORAGE, b"\xA5"*0xFA8, "rw")
    cpu, _, init = run_cpu(mem, regs, windows[0][0], windows[0][1], windows, limit=1350)
    assert_equal(bytes(cpu.mem_read(STORAGE, 0xFA8)), read(data, 0x9146E728, 0xFA8), "complete copy")
    obj = bytes(cpu.mem_read(OPERATOR, 8))
    assert_equal(obj, words(0x91536404, 0x9144B9E8), "product operator vptr and data descriptor")
    initial = word(cpu, VALUE)
    assert_equal(initial, 0, "initial key 44")
    row = u32(data, 0x9144B9E8) + 20*KEY
    assert_equal((row, u32(data, row), u32(data, row+16)), (0x9146FA40, VALUE, 0x9146E764), "key 44 backing")
    windows = ((0x900406A0, 0x900406B4), (0x9028FEBC, 0x9028FEC8))
    mem, regs = fixture(data, windows, ((0x900406F0, 12), (0x9028FEC8, 8)))
    mem.map(FACTORY, bytes(12), "rw")
    mem.map(OBJECT, bytes(4), "rw")
    regs[0] = OBJECT
    cpu, _, factory = run_cpu(mem, regs, windows[0][0], RET, windows, limit=30)
    pointer = bytes(cpu.mem_read(FACTORY, 4))
    assert_equal(pointer, words(OPERATOR), "operator factory registration")
    return pointer, obj, initial, {"operator": len(init), "factory": len(factory)}


def read_key(data, pointer, obj, value, size=4):
    # Separate instruction slice after lock acquisition; no simulated RTOS success.
    windows = ((0x901661A6, 0x901661BC), (0x9028FEAA, 0x9028FEB0), (0x901698F2, 0x90169900),
               (0x901696DA, 0x9016976C), (0x901696A4, 0x901696B4), (0x901696C2, 0x901696DA),
               (0x9016A5D0, 0x9016A5EA))
    mem, regs = fixture(data, windows, ((0x9028FEC8, 4), (0x91536408, 4), (0x9144B9E8, 4),
                                        (0x9146FA40, 20), (0x90169B20, 8), (0x901696B4, 14)))
    mem.map(0x10138BE4, read(data, origin(0x10138BE4, RESET), 8), "r")
    mem.map(OPERATOR, obj, "r")
    mem.map(FACTORY, pointer, "r")
    mem.map(VALUE, words(value), "r")
    mem.map(SCRATCH, b"\xCC"*4, "rw")
    regs[4] = 0xF0000000
    regs[6:9] = KEY, size, SCRATCH
    cpu, arm, trace = run_cpu(mem, regs, windows[0][0], windows[0][1], windows, limit=200)
    status = cpu.reg_read(arm.UC_ARM_REG_R4)
    output = word(cpu, SCRATCH)
    expected = (0xF0000000, value, True) if size == 4 else (0xF0000002, 0xCCCCCCCC, False)
    assert_equal((status, output, 0x9016A5D0 in trace), expected, "four-byte typed read")
    return {"size": size, "status": h(status), "output": output, "instructions": len(trace)}


def property_tables(mem, data):
    mem.map(REGISTRY, read(data, 0x90021608, 4), "r")
    mem.map(0x90997C44, read(data, 0x90997C44, 20), "r")
    mem.map(0x90990134, read(data, 0x90990134, 112), "r")
    mem.map(rt(0x91623058), read(data, 0x91623058, 4), "r")


def normalize(data, raw):
    # Enter immediately after the property callback, with its result in r0.
    windows = ((rt(0x9160E01C), rt(0x9160E060)), (rt(0x91622A38), rt(0x91622BC4)))
    mem, regs = fixture(data, (), ())
    for lo, hi in windows:
        mem.map(lo, read(data, origin(lo, COPY), hi-lo), "x")
    property_tables(mem, data)
    mem.map(OBJECT, bytes(320), "r")
    mem.map(SCRATCH, bytes(4), "rw")
    mem.write(SP+28, 4, RET, 0)
    regs[0] = raw
    regs[5:9] = SCRATCH, 1, OBJECT, PROP
    cpu, _, _ = run_cpu(mem, regs, windows[0][0], RET, windows, limit=200, thumb=False)
    got = word(cpu, SCRATCH)
    assert_equal(got, FIRST+raw if 0 <= raw < 12 else raw, "ordinary descriptor normalization")
    return got


def callback_pointer(data):
    stock_init(data)
    assert_equal(thumb_branch(data, 0x9003E96C), 0x90129724, "GUI property installer")
    row = u32(data, 0x90021608) + PROP*20
    assert_equal((row, u32(data, row+4)), (0x90997C44, KEY), "property 596 to key 44")
    windows = ((0x90129724, 0x9012974A),)
    mem, regs = fixture(data, windows, ())
    mem.map(SCRATCH, bytes(156), "rw")
    regs[1] = SCRATCH
    cpu, _, _ = run_cpu(mem, regs, windows[0][0], RET, windows, limit=50)
    cb = bytes(cpu.mem_read(SCRATCH+80, 4))
    assert_equal(cb, words(0x90129719), "original +80 registration")
    return cb


def cinfo_mutex(data, mem):
    # Stock wrappers, synthetic handle 7. Only the two validated OS returns are modeled.
    direct = ((0x901660D6, 0x90166118), (0x9027476A, 0x902747C6),
              (0x90225FD8, 0x90225FDC), (0x90225FE8, 0x90225FEC))
    relocated = ((0x10036D6C, 0x10036D78), (0x10039C94, 0x10039CB8), (0x10039CBC, 0x10039CD8))
    for lo, hi in direct:
        mem.map(lo, read(data, lo, hi-lo), "x")
    for lo, hi in relocated:
        mem.map(lo, read(data, rom(lo), hi-lo), "x")
    for addr in (0x10039CB8, 0x10039CD8):
        mem.map(addr, read(data, rom(addr), 4), "r")
    for addr in (0x90225FDC, 0x90225FEC, 0x901663AC):
        mem.map(addr, read(data, addr, 4), "r")
    mem.map(MANAGER, read(data, 0x90166D28, 4), "r")
    mem.map(MANAGER+92, words(7, 1), "r")
    calls = []

    def mutex(cpu, arm, number):
        pc = cpu.reg_read(arm.UC_ARM_REG_PC)
        fn = cpu.reg_read(arm.UC_ARM_REG_R1)
        args = cpu.reg_read(arm.UC_ARM_REG_R0)
        lock = not calls
        assert_equal((number, pc, fn), (2, SVC+4, 0x802F0200 if lock else 0x80300100), "mutex ABI")
        payload = words(7, 1000) if lock else words(7)
        mem.access(args, len(payload), "r", pc)
        assert_equal(bytes(cpu.mem_read(args, len(payload))), payload, "handle and timeout")
        calls.append(fn)
        cpu.reg_write(arm.UC_ARM_REG_R0, 0)

    return direct+relocated, calls, mutex


def on_miss(data, mem, cb, bank):
    # The writer fixture already maps the common cache-lookup windows.
    extra = ((0x9160F518, 0x9160F51C), (0x91636344, 0x9163638C),
             (0x9160DFEC, 0x9160E060), (0x916228C0, 0x916228EC),
             (0x91618EA8, 0x91618EAC), (0x91622A38, 0x91622BC4))
    for lo, hi in extra:
        mem.map(rt(lo), read(data, lo, hi-lo), "x")
    mem.map(rt(0x91618EAC), read(data, 0x91618EAC, 4), "r")
    property_tables(mem, data)
    plain = [(0x902BCA68, 0x902BCA7A)]
    mem.map(0x902BCB6C, read(data, 0x902BCB6C, 4), "r")
    mem.map(SLOT, cb if cb is not None else bytes(4), "r")
    if cb is not None:
        plain += [(0x90129718, 0x90129724), (0x90165208, 0x90165284),
                  (0x90165410, 0x90165414), (0x90165544, 0x9016554C)]
        for addr in (0x90129764, 0x915362E8, 0x91516DB4):
            mem.map(addr, read(data, addr, 4), "r")
        mem.map(0x101273B0, words(APPLICATION), "r")
        mem.map(APPLICATION, words(u32(data, 0x90165514), 0, u32(data, 0x901663A8)), "r")
        if bank is None:
            plain += [(0x90166188, 0x901661A6), (0x901660F2, 0x90166118),
                      (0x9027476A, 0x90274776), (0x9027478E, 0x90274794)]
            for addr in (0x901663AC, 0x902747CC):
                mem.map(addr, read(data, addr, 4), "r")
            mem.map(MANAGER, read(data, 0x90166D28, 4), "r")
            mem.map(MANAGER+0x60, bytes(4), "r")  # Explicitly uninitialized lock fixture.
        else:
            plain += [(0x90166188, 0x901661C6), (0x9028FEAA, 0x9028FEB0), (0x901698F2, 0x90169900),
                      (0x901696A4, 0x901696B4), (0x901696C2, 0x9016976C), (0x9016A5D0, 0x9016A5EA)]
            for addr, count in ((0x9028FEC8, 4), (0x91536408, 4), (0x9144B9E8, 4),
                                (0x9146FA40, 20), (0x90169B20, 8), (0x901696B4, 14)):
                mem.map(addr, read(data, addr, count), "r")
            mem.map(0x10138BE4, read(data, origin(0x10138BE4, RESET), 8), "r")
            pointer, obj, _, _ = constructors(data)
            mem.map(OPERATOR, obj, "r")
            mem.map(FACTORY, pointer, "r")
            mem.map(STORAGE, bank, "r")
    for lo, hi in plain:
        mem.map(lo, read(data, lo, hi-lo), "x")
    return tuple((rt(a), rt(b)) for a, b in extra) + tuple(plain)


def row45(data, cb, cache=None, view=98, status=writer.LENS_ABSENT, locale=True, language=3, *,
          bank=None, selected=None):
    property_read = view != 0x162
    miss = property_read and cache is None
    getter = miss and cb is not None
    mapped = FIRST if miss else cache
    if bank is not None:
        assert_equal((getter, len(bank)), (True, 4008), "bank requires a live getter and empty slot")
        raw = struct.unpack_from("<I", bank, VALUE-STORAGE)[0]
        mapped = FIRST+raw if raw < 12 else raw
    eligible = property_read and mapped in (FIRST, FIRST+10)

    def formatter(mem, regs, entry, stop, windows, **options):
        obj = next(r for r in mem.regions if r.base == writer.GRAPHICS)
        struct.pack_into("<I", obj.data, 4, view)
        if cache is None:
            struct.pack_into("<HHI", obj.data, 308, 0xFFFF, 0, 0)
            obj.mode = "rw"
            windows += on_miss(data, mem, cb, bank)
            if bank is not None:
                extra, calls, options["interrupt"] = cinfo_mutex(data, mem)
                windows += extra
        else:
            struct.pack_into("<I", obj.data, 312, cache)
        cpu, arm, trace = run_cpu(mem, regs, entry, stop, windows, **options)
        assert_equal((0x9022574C in trace, rt(0x9160DFEC) in trace, 0x90129718 in trace,
                      0x901661A0 in trace, 0x903DA0E4 in trace),
                     (property_read, miss, getter, getter and bank is None, eligible), "gate order")
        if bank is not None:
            assert_equal((len(calls), trace.count(0x9016A5D0)), (2, 1), "successful typed getter")
        if cache is None:
            expected = (PROP, 0, mapped) if miss else (0xFFFF, 0, 0)
            assert_equal(struct.unpack("<HHI", cpu.mem_read(writer.GRAPHICS+308, 8)),
                         expected, "initially empty cache slot")
        return cpu, arm, trace

    rendered = []
    row = writer.replay(data, language, status, callback_live=locale, run_formatter=formatter,
                        rendered_bytes=rendered)
    resource = {writer.LENS_ABSENT: 150, writer.ADJACENT: 154, 0: 0, 0x78000050: 0}[status] if eligible else 0
    text = bool(resource and locale)
    assert_equal((row["resource"], row["command"], row["localized_calls"], bool(row["text"])),
                 (resource, h(0x03000005 if text else 0x00800000), int(text), text), "row 45 payload")
    if selected is not None:
        selected.append((eligible, rendered[0] if rendered else (b"", 0), int(row["command"], 16)))
    return row["instructions"]


def verify(data):
    exact_image(data)
    writer.layout(data)
    pointer, obj, initial, steps = constructors(data)
    reads = [read_key(data, pointer, obj, initial), read_key(data, pointer, obj, 10),
             read_key(data, pointer, obj, initial, 3)]
    inputs = [*range(13), 0xDEADBEEF, 0xFFFFFFFF, FIRST, FIRST+10]
    translated = {raw: normalize(data, raw) for raw in inputs}
    assert_equal([translated[r["output"]] for r in reads[:2]], [FIRST, FIRST+10], "eligible routes")
    cb = callback_pointer(data)
    states = [None, *range(FIRST, FIRST+12), 0, 10, FIRST-1, FIRST+12]
    cases = 0
    for args in product(states, (98, 0x162), (writer.LENS_ABSENT, writer.ADJACENT, 0), (False, True)):
        row45(data, cb, *args)
        cases += 1
    return {"image": SHA256, "construction_steps": steps, "operator_reads": reads,
            "normalizer_cases": len(translated), "row45_cases": cases,
            "absent_property_callback_steps": row45(data, None),
            "failed_read_steps_en_ru": [row45(data, cb, language=k) for k in (3, 15)],
            "cached_fb_steps_en_ru": [row45(data, cb, FIRST+10, language=k) for k in (3, 15)],
            "limits": "Independent initialization and post-lock read. Failed reads use a seeded manager, "
                      "lens status and widget fixture. No cold boot or display scanout."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    with args.firmware.open("rb") as stream:
        try:
            print(json.dumps(verify(stream.read(SIZE+1)), indent=2))
        except (ProbeFault, ValueError) as exc:
            parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
