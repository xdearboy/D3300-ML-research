#!/usr/bin/env python3
"""D3300 B: conditional system -> UI -> controller activations, not a boot."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from d3300_info_boot_path import rtti, tbb, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, h, read
from d3300_thumb_caption_probe import Memory, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import OK, RET
from d3300_unicorn_info_start_event import C, PORT, TAKE, L_CODEC, pack, word, returned, transfer
from d3300_unicorn_info_kr_record import setup as record_setup, RAM, process, put, peek
from d3300_unicorn_info_724 import (
    MANAGER, OPERATOR, REGISTRY, TYPE12, initialize, register_operator, reset_copy,
)

AP, SYS, BUS, CONTEXT = 0x103DBFD8, 0x103DBC04, 0x1035C0C4, 0x1034B3CC
UI, P0, P1, APP = 0x2000A040, 0x20008000, 0x20008020, 0x40000002
SYSTEM_PORT, UI_PORT, APP_PORT = 0x2000B000, 0x2000C000, 0x2000D000
CTORS = ((0x90325FA8, SYS), (0x903251D4, 0x103DBDA4), (0x90321BE4, AP),
         (0x9031FAD8, 0x103DC864), (0x90325828, 0x103DC9A4), (0x9032318E, 0x103DCA74))
WIN = TAKE + (
    (0x90022DC8, 0x90022E0A), (0x90023672, 0x900237FA), (0x90023826, 0x900238D6),
    (0x900239C8, 0x90023B0C), (0x90023BD6, 0x900241EE), (0x90024204, 0x900242F6),
    (0x90024AD8, 0x90024B44), (0x90024C1A, 0x90024D1C), (0x90029012, 0x90029066),
    (0x9002D2B2, 0x9002D34E), (0x9002D38E, 0x9002D3E2), (0x9002D542, 0x9002D628),
    (0x9002ED18, 0x9002ED28), (0x9002EDF0, 0x9002EE20), (0x9002EEB8, 0x9002EEC0),
    (0x90031972, 0x90031994), (0x90038364, 0x9003837A), (0x900384B8, 0x900384E4),
    (0x9003DF58, 0x9003DF5E), (0x9003F66C, 0x9003F6EC), (0x9003F742, 0x9003F7E2),
    (0x9003F818, 0x9003F862), (0x9003F910, 0x9003F946), (0x9003FD72, 0x9003FDC4),
    (0x900E5CE0, 0x900E5CEA), (0x900ECECE, 0x900ECF86), (0x900F03A4, 0x900F03FE),
    (0x900F466C, 0x900F4698), (0x90129582, 0x901295A4), (0x901315D8, 0x901315E4),
    (0x9015A060, 0x9015A06A), (0x90164A1C, 0x90164A2C), (0x90164C56, 0x90164C5A),
    (0x90165C94, 0x90165CB8), (0x90165E10, 0x90165E1E), (0x90165FF0, 0x90165FF4),
    (0x901660D6, 0x901661C6), (0x901696A4, 0x9016976C), (0x901698F2, 0x90169900),
    (0x9016A5D0, 0x9016A5EA), (0x901FAE80, 0x901FAE8E), (0x901FB3DE, 0x901FB3F0),
    (0x901FB42A, 0x901FB432), (0x90225F88, 0x90225F90), (0x9024132C, 0x90241346),
    (0x90241440, 0x9024144C), (0x902414F2, 0x902415C4), (0x90241644, 0x902416E4),
    (0x90241738, 0x9024177A), (0x90251C40, 0x90251C44), (0x9025214E, 0x90252176),
    (0x90252366, 0x9025238E), (0x90252CE4, 0x90252D24), (0x902530A2, 0x902530B4),
    (0x9027476A, 0x902747BE), (0x90274918, 0x90274A82), (0x9028BC26, 0x9028BC28),
    (0x9028D364, 0x9028D36C), (0x9028FEAA, 0x9028FEB0), (0x9031FAD8, 0x903333C2),
    (0x90333444, 0x90333F30), (0x90338258, 0x903386E4), (0x90347D70, 0x90347D7C),
    (0x90350AD0, 0x90351C62), (0x90352310, 0x90352314),
)
RO = L_CODEC + (
    (0x90022E0C, 4), (0x900239AC, 24), (0x900241F0, 20), (0x90024600, 8), (0x90024EB8, 8),
    (0x900292D8, 36), (0x9002D354, 8), (0x9002D44C, 16), (0x9002D7D8, 8),
    (0x9002ED28, 4), (0x9003837C, 4), (0x9003E004, 4), (0x9003FBC4, 8), (0x9003FE50, 8),
    (0x900E5CEC, 4), (0x900ECF88, 8), (0x900F0430, 8), (0x900F4A20, 4), (0x901315EC, 4),
    (0x9015A06C, 4), (0x90165CE4, 4), (0x90165FA4, 4), (0x901663A8, 4), (0x90169B20, 8),
    (0x901FB3F0, 16), (0x90241808, 4), (0x9028FEC8, 4), (0x90347E58, 4), (0x91283208, 252),
    (0x9144B970, 128), (0x9145D700, 0x2800), (0x9146F6D0, 0x8400), (0x91499C98, 132),
    (0x91516000, 0x2A400),
)


def setup(data, ram, *, seed_release=True, system_port=SYSTEM_PORT, jf_port=0, services=None):
    mem = Memory()
    for lo, hi in WIN:
        mem.map(lo, read(data, lo, hi-lo), "rx")
    for addr, size in RO:
        mem.map(addr, read(data, addr, size), "r")
    for dest, size in ((0x1012B690, 28), (0x1013F248, 22), (0x10138F88, 40),
                       (TYPE12, 8), (0x10125418, 56)):
        src = reset_copy(data, 0x903531F8, dest, size)
        mem.map(dest, read(data, src, size), "rw" if dest == 0x1013F248 else "r")
    mem.map(0x20001000, bytes(4096), "rw")
    size = 0x103DCAD0-0x103DBBE4
    if services is not None:
        assert_equal(len(services), size, "initial service span")
    mem.map(0x103DBBE4, b"\xA5"*size if services is None else services, "rw")
    mem.map(0x103FBA7C, b"\xA5"*(76+12+43*20), "rw")
    mem.map(0x104B15FC, bytes(132), "rw")
    mem.map(0x104B14CC, bytes(40), "rw")
    mem.map(0x103DCAD0, read(data, 0x9146BD7C, 10668), "r")
    mem.map(RAM, ram, "r")
    mem.map(OPERATOR, initialize(data)[0], "r")
    mem.map(REGISTRY, register_operator(data), "r")
    mem.map(MANAGER, pack(0x91516DB4)+bytes(88)+pack(1, 1), "r")
    mem.map(C, bytes(64), "rw")
    mem.map(0x10128704, pack(0x103C5978), "r")
    mem.map(0x103C5978, pack(0x915171E8), "r")
    mem.map(P0, b"\xA5"*64, "rw")
    mem.map(0x1011E0F4, pack(1, 0, 0x20009000), "r")
    mem.map(0x20009000, pack(0x91524090, 0x20009040), "r")
    mem.map(0x20009040+44, pack(0x91532900, UI_PORT), "r")
    mem.map(BUS, pack(0x9154B3DC, 0, 2, 1)+bytes(36)+pack(system_port, jf_port), "rw")
    for obj, ptr in ((0x2000A000, P0), (0x2000A008, 0x2000A010), (0x2000A030, P1)):
        mem.map(obj, pack(0x91524090, ptr), "r")
    mem.map(0x2000A010, bytes(32), "rw")

    # Supplied manager lists: empty primary and one secondary application.
    ui = bytearray(268)
    for off, val in ((0, 0x9151F05C), (16, 0x9151F0CC), (76, 0x2000B800),
                     (128, 0x2000B900), (180, 0x2000B400), (188, UI+16), (264, OK)):
        struct.pack_into("<I", ui, off, val)
    mem.map(UI, ui, "rw")
    mem.map(0x2000B400, pack(0x915392E8)+bytes(404), "r")
    mem.map(0x2000B800, pack(0x9152BCD0, 0, 0, 0), "r")
    mem.map(0x2000B900, pack(0x9152BCD0, 0x2000B920, 0x2000B920, 1), "r")
    mem.map(0x2000B920, pack(0x91524090, 0x2000B940), "r")
    mem.map(0x2000B940, pack(0, 0x2000B9AC), "r")
    mem.map(0x2000B9AC, pack(0x9151D354, APP, APP_PORT), "r")
    mem.map(0x10359584, bytes(52)+pack(1), "rw")
    mem.map(0x101254A8, pack(1), "r")
    mem.map(0x10126688, pack(1, 0, 0), "rw")
    mem.map(0x101257FC, pack(1), "rw")
    mem.map(CONTEXT, bytes(184), "rw")
    mem.map(0x2000E000, pack(0, 0, 0x2000E040), "r")
    mem.map(0x2000E040, pack(0x9151CB48), "r")
    mem.map(0x2000E080, pack(0x91519194)+bytes(32)+pack(CONTEXT, 0, 0, 0), "r")
    for pc, obj in CTORS:
        cpu, arm, _ = run_cpu(mem, registers(obj), pc, RET, WIN, limit=8000)
        returned(mem, cpu, arm, 0, RET, at_call=True)
    if seed_release:
        put(mem, SYS+280, pack(SYS+108))
        put(mem, SYS+300, pack(0))
    if services is None:
        for addr in (AP+1804, AP+1004):
            put(mem, addr, pack(0))
    return mem


# (exact stopped entry, expected Thumb continuation, modeled return in R0)
LOCK = ((0x90225FD8, 0x9027477A, 0), (0x90225FE8, 0x902747B0, 0))
POST = ((PORT, 0x90031986, OK),)
SEND = ((0x9003DEF4, 0x90024C64, 0), (0x9003DF9E, 0x90024C72, OK),
        (PORT, 0x90024CC6, OK))
PENDING = ((0x90038388, 0x9002D3D8, OK),)
REPLY = ((PORT, 0x900236E4, OK),)
SUSPEND = (
    (0x90241438, 0x9032921A, OK), (0x901661C6, 0x9032922E, OK),
    (0x902414A2, 0x903291FC, 0), (0x902413E8, 0x903291C2, 0),
    (0x90226030, 0x9032917E, 1), (0x90226040, 0x9032918E, 0),
    (0x90226038, 0x90329194, 0), (0x903333C2, 0x90327C0A, OK),
)
RELEASE = (POST + LOCK + ((0x901661C6, 0x9032EAC4, OK),) + LOCK
           + ((0x902416E8, 0x9032004A, OK),) + LOCK + ((0x90111440, 0x90323E14, OK),)
           + LOCK*3 + ((0x90166408, 0x9032C598, OK),) + LOCK
           + ((0x900F01FC, 0x900F03C6, 0x2000A000),) + SEND)
SELECT = LOCK + ((0x90111440, 0x903283CC, OK),)
NORMAL = (LOCK + ((0x9024140C, 0x90332DE2, 0),) + LOCK + ((0x90111440, 0x9032788A, OK),)
          + LOCK + ((0x90111440, 0x90323DC2, OK),) + LOCK*4 + ((0x90111440, 0x90330806, OK),)
          + LOCK + ((0x901661C6, 0x902530B2, OK),))
RESUME = ((0x900F01FC, 0x900F03C6, 0x2000A030),) + POST + ((0x901662C8, 0x90328EB4, OK),)


def seen(trace, *pcs):
    previous = -1
    for pc in pcs:
        previous = trace.index(pc, previous+1)


class Probe:
    windows = WIN
    initial_services = None

    def __init__(self, data, ram, switch42, switch25, *, seed_release=True, system_port=SYSTEM_PORT, jf_port=0):
        self.data = data
        self.system_port = system_port
        self.mem = setup(data, ram, seed_release=seed_release, system_port=system_port,
                         jf_port=jf_port, services=self.initial_services)
        self.switches = {46: 0, 42: switch42, 0: 0, 9: 0, 25: switch25}
        self.wire = []
        self.trace = []

    def boundary(self, cpu, arm, target, lr):
        r0, r1, r2, r3 = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4)]
        if target == PORT:
            env = bytes(cpu.mem_read(r1, 48))
            wire = transfer(self.data, env)
            assert_equal(wire, env[8:24]+env[29:45], "serializer")
            dest = {0x90031986: UI_PORT, 0x90024CC6: UI_PORT, 0x9002D580: APP_PORT,
                    0x900384D6: APP_PORT, 0x900236E4: self.system_port}[lr]
            assert_equal(r0, dest, "port")
            self.wire.append(wire)
        elif target == 0x90111440:
            query = {0x90323E14: 46, 0x903283CC: 42, 0x9032788A: 0,
                     0x90323DC2: 9, 0x90330806: 25}[lr]
            assert_equal((r0, r1), (0x103C5978, query), "OPNO input")
            put(self.mem, r2, pack(0, self.switches[query], 0))
        elif target == 0x901661C6:
            prop = {0x9032EAC4: 1365, 0x9032922E: 36, 0x902530B2: 40}[lr]
            assert_equal((r0, r1, peek(cpu, r2)), (MANAGER, prop, 0), "suppressed write")
        elif target == 0x902416E8:
            message = {0x9032004A: 0x20030071, 0x90322336: 0x20030041}[lr]
            assert_equal((r0, peek(cpu, r1)), (BUS, message), "undelivered internal message")
        elif target == 0x903333C2:
            assert_equal((r0, r1, r2, r3), (0x104B14CC, 204, 10, 0x91499ACB), "timer request")
        elif target == 0x900F01FC:
            assert_equal(r0, 2, "application object kind")
        elif target == 0x9003DF9E:
            assert_equal(r1, 16, "side list size")
            put(self.mem, r2, pack(0x2000A008))
        elif target == 0x90038388:
            assert_equal((r0, peek(cpu, r2+4), peek(cpu, r2+8), cpu.mem_read(r2+12, 1)[0]),
                         (0x10359584, 0x2000B9AC, APP, {1: 1, 2: 4, 3: 1}[r1]), "pending")
        elif target == 0x90251A40:
            assert_equal(bytes(cpu.mem_read(r2, 8)), bytes(8), "empty switch mask")

    def walk(self, pc, args, stops=(), stop=RET):
        regs, path = registers(*args), []
        for target, lr, result in stops:
            cpu, arm, trace = run_cpu(self.mem, regs, pc, target, self.windows, limit=8000)
            path.extend(trace)
            regs = returned(self.mem, cpu, arm, result, lr)
            self.boundary(cpu, arm, target, lr)
            pc = lr
        cpu, arm, trace = run_cpu(self.mem, regs, pc, stop, self.windows, limit=8000)
        returned(self.mem, cpu, arm, 0, RET, at_call=True)
        path.extend(trace)
        self.trace.extend(path)
        return cpu, path

    def supplied(self, key):
        cpu, _ = self.walk(0x90241738, (BUS, key, 0), stop=0x902416E8)
        # Capture the 32-byte stack local at the send boundary.
        from unicorn import arm_const as arm
        msg = bytes(cpu.mem_read(cpu.reg_read(arm.UC_ARM_REG_R1), 32))
        assert_equal(msg, pack(0x20030080, key, 0, 0x30000000)+bytes(16), "supplied key")
        return msg

    def system(self, msg, stops=()):
        put(self.mem, C, msg)
        cpu, path = self.walk(0x902416A6, (BUS, C), LOCK[:1]+stops+LOCK[1:])
        assert_equal(bytes(cpu.mem_read(BUS+16, 32)), msg, "system input")
        seen(path, 0x903207B8, 0x9024165A)
        return cpu, path

    def ui(self, msg, stops):
        put(self.mem, C, msg)
        return self.walk(0x90024AD8, (UI, C), stops)

    def activation(self, ptr, mode):
        source = self.wire[-1]
        assert_equal(source[16:], pack(APP, ptr, 0x2000A008, 4), "activation payload")
        cpu, path = self.ui(source, PENDING+((PORT, 0x9002D580, OK),))
        seen(path, 0x90024070, 0x90023BD6, 0x90023A62, 0x9002D546)
        assert_equal((peek(cpu, ptr), cpu.mem_read(ptr+12, 1)[0], peek(cpu, ptr+16),
                      cpu.mem_read(ptr+20, 1)[0]), (0x91523720, mode, 0, 0), "activation")
        command = self.wire[-1]
        assert_equal((word(command, 0), word(command, 16), word(command, 20)),
                     (0x20101, ptr, 1 if ptr == P0 else 3), "controller command")
        put(self.mem, C, command)
        cpu, path = self.walk(0x9003FD72, (0x2000E000, C), LOCK*3, stop=0x90029066)
        seen(path, 0x900F466C, 0x90029012, 0x90029058)
        observed = bytes(cpu.mem_read(CONTEXT+128, 2))
        assert_equal(observed, bytes([mode, 0]), "shared mode and argument")
        return observed[0]

    def foreground(self, mode):
        # A separate continuation, not a call from the controller slice.
        regs = registers()
        regs[4] = 0x2000E080
        end = {1: 0x901FAE8E, 3: 0x901FB44C}[mode]
        cpu, _, path = run_cpu(self.mem, regs, 0x901FB3DE, end, WIN)
        self.trace.extend(path)
        assert_equal((cpu.mem_read(CONTEXT+128, 1)[0], 0x901FAE80 in path),
                     (0, mode == 1), "one-shot foreground switch")
        return h(end)


def scenario(data, sample, order, switch42=1, switch25=0):
    summary, packet, ram = sample
    p = Probe(data, ram, switch42, switch25)
    return rollout(p, summary, packet, order, p.supplied(0x54))


def rollout(p, summary, packet, order, release_message, release_stops=RELEASE):
    cpu, path = p.system(release_message, release_stops)
    seen(path, 0x9032C276, 0x90326168, 0x9032C4BC, 0x90322068, 0x90327A70,
         0x902414FE, 0x903248B4, 0x9032461C, 0x900F03BE, 0x900F03A4, 0x90024C36)
    assert_equal((peek(cpu, SYS+280), peek(cpu, AP+632), peek(cpu, AP+944),
                  cpu.mem_read(AP+136, 1)[0]), (SYS+144, AP+64, int(order == "preinit"), 1), "Run, Initial/1")
    if order == "early":
        cpu, path = p.system(packet)
        seen(path, 0x903327B4, 0x90332354)
        assert_equal((peek(cpu, AP+944), peek(cpu, AP+632)), (1, AP+64), "early latch")

    cpu, _ = p.ui(p.wire[0], ())
    assert_equal(peek(cpu, UI+192), p.system_port, "system port binding")
    modes = [p.activation(P0, 9)]
    # Explicit host callbacks: no real asynchronous app completion or list mutation.
    p.walk(0x90023BD6, (UI,), PENDING+((PORT, 0x900384D6, OK),))
    p.walk(0x90023BD6, (UI,), ((0x900385C0, 0x900237DA, 0),)+REPLY)
    put(p.mem, UI+260, pack(0, OK))  # supply the common tail cleanup (0x90024AF8)
    cpu, path = p.system(p.wire[-1], LOCK+POST+((0x902416E8, 0x90322336, OK),))
    seen(path, 0x90320A86, 0x90327BCA, 0x902414FA)
    assert_equal(cpu.mem_read(AP+136, 1)[0], 2, "Initial/2")
    p.ui(p.wire[-1], ((0x900237FA, 0x900241BC, 0),)+REPLY)
    cpu, path = p.system(p.wire[-1], SUSPEND)
    seen(path, 0x90320A86, 0x90327BE4, 0x9032916E)
    assert_equal((cpu.mem_read(AP+136, 1)[0], peek(cpu, AP+632), peek(cpu, AP+972)),
                 (3, AP+364, 1), "Suspend")
    ids = [0x20302, 0x20301, 0x20101, 0x20105, 0x20020302, 0x20305, 0x10020305]
    assert_equal([word(m, 0) for m in p.wire], ids, "first ports")

    if order in ("late", "missing"):
        cpu, path = p.system(p.supplied(204), SELECT)
        seen(path, 0x9032948E, 0x90328344, 0x903284A6)
        assert_equal((peek(cpu, AP+944), peek(cpu, AP+632), len(p.wire)),
                     (0, AP+364, len(ids)), "timer without record message")
    return finish_rollout(p, summary, packet, order, modes, ids)


def finish_rollout(p, summary, packet, order, modes, ids):
    """Allow a real delayed KR record to arrive after the Suspend timer."""
    switch42, switch25 = p.switches[42], p.switches[25]
    end = None
    if order != "missing":
        trigger = p.supplied(204) if order in ("early", "preinit") else packet
        if switch42 == 0:
            cpu, path = p.system(trigger, SELECT)
            # Early records latch in Initial; the later timer does not decode the record again.
            seen(p.trace if order in ("preinit", "early") else path, 0x903327B4)
            seen(path, 0x9032948E, 0x90328344, 0x90328416)
            assert_equal((peek(cpu, AP+944), peek(cpu, AP+632)), (1, AP+364), "OPNO/42")
        else:
            mode = 1 if (summary["44"] or switch25) else 3
            mask = ((0x90251A40, 0x9033085A, 0),)+LOCK if mode == 3 else ()
            cpu, path = p.system(trigger, SELECT+NORMAL+mask+RESUME)
            seen(path, 0x9032948E, 0x90328344, 0x903284A8, 0x90332D3E, 0x90332F80,
                 0x903307DC, 0x90330824, 0x9032FFBC if mode == 1 else 0x9032FF34,
                 0x9032D512, 0x902414F6)
            assert_equal((peek(cpu, AP+632), peek(cpu, AP+644), peek(cpu, AP+668),
                          peek(cpu, AP+672)), (AP+140, 1, 0x20000002, P1), "Starting pending")
            p.ui(p.wire[-1], ((0x900237FA, 0x900242C6, 0),)+REPLY)
            _, path = p.system(p.wire[-1], SEND)
            seen(path, 0x90320A86, 0x90328F7C, 0x9032D564, 0x9032D4AC,
                 0x90241502, 0x90324956, 0x9032481E, 0x90024C36)
            modes.append(p.activation(P1, mode))
            end = p.foreground(mode)
            ids.extend([0x20306, 0x10020306, 0x20301, 0x20101])
    assert_equal([word(m, 0) for m in p.wire], ids, "all ports")
    return {"field": summary["field"], "44": summary["44"], "order": order,
            "OPNO42": switch42, "OPNO25": switch25, "controller_modes": modes,
            "foreground_stop": end, "steps": len(p.trace),
            "pc_sha256_le32": hashlib.sha256(pack(*p.trace)).hexdigest()}


def verify(data):
    exact_image(data)
    for vt, name, slots in (
        (0x915402C8, "CSYSCSysBootUpReleaseState", {56: 0x9032C276}),
        (0x9151EEC4, "CSYSCSysRunState", {8: 0x9032C4BC}),
        (0x9152AFEC, "CSYSCAppInitialState", {16: 0x90327A70, 32: 0x90332354}),
        (0x9152B1D4, "CSYSCAppSuspendState", {32: 0x9032948E}),
        (0x9151CB48, "CSTBLController", {56: 0x90029012}),
        (0x91523720, "CSTBLActivateParam", {0: 0x900F03E0}),
    ):
        rtti(data, vt, name, slots)
    sites = (0x90320BB2, 0x90320BC0, 0x90320BCE, 0x90320BDC, 0x90320BEA, 0x90320BFA)
    for site, (pc, _) in zip(sites, CTORS):
        assert_equal(thumb_branch(data, site), pc, "service construction")
    assert_equal(read(data, 0x9145FDD8, 12), pack(0x54, 56, 1), "release row")
    assert_equal(read(data, 0x91499ACB, 5), b"DLYT\0", "timer name")
    for index, target in ((1, 0x901FB42A), (3, 0x901FB44C)):
        assert_equal(tbb(data, 0x901FB3EC, index), target, "foreground dispatch")
    samples = {f: process(data, record_setup(data, "immediate"), "immediate", 0, f)
               for f in (2, 0)}
    assert_equal(samples[0][1], samples[2][1], "identical event")
    diff = [i for i, (a, b) in enumerate(zip(samples[0][2], samples[2][2])) if a != b]
    assert_equal(diff, [60], "only property 44 changes in the sample RAM")
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False,
            "cases": {
                "direct": scenario(data, samples[2], "direct"),
                "early": scenario(data, samples[2], "early"),
                "late": scenario(data, samples[2], "late"),
                "missing": scenario(data, samples[2], "missing"),
                "switch42_off": scenario(data, samples[2], "direct", switch42=0),
                "field_zero": scenario(data, samples[0], "direct"),
                "switch25_on": scenario(data, samples[0], "direct", switch25=1),
            }}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
