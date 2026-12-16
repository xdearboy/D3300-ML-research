#!/usr/bin/env python3
"""D3300 C1.02 B: bounded JFBS/PBSC launch handshake, no device or OS."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from d3300_info_boot_path import rtti, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import Memory, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import OK, RET
from d3300_unicorn_info_start_event import C, pack, word, returned
from d3300_unicorn_info_kr_record import put, peek
from d3300_unicorn_info_resume import BUS, seen

JF, HANDLE, PLUG, PB, SYSC = 0x102F2978, 0x10146440, 0x1011D578, 0x10317A74, 0x102FD540
JF_PORT, PB_PORT, SYS_PORT = HANDLE+20, PB+24, SYSC+40
ALLOC, POST = 0x90274630, 0x9027469C
WIN = (
    (0x900206F4, 0x900208FE), (0x90020A2E, 0x90020AB0), (0x90020B12, 0x90020C3A),
    (0x90020E28, 0x90020F8A), (0x90021040, 0x90021094), (0x9002111C, 0x90021282),
    (0x9002131A, 0x90021426), (0x900214CC, 0x900214D0), (0x900214F4, 0x900214F8),
    (0x900226E8, 0x90022728), (0x90022DC8, 0x90022DF8), (0x90022E14, 0x90022FB6),
    (0x90024ED4, 0x90024FDA), (0x90027F50, 0x90027F56), (0x90028398, 0x90028416),
    (0x90028BF0, 0x90028DA0), (0x90028EC4, 0x90028EC8), (0x9002D7E8, 0x9002D7EE),
    (0x900E62C0, 0x900E62CA), (0x9011BA30, 0x9011BA40), (0x9011BBCA, 0x9011BC04),
    (0x9011BC48, 0x9011BC6A), (0x9015B22E, 0x9015B266), (0x9024146C, 0x90241474),
    (0x90241634, 0x90241644), (0x90274500, 0x90274592), (0x9027460E, 0x90274612),
    (0x90274AC8, 0x90274AE6), (0x90274B08, 0x90274BBA), (0x903207B8, 0x903207DE),
    (0x903208C4, 0x903208E2), (0x90323A80, 0x90323AE0), (0x90350C9C, 0x90350CA8),
    (0x903513FC, 0x9035144C),
)
RO = (
    (0x90020F8C, 44), (0x90021118, 4), (0x900214B4, 4), (0x90022740, 20), (0x90022E0C, 4),
    (0x90022FF0, 24), (0x90024FE0, 12), (0x900282B0, 4), (0x900287A0, 8),
    (0x90028EC8, 16), (0x9002D7FC, 4), (0x900E62E4, 4), (0x9011BD3C, 4),
    (0x9015B2BC, 4), (0x90274700, 4), (0x90320B24, 4), (0x90320B48, 4),
    (0x90323B08, 8), (0x909151A0, 108), (0x90918060, 132), (0x90918C70, 20),
    (0x91284848, 168), (0x9145E8F4, 0x600), (0x9145F2AC, 18), (0x91516000, 0x35400),
)


def service_slots(data):
    """Check the 42 table entries against their startup object/vtable stores."""
    rows = []
    base = u32(data, 0x900282B4)
    for i in range(42):
        addr = 0x90027F60 + 16*i
        obj = u32(data, 0x91284848+4*i)
        if i == 39:  # Inlined CWMACStartUp constructor.
            assert_equal(read(data, addr, 6), bytes.fromhex("9030 394a 0160"), "inlined store")
            vt = u32(data, 0x90028358)
        else:
            if i == 1:
                assert_equal((obj, read(data, addr-2, 2)), (base+4, bytes.fromhex("001d")), "second startup")
            elif i:
                assert_equal(read(data, addr-2, 2), bytes([obj-base, 0x30]), "constructor offset")
            else:
                assert_equal(obj, base, "first startup object")
            ctor = thumb_branch(data, addr)
            imm, op = read(data, ctor, 2)
            assert_equal(op, 0x49, "LDR R1, [PC, #imm]")
            vt = u32(data, ((ctor+4) & ~3) + imm*4)
            store = bytes.fromhex("0022 c0e9 0012 7047") if i in (2, 16, 27) else bytes.fromhex("0160 7047")
            assert_equal(read(data, ctor+2, len(store)), store, "constructor vtable store")
        rows.append((obj, vt, u32(data, vt)-1))
    return rows


class Launch:
    def __init__(self, data):
        self.mem = mem = Memory()
        self.services = service_slots(data)
        self.trace, self.messages, self.sites, self.services_seen = [], [], [], []
        self.masks = []
        for lo, hi in WIN:
            mem.map(lo, read(data, lo, hi-lo), "rx")
        for addr, size in RO:
            mem.map(addr, read(data, addr, size), "r")
        mem.map(0x20001000, bytes(4096), "rw")
        for addr, n in ((JF, 48), (HANDLE, 44), (PLUG, 36), (PB, 116), (SYSC, 72),
                        (0x1011E100, 12), (0x1011E314, 8), (C, 32)):
            mem.map(addr, b"\xA5"*n, "rw")
        put(mem, 0x1011E104, pack(0))
        mem.map(0x10125778, pack(BUS), "r")
        mem.map(BUS, pack(0x9154B3DC)+bytes(56), "rw")
        mem.map(0x1011E0F4, pack(1), "r")
        for obj, vt, _ in self.services:
            mem.map(obj, pack(vt), "r")

    def run(self, pc, args=(), boundaries=(), end=RET):
        regs, path = registers(*args), []
        for target, lr, result in (*boundaries, (end, 0, 0)):
            cpu, a, trace = run_cpu(self.mem, regs, pc, target, WIN, limit=3000)
            path.extend(trace)
            regs = returned(self.mem, cpu, a, result, lr, at_call=not lr)
            r0, r1, r2 = [cpu.reg_read(getattr(a, f"UC_ARM_REG_R{i}")) for i in range(3)]
            if not lr:
                self.trace.extend(path)
                return cpu, path, r0
            if target in (ALLOC, POST):
                expected = {0x90022E82: PB_PORT, 0x90022EA6: PB_PORT, 0x900283EE: JF_PORT,
                            0x9002840A: JF_PORT, 0x90323AB0: JF_PORT, 0x90323ADE: JF_PORT,
                            0x90021192: SYS_PORT, 0x900211CC: SYS_PORT}[lr]
                assert_equal(r0, expected, "message port")
                if target == ALLOC:
                    assert_equal(peek(cpu, r1), 0, "empty output slot")
                    put(self.mem, r1, pack(C))
                    put(self.mem, C, bytes(32))
                else:
                    assert_equal(r1, C, "same allocation")
                    self.messages.append((r0, bytes(cpu.mem_read(r1, 32))))
            elif lr in (0x90028D20, 0x90028CAE, 0x90028C32):
                obj, _, callback = self.services[len(self.services_seen)]
                assert_equal((r0, target), (obj, callback), "service callback")
                self.services_seen.append(obj)
            elif target == 0x900E62CE:
                self.sites.append((r0, r1))
            elif target == 0x90274BBC:
                assert_equal((r0, r1, r2), (0x1003CD60, 0x915C70C0, 0xE02DC), "copy request")
            elif target == 0x90225F90:
                assert_equal((r0, r1, r2), (0x1003CD60, 0xE02DC, 0x4001), "range request")
            elif target in (0x9011BCB6, 0x9011BC6A):
                task, priority = {HANDLE: (JF, 18), PB+4: (PB+48, 25), SYSC+20: (SYSC+4, 28)}[r0]
                assert_equal((peek(cpu, r0+8), peek(cpu, r1+12)), (task, priority), "task binding")
            pc = lr
        raise AssertionError("no stop")

    def start(self):
        self.run(0x900207C4, (JF,))
        self.run(0x9002077E, (HANDLE,))
        self.run(0x90020F08, (), tuple((0x90226040, 0x90020F16+16*i if i else 0x90020F18, 0) for i in range(7)), 0x90225CFC)
        self.run(0x90022FA2, (PB,))
        self.run(0x90022E14, (0x1011E314,))
        self.run(0x900226E8, (0x1011E108,), ((0x90226030, 0x900226FE, 1), (0x90226040, 0x9002270E, 0),
                                           (0x90226038, 0x90022714, 0)))
        cpu, _, _ = self.run(0x900206F4, (HANDLE,), ((0x90225F44, 0x90020742, 0),
                                                    (0x9011BCB6, 0x9002074C, OK)), 0x9011BAD0)
        assert_equal((peek(cpu, JF+8), peek(cpu, JF+12), peek(cpu, JF+16)), (JF_PORT, JF_PORT+4, 0),
                     "JFBS initial ports and mask")
        cpu, path, _ = self.run(0x9015B250, (JF,), (
            (0x90021094, 0x90020892, 1), (0x90022370, 0x9002105C, 0),
            (0x90225F44, 0x90022F1A, 0), (0x9011BCB6, 0x90022F22, OK),
            (0x9011BAD0, 0x90022EBC, OK), (ALLOC, 0x90022E82, OK), (POST, 0x90022EA6, OK),
        ), 0x9015B266)
        seen(path, 0x900208E0, 0x9002084A, 0x90021208, 0x90022F3A, 0x90022E64, 0x900208DC)
        assert_equal(path.count(0x900208F2), 9, "pending bit count")
        assert_equal((peek(cpu, JF+16), peek(cpu, PB+64), peek(cpu, PB+68)),
                     (0x1FC, 0x1011E314, JF_PORT), "first service wait")
        self.masks.append(peek(cpu, JF+16))

    def service(self, n):
        # The original controller enumerates the real table; stop at every service entry.
        lo, hi, lr = ((0, 5, 0x90028D20), (5, 20, 0x90028CAE), (20, 42, 0x90028C32))[n-1]
        cmd = self.messages[-1]
        assert_equal(cmd, (PB_PORT, pack(0x60F00+n, 0, 0, 0x6000000F)+bytes(16)), "PBSC request")
        put(self.mem, C, cmd[1])
        calls = tuple((e, lr, OK) for _, _, e in self.services[lo:hi])
        if n == 3:
            calls = ((0x900E62CE, 0x90028C1C, OK),)+calls+((0x900E62CE, 0x90028C4E, OK),)
        cpu, path, status = self.run(0x90028D54, (PB+48, C),
                                     calls+((ALLOC, 0x900283EE, OK), (POST, 0x9002840A, OK)))
        seen(path, 0x90028D64, (0x90028CE6, 0x90028C74, 0x90028BF0)[n-1], 0x900283D6)
        assert_equal((cpu.mem_read(PB+72, 1)[0], status, len(self.services_seen)), (n-1, 1, hi),
                     "PBSC phase")
        assert_equal(self.messages[-1], (JF_PORT, pack(0x10060F00+n, 0, 0, 0x6000000F)+bytes(16)),
                     "PBSC reply")

    def consume(self, n):
        stops = {
            1: ((0x900224AE, 0x90021052, 0), (ALLOC, 0x90022E82, OK), (POST, 0x90022EA6, OK)),
            2: ((0x90225F44, 0x90024F78, 0), (0x9011BC6A, 0x90024F90, OK), (0x9011BAD0, 0x90024F98, OK)),
            3: ((0x900E62CE, 0x90020A74, OK), (0x90274BBC, 0x90021230, 0x1003CD60),
                (0x90225F90, 0x9002123C, 0), (ALLOC, 0x90022E82, OK), (POST, 0x90022EA6, OK)),
            4: ((0x90022CDC, 0x90021416, OK), (0x900214FC, 0x9002112A, 0x1011E07C),
                (0x90021528, 0x9002112E, OK), (ALLOC, 0x90021192, OK), (POST, 0x900211CC, OK),
                (0x900E62CE, 0x900208D2, OK)),
        }
        port, msg = self.messages[-1]
        assert_equal(port, JF_PORT, "reply destination")
        put(self.mem, C, msg)
        cpu, path, status = self.run(0x90020B56, (JF, C), stops[n])
        seen(path, 0x90020E66, 0x900213A0 if n == 3 else 0x9002131A, 0x90020A2E, 0x9002084A)
        assert_equal((status, peek(cpu, JF+16)), (1, (0x1F0, 0x1E0, 0x1C0, 0)[n-1]), "JFBS wait")
        if n == 4:
            seen(path, 0x900208C2, 0x900207F8, 0x9002115C, 0x90024FAA, 0x90021172, 0x900211B6)
        self.masks.append(peek(cpu, JF+16))
        return self.masks[-1]

    def bind(self):
        cpu, path, _ = self.run(0x90024FCA, (SYSC+4,), end=0x902415C4)
        seen(path, 0x90024FAA, 0x90241634)
        assert_equal((peek(cpu, BUS+52), peek(cpu, BUS+56)), (SYS_PORT, JF_PORT), "bindings")

    def reply(self, status=OK):
        cpu, path, _ = self.run(0x90241470, (status, 0), ((ALLOC, 0x90323AB0, OK), (POST, 0x90323ADE, OK)))
        assert_equal(self.messages[-1], (JF_PORT, pack(0x20030001, 0, 0, 0x30000000, status)+bytes(12)), "SYSC completion")

    def before_sysc(self):
        self.start()
        for n in (1, 2):
            self.service(n)
            self.consume(n)
        self.bind()
        assert_equal((len(self.messages), len(self.services_seen), self.masks[-1]), (4, 20, 0x1E0),
                     "prefix before SYSC reply")

    def after_sysc(self):
        self.consume(3)
        self.service(3)
        assert_equal((len(self.messages), len(self.services_seen), self.masks[-1]), (7, 42, 0x1C0),
                     "prefix before final PBSC reply delivery")
        self.consume(4)
        seen(self.trace, 0x90028CAE, 0x90024FCA, 0x900213A0, 0x9002122C, 0x90028C30,
             0x900208C2, 0x900211B6)
        assert_equal(self.sites, [(JF, 43), (PB+48, 58), (PB+48, 25), (JF, 18)], "priority requests")

    def release_key(self, mode):
        port, message = self.messages[-1]
        assert_equal((port, message), (SYS_PORT, pack(0x20030003, 0, 0, 0x10000009, mode)+bytes(12)),
                     "JFBS release")
        put(self.mem, C, message)
        _, path, key = self.run(0x903207B8, (C,))
        seen(path, 0x903208C4, 0x9024146C, 0x90323A80, 0x903208D6)
        assert_equal(key, 0x54 + mode, "decoded release key")
        return key


def verify(data):
    exact_image(data)
    for vt, name, slots in (
        (0x9154B0DC, "CJFBSTask", {8: 0x9015B250, 16: 0x90020B56, 28: 0x900208E0}),
        (0x9154B2FC, "CPBSCTask", {16: 0x90028D54}),
        (0x9151ED4C, "CSYSCControlMain", {28: 0x90024FCA}),
    ):
        rtti(data, vt, name, slots)
    rows = ((0, 0, 2), (1, 2, 0), (2, 2, 0), (1, 0, 2), (2, 1, 1), (3, 0, 2),
            (2, 0, 2), (4, 0, 2), (5, 0, 2))
    assert_equal(read(data, 0x909151A0, 108), b"".join(pack(*r) for r in rows), "nine launch rows")
    assert_equal(read(data, 0x9145F2AC, 18), bytes(c for i in range(8) for c in (i, 0x54+i)) + b"\x08\x00",
                 "release decode table")
    x = Launch(data)
    for index, name, callback in (
        (0, "CINFOStartUp", 0x90032368), (1, "COPNOInitComStartUp", 0x900324B6),
        (4, "CKRCCInitComStartUp", 0x900323C4), (7, "COPNOStartUp", 0x90032494),
        (10, "CSTMAStartUp", 0x900327F4), (17, "CKRCCReleaseStartUp", 0x90032418),
        (29, "CKRCCStartUp", 0x90032452), (40, "CGUICStartUp", 0x9003441C),
    ):
        rtti(data, x.services[index][1], name, {0: callback})
    x.before_sysc()
    x.reply()
    x.after_sysc()
    assert_equal((x.trace.count(0x90020C28), x.trace.count(0x90020C12)), (4, 0), "normal completions")
    key = x.release_key(0)
    proof = {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False,
             "service_bodies_executed": False, "sysc_preinit_executed": False,
             "instructions": len(x.trace), "pending_masks": [hex(m) for m in x.masks],
             "callback_slots": len(x.services_seen), "message_ids": [h(word(m, 0)) for _, m in x.messages],
             "release_key": key}
    # Different mode sent using the same sender. Not a second natural activation.
    x.run(0x900207F8, (JF, 1), ((ALLOC, 0x90021192, OK), (POST, 0x900211CC, OK)))
    proof["alternate_key"] = x.release_key(1)
    put(x.mem, JF+16, pack(2))
    _, blocked_path, _ = x.run(0x900207F8, (JF, 0))
    seen(blocked_path, 0x9002080C, 0x90020848)
    assert_equal(len(x.messages), 9, "no send with bit 1 set")
    proof["pending_bit_1_sends"] = len(x.messages) - 9
    # Negative status is not equivalent to no reply.
    y = Launch(data)
    y.before_sysc()
    y.reply(0xF0000009)
    y.after_sysc()
    assert_equal((y.trace.count(0x90020C28), y.trace.count(0x90020C12)), (3, 1), "alternate path")
    proof["non_ok_sysc_key"] = y.release_key(0)
    return proof


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
