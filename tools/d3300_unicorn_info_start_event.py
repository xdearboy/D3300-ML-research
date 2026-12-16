#!/usr/bin/env python3
"""C1.02 B: conditional system event -> UI event -> INFO, not startup timing."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

from d3300_info_boot_path import rtti, tbb, thumb_branch
from d3300_info_table_evidence import BASE, SHA256, assert_equal, copied_address, h, read, u32
from d3300_thumb_caption_probe import Memory, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import OK, RET, make

# Local fixtures. M is reused in separate CPU slices, NOT shared between services.
M, C, A, V = 0x20002000, 0x20004000, 0x20005000, 0x20006000
INFO, ARMED, PORT = 636, 636+316, 0x90031938
STATES = (
    (64, 0x9152AFEC, "Initial"), (140, 0x9152EDB8, "Starting"),
    (216, 0x9151EB44, "Run"), (292, 0x9152EFA0, "Stopping"),
    (364, 0x9152B1D4, "Suspend"), (440, 0x9153BF94, "LVPreDisplay"),
    (516, 0x915325B8, "LVDisplay"),
)


def pack(*vals):
    return struct.pack(f"<{len(vals)}I", *vals)


def word(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def check_tables(data):
    for _, vt, name in STATES:
        rtti(data, vt, f"CSYSCApp{name}State", {0x10C: 0x903327C2, 0x110: 0x903327E4})
    for vt, name, slots in (
        (0x9152754C, "CSTMAProductService", {20: 0x9004CA84}),
        (0x91516DB4, "CINFOManager", {0: 0x90166188}),
        (0x9151CFA8, "CSYSCAppManager", {8: 0x90321F18}),
        (0x9151F0CC, "CUIFMJAppManager", {24: 0x9002452E}),
        (0x91532900, "CUIFMJAppManagerHandle", {32: 0x90024DC2}),
        (0x9151D354, "CUIFAJAppHandle", {48: 0x9002D7CE}),
        (0x9151CB48, "CSTBLController", {100: 0x90032CA4, 108: 0x90032DFA}),
        (0x91519194, "CSTBLInfoView", {16: 0x9025A85E, 200: 0x901FC5AA,
                                      204: 0x901FC666, 208: 0x901FC672}),
        (0x9152BCD0, "CJAFFNonExclusiveList", {28: 0x9028BBE0, 36: 0x9028BC22}),
        (0x91524090, "CJAFFConcreteBuffer", {0: 0x9003857C}),
    ):
        rtti(data, vt, name, slots)
    for row, subtype, arg, key, slot in (
        (0x9145F0B4, 8, 1, 0x42, 0x10C), (0x9145F0D0, 8, 2, 0x43, 0x110),
        (0x9145F140, 10, 1, 0x47, 0x118),
    ):
        assert_equal(read(data, row, 28), pack(subtype, 1, arg, 0, 0, 0, key), "selector row")
        assert_equal(u32(data, 0x9145DBE8 + key*16), 3, "service ID")
        at = {0x42: 0x9145D8EC, 0x43: 0x9145D8F8, 0x47: 0x9145D940}[key]
        assert_equal(read(data, at, 12), pack(key, slot, 1), "state method")
    for pc, idx, dest in ((0x9004E13A, 3, 0x9004E15C), (0x9004E3EA, 2, 0x9004E490),
                          (0x9004E3EA, 3, 0x9004E4E4), (0x90323B38, 8, 0x90323B68),
                          (0x9025A86A, 70, 0x9025A976), (0x9025A86A, 71, 0x9025A984),
                          (0x9029BF54, 10, 0x9029C08A)):
        assert_equal(tbb(data, pc, idx), dest, "dispatch")
    for pc, dest in ((0x9004E494, 0x9004E334), (0x9004E34E, 0x9004E0EA),
                     (0x9004E8AA, 0x9004E3C6), (0x9004CAC0, 0x9015AA64),
                     (0x9015AACA, 0x901295B0), (0x9004E170, 0x9015A474),
                     (0x9004E552, 0x9015A474)):
        assert_equal(thumb_branch(data, pc), dest, "reply route")
    src = copied_address(*struct.unpack("<3I", read(data, 0x903531F8, 12)), 0x10125448, 8)
    assert_equal(src, 0x916AF3C8, "reset copy supplying callback row")
    assert_equal(read(data, src, 8), pack(24, 1), "secondary interface +24")


def construct(data, timer=0):
    """Run the actual AppManager constructor against dirty RAM; no seeded latch."""
    windows = (
        (0x90321BE4, 0x90321E16), (0x90325788, 0x9032579C), (0x90327520, 0x90329540),
        (0x9032A740, 0x9032AB44), (0x9032B9E0, 0x9032BDE8), (0x9032D374, 0x9032FF28),
        (0x90332314, 0x90333F30), (0x90338258, 0x903386E4), (0x90350AD0, 0x90351C62),
        (0x90274918, 0x90274928), (0x90274B6C, 0x90274BBA), (0x9028D364, 0x9028D36C),
        (0x90165E10, 0x90165E1E), (0x90347D70, 0x90347D7C), (0x90164A1C, 0x90164A2C),
    )
    mem = Memory()
    for lo, hi in windows:
        mem.map(lo, read(data, lo, hi-lo), "rx")
    for addr in (0x90321FE8, 0x90325814, 0x90165FA4, 0x90347E58):
        mem.map(addr, read(data, addr, 4), "r")
    mem.map(0x20001000, bytes(4096), "rw")
    mem.map(M, b"\xA5"*2304, "rw")
    mem.map(0x1013F25D, bytes([timer]), "r")
    cpu, _, trace = run_cpu(mem, registers(M), windows[0][0], RET, windows, limit=2048)
    state = bytes(cpu.mem_read(M, 2304))
    assert_equal(word(state, 632), M+64, "initial state")
    assert_equal((state[INFO+104], word(state, ARMED)), (0, 0), "initial gates")
    for at, vt, name in STATES:
        assert_equal((word(state, at), word(state, at+16)), (vt, M+INFO), name)
    return state, {"instructions": len(trace), "pc_sha256_le32": hashlib.sha256(pack(*trace)).hexdigest()}


FILL = ((0x90274B6C, 0x90274BBA),)
COPY = ((0x90274B08, 0x90274B6C),)


def convert(data, selector, arg):
    """Supply a service selector, then transfer exactly the resulting message."""
    windows = ((0x9029BF20, 0x9029BF58), (0x9029C08A, 0x9029C090),
               (0x9029C096, 0x9029C09C), (0x9029C132, 0x9029C14C)) + FILL
    mem = make(data, windows, ((0x9029BF58, 20), (0x9029C164, 12)))
    mem.map(C, pack(1), "r")
    mem.map(A, bytes([arg]), "r")
    cpu, arm, _ = run_cpu(mem, registers(C, selector, A), windows[0][0], 0x9017AB10, windows)
    msg = bytes(cpu.mem_read(cpu.reg_read(arm.UC_ARM_REG_R0), 32))
    assert_equal((word(msg, 0), msg[16]), (0x20061A00, arg), "service identifier and argument")
    windows = ((0x903207B8, 0x903207DE), (0x9032083E, 0x90320898),
               (0x9024132C, 0x90241346), (0x90323B10, 0x90323B3C), (0x90323B4C, 0x90323B6C)) + COPY
    mem = make(data, windows, ((0x90320B24, 4), (0x90320B44, 4), (0x90323D10, 4),
                               (0x9145E8F4, 0x600), (0x9145EEF4, 0xA24),
                               (0x9145F918, 28), (0x90323B3C, 16)))
    mem.map(C, msg, "r")
    cpu, arm, _ = run_cpu(mem, registers(C), windows[0][0], RET, windows, limit=1536)
    return word(msg, 4), cpu.reg_read(arm.UC_ARM_REG_R0)


BUFFER = ((0x9003857C, 0x90038580),)
CODEC = ((0x9003FA20, 0x9003FB7E), (0x9003FCD8, 0x9003FCEE),
         (0x9003F62C, 0x9003F64A), (0x9003F6FE, 0x9003F726),
         (0x9003F658, 0x9003F666), (0x90274A82, 0x90274AB0), (0x90274BBC, 0x90274C44)) + FILL + COPY
L_CODEC = ((0x9003FBAC, 24), (0x9003FD44, 4), (0x9003FA08, 4))
SYSTEM = ((0x9024165A, 0x9024168E), (0x90320802, 0x90320822), (0x90320B7E, 0x90320B9E),
          (0x90321F18, 0x90321F64), (0x903327C2, 0x903327FC), (0x90332802, 0x90332804),
          (0x9024150A, 0x9024150E), (0x903247B8, 0x903247D2),
          (0x90022DC8, 0x90022DD2), (0x90022DF2, 0x90022E0A),
          (0x90024D7E, 0x90024DC6)) + BUFFER + CODEC
L_SYSTEM = ((0x90320B28, 8), (0x9145E8F0, 4), (0x9145E000, 96), (0x90320C0C, 4),
            (0x9144B994, 12), (0x9151CFA8, 12), (0x90321FEC, 4), (0x9145D700, 104*12),
            (0x9152AFEC+0x10C, 16), (0x9151EB44+0x10C, 8), (0x90022E0C, 4),
            (0x91524090, 4), (0x91532920, 4), (0x90024EB8, 16)) + L_CODEC


def returned(mem, cpu, arm, result, lr, *, at_call=False):
    """Preserve R4..R12 and stack; model only the explicit callee return."""
    for region in mem.regions:
        if "w" in region.mode:
            region.data[:] = cpu.mem_read(region.base, len(region.data))
    regs = registers(result)
    for i in range(4, 13):
        regs[i] = cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}"))
    regs[13] = cpu.reg_read(arm.UC_ARM_REG_SP)
    regs[14] = lr | 1
    if not at_call:
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_LR), regs[14], "caller continuation")
    return regs


def envelope(cpu, arm, expected_id, event):
    raw = bytes(cpu.mem_read(cpu.reg_read(arm.UC_ARM_REG_R1), 48))
    assert_equal(tuple(word(raw, i) for i in (8, 29, 33)), (expected_id, event, 0), "UI envelope")
    return raw


def dispatch(data, state, key, expected=None, *, phase=0, status=OK):
    mem = make(data, SYSTEM, L_SYSTEM)
    mem.map(C, bytes(48)+pack(phase), "r")
    mem.map(M, state, "rw")
    mem.map(0x1012B6A0, pack(M), "r")  # service 3
    mem.map(0x1011E0F4, pack(1, 0, A), "r")
    mem.map(A, pack(0x91524090, A+64), "r")
    mem.map(A+64+44, pack(0x91532900, 0x2000C000), "r")
    stop = RET if expected is None else PORT
    cpu, arm, trace = run_cpu(mem, registers(C, key), SYSTEM[0][0], stop, SYSTEM, limit=800)
    msg = None
    if expected is not None:
        msg = envelope(cpu, arm, 0x20307, expected)
        assert_equal(word(cpu.mem_read(M+ARMED, 4), 0), 0, "latch at transport boundary")
        regs = returned(mem, cpu, arm, status, 0x90024DAE)
        cpu, arm, tail = run_cpu(mem, regs, 0x90024DAE, RET, SYSTEM)
        trace += tail
    return bytes(cpu.mem_read(M, len(state))), msg, len(trace)


def transfer(data, env):
    """Use the stock serializer, not a reconstruction of the wire format."""
    windows = ((0x90034EC0, 0x90034ED8), (0x9003F810, 0x9003F818),
               (0x9003F658, 0x9003F666), (0x90274BBC, 0x90274C44)) + COPY
    mem = make(data, windows)
    mem.map(C, env, "r")
    mem.map(A, bytes(32), "w")
    cpu, _, _ = run_cpu(mem, registers(C, A), windows[0][0], RET, windows)
    return bytes(cpu.mem_read(A, 32))


LIST = ((0x9028BB5C, 0x9028BB78), (0x9028BBE0, 0x9028BBF0), (0x9028BC22, 0x9028BC26))
TAKE = CODEC + LIST + BUFFER + ((0x9003F666, 0x9003F66C), (0x9003F8C2, 0x9003F8F2),
                               (0x9003FA0C, 0x9003FA20), (0x9003FCFC, 0x9003FD32),
                               (0x900F00E2, 0x900F018E))
L_TAKE = L_CODEC + ((0x91524090, 4), (0x9152BCD0, 40))
RELAY = TAKE + (
    (0x90024AD8, 0x90024AE8), (0x9002D2B2, 0x9002D34E), (0x900244CA, 0x90024532),
    (0x90023EE0, 0x90023FDE), (0x90024036, 0x90024070), (0x9002EEB8, 0x9002EEC0),
    (0x90129582, 0x901295A4), (0x90164C56, 0x90164C5A), (0x90023D70, 0x90023DF0),
    (0x90023E00, 0x90023E48), (0x90023ED6, 0x90023EE0), (0x90023CA0, 0x90023CA2), (0x900236F6, 0x900236FA),
    (0x90023878, 0x9002387C), (0x9002EDF0, 0x9002EE10), (0x9002ECF4, 0x9002ED00),
    (0x9002D78A, 0x9002D7BA), (0x9002D7CE, 0x9002D7D2),
)
L_RELAY = L_TAKE + (
    (0x9002D354, 8), (0x9151F0E4, 4), (0x915392EC, 4), (0x900241E8, 24), (0x91283390, 252),
    (0x912832E0, 36), (0x90024600, 4), (0x9002ED00, 4), (0x9151D384, 4),
    (0x9002D7DC, 12), (0x9003FBC4, 4), (0x90023DFC, 4), (0x91283557-63, 63),
)


def head(mem, item, empty=False):
    mem.map(A, pack(0x9152BCD0, 0, 0, 0) if empty else pack(0x9152BCD0, A+32, A+32, 1), "r")
    if not empty:
        mem.map(A+32, pack(0x91524090, A+64), "r")
        mem.map(A+64, item, "r")


def relay(data, wire, event, *, busy=0):
    mem = make(data, RELAY, L_RELAY)
    mem.map(C, wire, "r")
    mem.map(0x10125448, read(data, 0x916AF3C8, 8), "r")
    state = bytearray(268)
    for offset, val in ((0, 0x9151F05C), (16, 0x9151F0CC), (76, A), (180, A+256), (188, M+16)):
        struct.pack_into("<I", state, offset, val)
    state[252] = busy
    mem.map(M, state, "rw")
    head(mem, pack(0, V+44))
    mem.map(A+256, pack(0x915392E8)+bytes(404), "r")  # no backlog
    mem.map(V+44, pack(0x9151D354, 0, 0x2000D000), "r")
    cpu, arm, trace = run_cpu(mem, registers(M, C), 0x90024AD8,
                              0x90024AE8 if busy else PORT, RELAY, limit=1200)
    if busy:
        assert_equal((cpu.reg_read(arm.UC_ARM_REG_R0), 0x900244E2 in trace, 0x90024520 in trace),
                     (OK, True, False), "success without immediate forwarding")
        return None, len(trace)
    return envelope(cpu, arm, 0x2010C, event), len(trace)


TOP = ((0x90031D2A, 0x90031D30), (0x9003FF50, 0x9003FF82),
       (0x9011B838, 0x9011B856), (0x9011B860, 0x9011B868))
VIEW = TAKE + TOP + (
    (0x9003FD72, 0x9003FDB0), (0x9003FE20, 0x9003FE28), (0x900F49D8, 0x900F49FC),
    (0x90032CA4, 0x90032CC0), (0x90032AFA, 0x90032B1C), (0x9025A85E, 0x9025A86E),
    (0x9025A976, 0x9025A998), (0x9025A6C0, 0x9025A6D4), (0x901FC666, 0x901FC672),
    (0x901FAE80, 0x901FAE8E), (0x901FAF8A, 0x901FAF8C), (0x901FB0F4, 0x901FB0F6),
    (0x901FB300, 0x901FB306),
)
L_VIEW = L_TAKE + ((0x9003FDB0, 12), (0x9003FE50, 8), (0x900F4A30, 4),
                   (0x9151CB48+100, 4), (0x91519194+16, 4), (0x91519194+200, 8),
                   (0x9025A86E, 100), (0x90032C08, 4))


def top(mem, active=False, empty=False):
    mem.map(M, pack(0x9151CB48)+bytes(20)+pack(M+128), "r")
    mem.map(M+128+60, pack(A), "r")
    head(mem, pack(0, 0, V), empty)
    mem.map(V, pack(0x91519194)+bytes(44)+pack(int(active)), "rw")


def consume(data, wire, stop, *, active=False, empty=False):
    mem = make(data, VIEW, L_VIEW)
    top(mem, active, empty)
    mem.map(C, wire, "r")
    mem.map(C+128, pack(0, 0, M), "r")
    cpu, arm, trace = run_cpu(mem, registers(C+128, C), 0x9003FD72, stop, VIEW, limit=800)
    return cpu.reg_read(arm.UC_ARM_REG_R0), trace


def response(data, status, option):
    """Both command-3 reply tails. Seed status, port and option; no service I/O."""
    drain = status == OK+8
    windows = ((0x9004E15C, 0x9004E174), (0x9004E53C, 0x9004E556),
               (0x9015A474, 0x9015A48C), (0x9015A48E, 0x9015A4B4))
    mem = make(data, windows, ((0x9004E460, 4), (0x9004E898, 4), (0x9015A4BC, 4)))
    mem.map(C, bytes([option]), "r")
    mem.map(A, pack(A+4, 0, 0), "r")  # both port methods are stops, never executed
    mem.map(V, bytes(24), "w")
    regs = registers(A, C)
    if drain:
        regs[10] = status
    else:
        regs[4:7] = C, A, status
    cpu, arm, _ = run_cpu(mem, regs, windows[0 if drain else 1][0], 0x9015A48C, windows)
    # Check allocation arguments. Model *only* buffer allocation as successful.
    regs = returned(mem, cpu, arm, OK, 0x9015A48E, at_call=True)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_R1), regs[13], "allocation out parameter")
    mem.write(regs[13], 4, V, 0x9015A48E)
    cpu, arm, _ = run_cpu(mem, regs, 0x9015A48E, 0x9015A4B4, windows)
    msg = bytes(cpu.mem_read(V, 24))
    assert_equal(msg, pack(0x10061603, 0, 0, 0x60000016, status, option), "STMA reply")
    return msg


def property_route(data, msg, value):
    """Deliver this reply to the controller; only assume a successful 724 read."""
    windows = TOP + LIST + BUFFER + (
        (0x90032DFA, 0x90032E0E), (0x90032E7A, 0x90032E96), (0x90032CE2, 0x90032CFC),
        (0x9025ACD4, 0x9025ACE0), (0x901FC672, 0x901FC682), (0x901FC6A4, 0x901FC6B8),
        (0x902585BA, 0x902585D2), (0x90274A7E, 0x90274A82), (0x90165FF0, 0x90165FF4),
        (0x901FAE80, 0x901FAE8E),
    )
    mem = make(data, windows, ((0x90033110, 16), (0x91519194+208, 4), (0x901663A8, 4),
                               (0x91516DB4, 4), (0x91524090, 4), (0x9152BCD0, 40)))
    top(mem)
    mem.map(0x103C92DC, pack(0x91516DB4), "r")
    # Only the header of the reply can be read; exact emitted payload remains out of bounds.
    mem.map(C, msg[:16], "r")
    cpu, arm, before = run_cpu(mem, registers(M, C), 0x90032DFA, 0x90166188, windows)
    regs = returned(mem, cpu, arm, OK, 0x902585CE)
    args = tuple(cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4))
    assert_equal(args, (0x103C92DC, 724, 4, regs[13]), "property read arguments")
    mem.write(regs[13], 4, value, 0x902585CE)
    stop = 0x901FAE8E if value else 0x901F9E9C
    _, _, after = run_cpu(mem, regs, 0x902585CE, stop, windows)
    return {"stop": h(stop), "instructions": len(before)+len(after)}


def direct_selectors(data):
    """Bounded negative: nearest MOVS R1,#imm before each direct Thumb B.W or BL."""
    candidates = rb"(?=.[\xf0-\xf7].[\x90-\x9f\xb0-\xbf\xd0-\xdf\xf0-\xff])"
    selectors = {}
    for match in re.finditer(candidates, data, re.DOTALL):
        pc = BASE + match.start()
        if pc % 2 or thumb_branch(data, pc) != 0x9029BF20:
            continue
        words = struct.unpack("<6H", read(data, pc-12, 12))
        selectors[h(pc)] = next((w & 255 for w in reversed(words) if w >> 8 == 0x21), None)
    assert_equal(list(selectors.values()),
                 [18, 19, 9, 13, 5, 15, 14, 6, 16, 3, 4, 0, 12, 7, 11, 1, 2, 18, 18],
                 "direct selector candidates; not a whole-program reachability proof")
    return selectors


def verify(data):
    exact_image(data)
    check_tables(data)
    initial, ctor = construct(data)
    keys = [convert(data, selector, arg) for selector, arg in ((10, 1), (10, 2), (12, 1))]
    assert_equal(keys, [(8, 0x42), (8, 0x43), (10, 0x47)], "subtype and system event")
    (_, begin), (_, end), (_, other) = keys
    state = initial
    deliveries, flows = {}, []
    for key, event, armed in ((end, None, 0), (other, None, 0), (begin, 70, 1), (end, 71, 0), (end, None, 0)):
        state, env, n = dispatch(data, state, key, event)
        assert_equal(word(state, ARMED), armed, "latch after return")
        flows.append({"system_key": hex(key), "ui_event": event, "armed": armed, "instructions": n})
        if env:
            wire = transfer(data, env)
            forwarded, _ = relay(data, wire, event)
            deliveries[event] = transfer(data, forwarded)
            if event == 71:
                for busy in range(1, 9):
                    relay(data, wire, event, busy=busy)
    for gate, phase in ((2, 0), (3, 0), (0, 1)):
        seeded = bytearray(initial)
        seeded[INFO+104] = gate
        inhibited, _, _ = dispatch(data, seeded, begin, phase=phase)
        assert_equal(word(inhibited, ARMED), 0, "suppressed latch")
    failed, _, _ = dispatch(data, initial, begin, 70, status=OK+9)
    assert_equal(word(failed, ARMED), 1, "attempt, not delivery, arms the latch")

    r, _ = consume(data, deliveries[70], 0x901FC5AA)
    assert_equal(r, V, "event 70 selects top INFO view")
    _, fresh = consume(data, deliveries[71], 0x901FAE8E)
    r, active = consume(data, deliveries[71], 0x900F49FC, active=True)
    assert_equal((r, 0x901FAF8A in active), (OK, True), "existing object returns early")
    r, empty = consume(data, deliveries[71], 0x900F49FC, empty=True)
    assert_equal((r, 0x901FAE80 in empty), (OK+9, False), "no top view")
    replies = {}
    for status, option in ((OK, 1), (OK+9, 0), (OK+8, 2)):
        msg = response(data, status, option)
        replies[h(status)] = {str(v): property_route(data, msg, v) for v in (0, 1)}
    return {
        "input_sha256": SHA256, "constructor": ctor, "system_chain": flows,
        "direct_selector_candidates": direct_selectors(data),
        "ui_events": {"70": h(0x901FC5AA), "71_null_object_stop": h(0x901FAE8E),
                      "71_null_object_steps": len(fresh), "71_existing_object_early": h(0x901FAF8A),
                      "71_missing_view_return": h(OK+9), "manager_non_immediate_values": list(range(1, 9))},
        "reply_status_vs_property_724": replies,
        "limits": ["Host-seeded selectors, receiver objects, service outcomes, transport and getter returns.",
                   "Separate windows, no scheduler or first-event, render, scanout or timing claim."],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component_b", type=Path)
    print(json.dumps(verify(parser.parse_args().component_b.read_bytes()), indent=2))
