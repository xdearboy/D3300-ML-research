#!/usr/bin/env python3
"""D3300 C1.02 B: conditional CKRRCInfoDispData trigger for system key 0x38."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from d3300_info_boot_path import rtti, tbb, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import Memory, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import OK, RET, make
from d3300_unicorn_info_start_event import C, M, COPY, FILL, SYSTEM, L_SYSTEM, construct, pack, word, returned
from d3300_unicorn_info_724 import CELL, MANAGER, OPERATOR, REGISTRY, reset_copy

KR, CNT, OUT, TABLE = 0x10492714, 0x1013F3D0, 0x104B9044, 0x914ED324
PIPE, FRAME, SCRATCH, PORT = 0x20003000, 0x20004000, 0x20006000, 0x20007000
DESCRIPTORS, RAM, NOTIFIER = 0x9146F6D0, 0x103DF480, 0x103861E8
POST, MESSAGE = 0x9017AB10, pack(0x20061A00, 12, 0, 0x6000001A, 2, 0, 0, 0)
WIN = (
    (0x9013BDF8, 0x9013BE02), (0x9019CC64, 0x9019DF80), (0x902B3088, 0x902B3092),
    (0x902AFFCC, 0x902AFFD2), (0x90226068, 0x90226070), (0x90274BBC, 0x90274C44),
    (0x9029BE18, 0x9029C164), (0x903513AC, 0x903513B6), (0x900FA622, 0x900FA644),
    (0x9013777C, 0x9013779E), (0x9016A146, 0x9016A15E), (0x9017AB60, 0x9017AB62),
    (0x9003237A, 0x90032382), (0x900406A0, 0x900406B4), (0x9028FEAA, 0x9028FEC8),
    (0x901660D6, 0x90166118), (0x90166132, 0x90166136), (0x90166252, 0x90166296),
    (0x9027476A, 0x9027478E), (0x902747A0, 0x902747BE), (0x90169A28, 0x90169A74),
    (0x9016994E, 0x90169952), (0x9016965E, 0x90169866), (0x9016A2CA, 0x9016A31A),
    (0x9016A3A2, 0x9016A3A4), (0x9016A3AC, 0x9016A3DA), (0x901377B4, 0x901377BA),
    (0x901378A6, 0x901378DC), (0x9016A556, 0x9016A582), (0x9016A5D0, 0x9016A5EA),
) + COPY + FILL
RO = (
    (0x9013BED4, 4), (0x9013BEEC, 4), (0x9013BFAC, 4), (0x902B3094, 4), (0x902AFFD8, 4),
    (0x9019DF80, 8), (0x9029C164, 12), (0x903513B8, 4), (0x9152826C, 4),
    (0x91516DB4, 16), (TABLE, 79*12), (0x900FA6B4, 24), (0x901379E8, 4), (0x9016A3A8, 4),
    (0x9146BD7C, 10668), (0x9146E728, 4008), (0x900323A8, 4), (0x900406F0, 12),
    (0x9028FEC8, 8), (0x901663AC, 4), (0x90169B20, 8), (0x9144B9E8, 12), (0x91536404, 52),
    (DESCRIPTORS+42*20, 84*20), (DESCRIPTORS+823*20, 3*20),
)


def put(mem, addr, raw):
    region, offset = mem.access(addr, len(raw), "w", 0)
    region.data[offset:offset+len(raw)] = raw


def peek(cpu, addr):
    return word(cpu.mem_read(addr, 4), 0)


def call(mem, pc, *args, stop=RET):
    cpu, arm, _ = run_cpu(mem, registers(*args), pc, stop, WIN, limit=4000)
    returned(mem, cpu, arm, 0, RET, at_call=True)
    return cpu, arm


def setup(data, binding):
    mem = Memory()
    for lo, hi in WIN:
        mem.map(lo, read(data, lo, hi-lo), "rx")
    for addr, size in RO:
        mem.map(addr, read(data, addr, size), "r")
    for addr, size in ((CNT, 4), (0x10138B14, 13*8), (0x10138B84, 13*8)):
        src = reset_copy(data, 0x903531F8, addr, size)
        mem.map(addr, read(data, src, size), "rw" if addr == CNT else "r")
    for addr, size in ((0x20001000, 4096), (KR, 712), (FRAME, 50), (SCRATCH, 1024),
                       (0x101257D8, 4), (REGISTRY, 12)):
        mem.map(addr, bytes(size), "rw")
    for addr, size in ((OUT, 316), (PIPE, 744), (0x103DCAD0, 10668),
                       (RAM, 4008), (OPERATOR, 376)):
        mem.map(addr, b"\xA5"*size, "rw")
    mem.map(MANAGER, pack(0x91516DB4)+bytes(88)+pack(1, 1), "r")
    call(mem, 0x900FA622, stop=0x900FA644)
    cpu, _ = call(mem, 0x9003237A, stop=0x90032382)
    assert_equal((peek(cpu, REGISTRY), peek(cpu, REGISTRY+8)), (OPERATOR, NOTIFIER), "registry")
    put(mem, OPERATOR+16, pack(SCRATCH, 1024))  # supply preallocated scratch, no OS allocator
    call(mem, 0x9016965E, OPERATOR, NOTIFIER)
    cpu, _ = call(mem, 0x9013BDF8, stop=0x9013BE02)
    assert_equal((peek(cpu, KR), bytes(cpu.mem_read(KR+4, 2)), peek(cpu, KR+700)),
                 (0x9151F740, bytes([45, 50]), 0x9152826C), "record kind, length, group")
    assert_equal((peek(cpu, CNT), peek(cpu, RAM+60), peek(cpu, CELL)), (0, 0, 1), "initial words")
    cpu, _ = call(mem, 0x9019CCBA, KR)
    assert_equal((peek(cpu, KR+688), peek(cpu, KR+692)), (KR+672, KR+672), "ring cursors")
    call(mem, 0x9029BE18, PIPE)
    put(mem, KR+704, pack(MANAGER))
    if binding != "absent":
        put(mem, KR+696, pack(PIPE))
    if binding == "immediate":
        call(mem, 0x9029BE70, PIPE, PORT)
    return mem


def process(data, mem, binding, index, field, *, notify=OK, code38=30):
    """Run a supplied record through the actual ring, decoder, group setter and selector."""
    raw = bytearray(50)
    raw[0], raw[38] = field, code38
    put(mem, FRAME, raw)
    cpu, _ = call(mem, 0x9019CD4A, KR, FRAME)
    node = KR + 528 + index*16
    assert_equal((peek(cpu, KR+688), peek(cpu, node+8)), (node, 1), "produced slot")
    assert_equal(bytes(cpu.mem_read(peek(cpu, node+12), 50)), bytes(raw), "record copy")
    previous = peek(cpu, RAM+60)
    expected = {0: 0, 2: 1}[field]
    changed = ([44] if previous != expected else []) + ([47, 48, 823, 80] if index == 0 else [])
    stops = [(0x90225FD8, 0x9027477A, 0)]
    stops += [(0x9013291C, 0x90169848, OK)] * len(changed)
    stops += [(0x901329D8, 0x90166286, notify), (0x90225FE8, 0x902747B0, 0)]
    if not index and binding == "immediate":
        stops.append((POST, 0x9029C14A, OK))
    pc, regs, trace = 0x9019CD66, registers(KR), []
    reported, packet = [], None
    for target, lr, result in stops:
        cpu, arm, pcs = run_cpu(mem, regs, pc, target, WIN, limit=18000)
        trace += pcs
        obj, arg = cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R1)
        if target == 0x9013291C:
            assert_equal((obj, cpu.reg_read(arm.UC_ARM_REG_R2)),
                         (NOTIFIER, u32(data, DESCRIPTORS+arg*20)), "notification argument")
            reported.append(arg)
        if target == POST:
            assert_equal(arg, PORT, "immediate port")
            packet = bytes(cpu.mem_read(obj, 32))
        regs = returned(mem, cpu, arm, result, lr)
        pc = lr
    cpu, arm, pcs = run_cpu(mem, regs, pc, RET, WIN, limit=512)
    trace += pcs
    returned(mem, cpu, arm, 0, RET, at_call=True)
    status = cpu.reg_read(arm.UC_ARM_REG_R0)
    assert_equal(status, OK if notify == OK and code38 == 30 else 0xF0000009, "record status")
    assert_equal(reported, changed, "changed fields")
    assert_equal((peek(cpu, KR+692), peek(cpu, node+8), peek(cpu, CNT)), (node, 0, 1), "consumed")
    assert_equal((trace.count(0x9016981C), trace.count(0x90169A5E)), (79, 79), "typed writes")
    for i in range(79):
        row = TABLE + 12*i
        desc = DESCRIPTORS + 20*u32(data, row)
        width = {2: 1, 3: 1, 12: 4}[read(data, desc+5, 1)[0]]
        assert_equal((u32(data, row+4), u32(data, row+8)), (width, OUT+4*i), "group source")
        assert_equal(bytes(cpu.mem_read(u32(data, desc), width)),
                     bytes(cpu.mem_read(OUT+4*i, width)), "typed destination")
    assert_equal((peek(cpu, RAM+60), peek(cpu, CELL)), (expected, 1), "44 and 724")
    emit = not index and binding != "absent"
    for at in (0x9019DF06, 0x9029C0A2):
        assert_equal(trace.count(at), int(emit), "selector 14")
    if emit and binding == "deferred":
        assert_equal(peek(cpu, PIPE+80), PIPE+488, "deferred slot")
        cpu, arm = call(mem, 0x9029BE70, PIPE, PORT, stop=POST)
        assert_equal((cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R1)),
                     (PIPE+488, PORT), "port bind flush")
        packet = bytes(cpu.mem_read(PIPE+488, 32))
        regs = returned(mem, cpu, arm, OK, 0x9029BE5C)
        cpu, arm, _ = run_cpu(mem, regs, 0x9029BE5C, RET, WIN)
        returned(mem, cpu, arm, 0, RET, at_call=True)
    assert_equal(packet, MESSAGE if emit else None, "handoff")
    return ({"field": field, "byte38": code38, "status": h(status), "steps": len(trace),
             "typed_assignments": trace.count(0x9016981C), "changed": reported, "44": expected,
             "724": peek(cpu, CELL), "latch": peek(cpu, CNT), "post": packet is not None},
            packet, bytes(cpu.mem_read(RAM, 4008)))

def dispatch(data, packet):
    """Manually hand the observed bytes to the stock key decoder, then to service 3."""
    windows = ((0x903207B8, 0x903207DE), (0x9032083E, 0x90320898),
               (0x9024132C, 0x90241346), (0x90323B10, 0x90323B3C), (0x90323B4C, 0x90323B6C)) + COPY
    mem = make(data, windows, ((0x90320B24, 4), (0x90320B44, 4), (0x90323D10, 4),
                               (0x9145E8F4, 0x600), (0x9145EEF4, 0xA24),
                               (0x9145F918, 28), (0x90323B3C, 16)))
    mem.map(C, packet, "r")
    cpu, arm, _ = run_cpu(mem, registers(C), 0x903207B8, RET, windows, limit=1536)
    key = cpu.reg_read(arm.UC_ARM_REG_R0)
    assert_equal(key, 0x38, "system key")
    state, _ = construct(data)
    assert_equal(word(state, 944), 0, "constructor latch")
    windows = SYSTEM + ((0x903327B4, 0x903327C2), (0x90332354, 0x90332358))
    ro = L_SYSTEM + ((0x9145DF60, 16), (0x9152AFEC+0x108, 4), (0x9152AFEC+32, 4),
                     (0x90332720, 4))
    mem = make(data, windows, ro)
    mem.map(C, packet + bytes(32), "r")
    mem.map(M, state, "rw")
    mem.map(0x1012B6A0, pack(M), "r")
    cpu, _, pcs = run_cpu(mem, registers(C, key), 0x9024165A, RET, windows, limit=800)
    assert_equal([pc for pc in pcs if pc in (0x903327B8, 0x90332354)],
                 [0x903327B8, 0x90332354], "latch write and Initial callback")
    assert_equal((peek(cpu, M+944), peek(cpu, M+632)), (1, M+64), "still Initial")
    return {"key": h(key), "slot": "0x108", "app_944": 1, "state": "Initial"}


def verify(data):
    exact_image(data)
    rtti(data, 0x9151F740, "CKRRCInfoDispData", {8: 0x9019CCBA, 24: 0x9019CD4A, 28: 0x9019CD66})
    rtti(data, 0x9152826C, "CKRRCInfoDispDataGrp", {0: 0x903513AC})
    rtti(data, 0x91516DB4, "CINFOManager", {12: 0x90166252})
    rtti(data, 0x9152AFEC, "CSYSCAppInitialState", {0x108: 0x903327B4, 32: 0x90332354})
    assert_equal(tbb(data, 0x9029BF54, 14), 0x9029C0A2, "selector 14")
    assert_equal(tbb(data, 0x9029BE86, 14), 0x9029BEE6, "deferred slot 14")
    assert_equal(thumb_branch(data, 0x9019DF06), 0x9029BF20, "event builder")
    assert_equal(reset_copy(data, 0x903531F8, CNT, 4), 0x916C9350, "counter source")
    assert_equal(read(data, TABLE+24, 12), pack(44, 4, OUT+8), "44 source")
    assert_equal(u32(data, DESCRIPTORS+44*20), RAM+60, "44 destination")
    assert_equal(read(data, 0x9145EFD4, 28), pack(12, 0, 0, 0, 0, 0, 0x38), "subtype row")
    assert_equal(read(data, 0x9145D8E0, 12), pack(0x38, 0x108, 1), "state handler")
    cases = {}
    packets = []
    for binding, first in (("immediate", 0), ("deferred", 2), ("absent", 2)):
        mem = setup(data, binding)
        result, packet, _ = process(data, mem, binding, 0, first)
        if packet is not None:
            packets.append(packet)
        if binding == "absent":
            # Adding the missing link on the next record does not re-open the latch.
            put(mem, KR+696, pack(PIPE))
            call(mem, 0x9029BE70, PIPE, PORT)
        repeat, _, _ = process(data, mem, "immediate", 1, 2-first)
        cases[binding] = [result, repeat]
    assert_equal(packets, [MESSAGE, MESSAGE], "same payload and subtype regardless of 44")
    for case, opts in (("flush_error", {"notify": 0xF0000009}), ("zero_byte38", {"code38": 0})):
        cases[case] = [process(data, setup(data, "immediate"), "immediate", 0, 0, **opts)[0]]
    return {
        "input_sha256": SHA256, "zero_source": h(0x916C9350), "latch": h(CNT),
        "records": cases, "handoff": {"message": h(word(packets[0], 0)), "subtype": 12,
                                    "byte16": 2, **dispatch(data, packets[0])},
        "limits": ["Synthetic 50-byte records, supplied object links, scratch and mutex state.",
                   "Modeled lock, notifier and port returns. Manual handoff, no clock or cold boot."],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component_b", type=Path)
    print(json.dumps(verify(parser.parse_args().component_b.read_bytes()), indent=2))
