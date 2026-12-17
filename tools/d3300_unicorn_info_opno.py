#!/usr/bin/env python3
"""D3300 B: camera-switch inputs, OPNO, and foreground choice in a conditional trace."""
from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path

from d3300_info_boot_path import rtti
from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_info_lcd_dispatch import OK
from d3300_unicorn_info_start_event import C, pack, returned
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_kr_record import setup as record_setup, process, put, peek
from d3300_unicorn_info_jfbs import Launch
from d3300_unicorn_info_preinit import NOTICE, RELEASE
from d3300_unicorn_info_dlyt import Timed, POOL
from d3300_unicorn_info_resume import LOCK, reset_copy, rollout, seen

SW, PRODUCT, HANDLER, PTR = 0x104916C4, 0x1038DC54, 0x103C5978, 0x10128704
TABLE, OBJS, LATCH = 0x1012B908, 0x103E3B14, 0x1013F3B8
QPOOL, QBUF, QDATA = 0x20011000, 0x20011100, 0x20011200
CTORS = ((0x900FDCD4, 0x900FDFA6), (0x900FE000, 0x900FE1F8))
RX = (0x9013D7F0, 0x9016E2AC, 0x9016E104, 0x9013DA4C, 0x9013D890, 0x9013D8E8, 0x9013D9B4, 0x9013DE9C)
CB = (0x9013D61C, 0x9016E114, 0x9016DF20, 0x9013D9C0, 0x9013D808, 0x9013D898, 0x9013D8F0, 0x9013DE2C)

ENTRY = (
    (0x90032494, 0x900324AA), (0x900324B6, 0x900324F2), (0x90038580, 0x90038596),
    (0x90040708, 0x9004073C), (0x900FDBA4, 0x900FDC22), (0x9011133C, 0x9011134E),
    (0x9011135E, 0x9011141C), (0x9011141C, 0x90111448), (0x9011BBF0, 0x9011BC04),
    (0x9011BC48, 0x9011BCB6), (0x9013B9B2, 0x9013B9BE), (0x9013BCAA, 0x9013BCB2),
    (0x9013CDD0, 0x9013CDEC), (0x9013CFD8, 0x9013D068), (0x9013D0F0, 0x9013D0F4),
    (0x9013D10C, 0x9013D13A), (0x9013D192, 0x9013D194), (0x9013D248, 0x9013D24E),
    (0x9013D28E, 0x9013D2D2), (0x9013D554, 0x9013D56C), (0x9013D57E, 0x9013D612),
    (0x9013DA58, 0x9013DA74), (0x9013DB3C, 0x9013DC54), (0x9013DD94, 0x9013DE22),
    (0x90151188, 0x901511B0), (0x901511B0, 0x90151208), (0x901512CA, 0x9015138A),
    (0x901514CC, 0x90151518), (0x90151718, 0x9015171A), (0x901517B2, 0x901517F4),
    (0x901517F4, 0x90151878), (0x90151878, 0x901519A4), (0x90151BF0, 0x90151CD4),
    (0x90151CD4, 0x90151F7A), (0x9015B22E, 0x9015B240), (0x9015B240, 0x9015B2A6),
    (0x90165CB8, 0x90165CE4), (0x90197AD0, 0x90197ADE), (0x90197AF6, 0x90197AFA),
    (0x9019A8AC, 0x9019B30E), (0x901AA586, 0x901AA5A2), (0x901AA5EE, 0x901AA6A4),
    (0x901AA6A4, 0x901AA6B4), (0x901AA6D6, 0x901AA6FA), (0x901AA73C, 0x901AA74E),
    (0x9027457C, 0x90274592), (0x90274598, 0x902745E6), (0x90274614, 0x9027466E),
    (0x9027467C, 0x902746FE), (0x9027470C, 0x90274744), (0x90274AC8, 0x90274B02),
    (0x90275E3C, 0x90275E46), (0x90276446, 0x90276482), (0x902ADF76, 0x902ADFC2),
    (0x902AE092, 0x902AE0DA), (0x902AE16A, 0x902AE1F8), (0x902AE24C, 0x902AE25A),
    (0x902AE25A, 0x902AE2D0),
) + CTORS + tuple((pc, pc+6) for pc in CB)
RO = (
    (0x900324F8, 20), (0x9004073C, 16), (0x900FDFA8, 0x58), (0x900FE1F8, 60), (0x901114E4, 8),
    (0x901114EC, 4), (0x9011BD3C, 4), (0x9011BD40, 4), (0x9013BAB8, 4), (0x9013BF28, 4),
    (0x9013CFD4, 4), (0x9013D444, 4), (0x9013D614, 4), (0x9013DB38, 4), (0x9013DD84, 4),
    (0x9013DE24, 8), (0x90151554, 12), (0x901519B0, 4), (0x90151F7C, 4), (0x9015B2BC, 4),
    (0x90165CE8, 16), (0x90197AF0, 4), (0x90197B54, 4), (0x9019B310, 8), (0x901AA5D4, 8),
    (0x901AA6B4, 16), (0x901AA750, 4), (0x90274700, 4), (0x90274704, 8), (0x902AE2E4, 4),
    (0x9144C24C, 32), (0x9145D325, 9), (0x9147FB8A, 8), (0x9149B8F4, 64), (0x915432C0, 76),
) + tuple((pc, 4) for pc in RX)

PORT_POOL, PORT_BUFS, PORT_DATA = 0x20012000, 0x20012100, 0x20012200
POST_SWITCH = ((0x90225E2C, 0x902746AE, 0),)
DEQ_SWITCH = ((0x90225E24, 0x902746D4, 0),)
ARM_SWITCH = (
    (0x90225E3C, 0x902745B8, 19), (0x90225F0C, 0x9011BA86, 20), (0x90225F04, 0x9011BAE4, 0),
)


class Switch(Timed):
    windows = Timed.windows+ENTRY
    expected_writes = (1323, 1307)
    power_opno = POST_SWITCH*2

    def __init__(self, data, ram):
        super().__init__(data, ram)
        mem = self.mem
        for lo, hi in ENTRY:
            mem.map(lo, read(data, lo, hi-lo), "rx")
        for addr, n in RO:
            mem.map(addr, read(data, addr, n), "r")
        for addr, value in ((PTR, HANDLER), (HANDLER, 0x915171E8), (PRODUCT+16, 0x91524B78)):
            assert_equal(mem.read(addr, 4, 0, "r"), value, "previous placeholder")
            mem.regions[:] = [r for r in mem.regions if r.base != addr]
        for addr, n in ((PTR, 8), (HANDLER, 52), (PRODUCT, 136), (SW, 388), (OBJS, 0x7C0), (TABLE-32, 32)):
            mem.map(addr, b"\xa5"*n, "rw")
        mem.map(0x101257E4, bytes(8), "rw")
        for addr, n, mode in ((TABLE, 62*8, "r"), (LATCH, 8, "rw")):
            mem.map(addr, read(data, reset_copy(data, 0x903531F8, addr, n), n), mode)

        self.registering = False
        self.events = []
        mem.map(0x101410D4, bytes(4), "rw")
        self.sent = []
        # Supply fixed-pool slots 0 and 14 alongside the generator's slot 1.
        mem.map(POOL+128, pack(PORT_POOL), "r")
        mem.map(PORT_POOL, pack(0x9153924C, 0x91539278)+bytes(36)+pack(PORT_BUFS, 4, PORT_BUFS+192), "rw")
        mem.map(PORT_BUFS, bytes(256), "rw")
        mem.map(PORT_DATA, bytes(256), "rw")
        for i in range(4):
            obj = PORT_BUFS+i*64
            put(mem, obj, pack(0x91524090, PORT_DATA+i*64, 0, 64, 0, PORT_POOL+4))
            put(mem, obj+40, pack(obj+64 if i < 3 else 0, obj-64 if i > 0 else 0))
        mem.map(POOL+128+14*4, pack(QPOOL), "r")
        mem.map(QPOOL, pack(0x9153924C, 0x91539278)+bytes(36)+pack(QBUF, 1, QBUF), "rw")
        mem.map(QBUF, b"\xa5"*52, "rw")
        mem.map(QDATA, b"\xa5"*16, "rw")
        self.walk(0x9003854C, (QBUF,))
        self.walk(0x90038574, (QBUF, QDATA))
        put(mem, QBUF+12, pack(16))
        put(mem, QBUF+20, pack(QPOOL+4))

    def init_switches(self):
        dtors = tuple((0x90226040, pc+4, 0) for lo, hi in CTORS for pc in range(lo, hi, 2)
                      if u32(self.data, pc) & 0xD001F800 == 0xC000F000)
        assert_equal(len(dtors), 69, "registered destructors before tail")
        self.walk(0x900FDCD4, (), dtors, stop=0x90225CFC)
        self.walk(0x90040728, (), stop=0x90225CFC)
        self.walk(0x90165CD0, (), stop=0x90225CFC)
        cpu, _ = self.walk(0x900324B6, (), ((0x90226030, 0x900324C6, 1), (0x90226040, 0x900324D8, 0),
                                              (0x90226038, 0x900324DE, 0), (0x90225FE0, 0x90274730, 18)))
        assert_equal(tuple(peek(cpu, a) for a in (PTR, HANDLER, PRODUCT, PRODUCT+16, TABLE+42*8)),
                     (HANDLER, 0x915171E8, 0x91524B04, 0x91524B78, 0x103E4084), "OPNO objects")
        assert_equal(cpu.mem_read(PRODUCT+36, 1)[0], 0, "initial direct mode")
        self.walk(0x9013BCAA, (), stop=0x9013BCB2)
        self.walk(0x9019A8E4, (SW,))
        cpu, _ = self.walk(0x9013B9B2, (0, peek(cpu, PTR+4)), stop=0x9013B9BE)
        assert_equal((peek(cpu, SW), bytes(cpu.mem_read(SW+4, 2)), peek(cpu, SW+376)),
                     (0x9152BD48, bytes([17, 18]), PRODUCT+16), "KR switch object")
        # The STGC logger is a non-writing boundary here.
        self.mem.map(0x1035C938, pack(0x915432C0), "r")
        put(self.mem, SW+380, pack(0x1035C938))

    def state(self, index):
        obj = self.mem.read(TABLE+8*index, 4, 0, "r")
        return self.mem.read(obj+4, 4, 0, "r")

    def send(self, raw):
        before = len(self.events)
        self.input = pack(raw)+bytes(14)
        put(self.mem, C, self.input)
        self.walk(0x9019A96C, (SW, C))
        change = [(0x20062C19, 25, 1)] if raw & (1 << 22) else []
        expected = change + [(0x20062C10, 42, (raw >> 9) & 1), (0x20062C10, 58, 0), (0x20062C1A, 0, 0)]
        stops = POST_SWITCH*len(expected)+((0x90045BA4, 0x9019B2EC, OK),)
        assert_equal(self.mem.read(LATCH+4, 4, 0, "r"), 0, "first-record latch")
        cpu, path = self.walk(0x9019A9B2, (SW, C+32), stops)
        seen(path, 0x9019B1D8, 0x9019B200, 0x9019A98A, 0x90151EB6, 0x90151E32)
        assert_equal((peek(cpu, LATCH+4), peek(cpu, C+32)), (1, SW+384), "record accepted")
        assert_equal(self.events[before:], expected, "switch queue order")
        assert_equal((self.state(42), self.state(25)), (0xFFFFFFFF, 0xFFFFFFFF), "not yet delivered")
        if change:
            seen(path, 0x9019AC12, 0x9019AC2C, 0x9019B1D8)

    def repeat_zero(self):
        # A separate branch: an unchanged second record must not resend IDs 42 and 58.
        self.send(0)
        self.drain()
        prev = len(self.events)
        put(self.mem, C, self.input)
        self.walk(0x9019A96C, (SW, C))
        _, path = self.walk(0x9019A9B2, (SW, C+32), POST_SWITCH+((0x90045BA4, 0x9019B2EC, OK),))
        seen(path, 0x9019B1F0, 0x9019B20A, 0x9019B220, 0x9019B284, 0x9019B2BA)
        assert_equal(self.events[prev:], [(0x20062C1A, 0, 0)], "second record terminator only")
        self.drain()
        return h(self.events[-1][0])

    def producers(self, info):
        out = super().producers(info)
        assert_equal(self.events, [(0x20062C10, i, 0) for i in (53, 57)], "power updates")
        self.drain()
        assert_equal((self.state(53), self.state(57)), (0, 0), "power after delivery")
        return out

    def system(self, msg, stops=()):
        # Power wrote 53=0, other unreported switches retain their constructed values.
        if stops == NOTICE:
            stops = (NOTICE[:2]+((0x90241454, 0x90322E34, OK),)+LOCK
                     + ((0x9024144C, 0x9032762E, 0xF0062C00),)+LOCK)
        else:
            stops = tuple(t for t in stops if t[0] != 0x90111440)
        return super().system(msg, stops)

    def boundary(self, cpu, arm, target, lr):
        r0, r1, r2, r3 = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4)]
        if target == 0x90225F0C and self.registering:
            self.opno_task = peek(cpu, r0+8)-1, peek(cpu, r0)
            assert_equal(self.opno_task, (0x900E62A4, PRODUCT), "OPNO task address")
            assert_equal((bytes(cpu.mem_read(r0+40, 8)), peek(cpu, r0+12)), (b"OPNOMAIN", 38), "OPNO task")
        elif target == 0x90225F04 and self.registering:
            assert_equal((r0, r1), (20, 0), "OPNO start")
        elif target == 0x90225E2C:
            assert_equal((r0, r2, peek(cpu, r1+4)), (19, 1, 2), "OPNO queue")
            if r1 not in range(PORT_DATA, PORT_DATA+256, 64) or r1 in self.sent:
                raise ValueError("unexpected OPNO buffer")
            self.sent.append(r1)
            self.events.append((peek(cpu, r1+12), peek(cpu, r1+28) & 0xFFFF, peek(cpu, r1+32)))
        elif target == 0x90045BA4:
            assert_equal((r0, r2, r3, peek(cpu, r1)), (0x1035C938, 9, 0, 18), "STGC record")
            assert_equal(bytes(cpu.mem_read(r1+4, 18)), self.input, "STGC payload")
        elif target in (0x90111440, 0x90151EB6):
            raise ValueError("OPNO read/write must execute natively")
        else:
            super().boundary(cpu, arm, target, lr)

    def boot_opno(self):
        from unicorn import arm_const as arm

        def callbacks(slot, lr):
            return tuple((u32(self.data, u32(self.data, a)+slot)-1, lr, OK) for a in RX)

        self.registering = True
        cpu, _ = self.walk(0x90032494, (), callbacks(12, 0x901AA592)+ARM_SWITCH)
        self.registering = False
        assert_equal(cpu.mem_read(PRODUCT+36, 1)[0], 0, "not running yet")
        entry, arg = self.opno_task
        cpu, path = self.walk(entry, (0, arg), callbacks(8, 0x9015186E), stop=0x90225E24)
        seen(path, 0x9015B250, 0x901517F4, 0x902746D0)
        assert_equal(cpu.mem_read(PRODUCT+36, 1)[0], 1, "asynchronous mode")
        self.regs = returned(self.mem, cpu, arm, 0, 0x902746D4)
        self.suspend(cpu, arm)

    def suspend(self, cpu, arm):
        assert_equal((cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R2)),
                     (19, 0xFFFFFFFF), "same OPNO queue at wait")
        self.slot = cpu.reg_read(arm.UC_ARM_REG_R1)
        self.stack = bytes(cpu.mem_read(0x20001000, 4096))

    def drain(self):
        # Hand back only a buffer previously captured at enqueue. No scheduler.
        put(self.mem, 0x20001000, self.stack)
        while self.sent:
            ptr = self.sent.pop(0)
            tag = self.mem.read(ptr+12, 4, 0, "r")
            put(self.mem, self.slot, pack(ptr))
            pc, path = 0x902746D4, []
            for target, lr, result in LOCK+DEQ_SWITCH:
                cpu, arm, trace = run_cpu(self.mem, self.regs, pc, target, self.windows, limit=8000)
                path.extend(trace)
                self.regs = returned(self.mem, cpu, arm, result, lr)
                pc = lr
            self.trace.extend(path)
            handler = {0x20062C10: 0x90151BF0, 0x20062C19: 0x90151910, 0x20062C1A: 0x90151878}[tag]
            seen(path, 0x9015B280, 0x90151C6E, handler, 0x90274614, 0x900385C0, 0x902746D0)
            self.suspend(cpu, arm)
            assert_equal(peek(cpu, PORT_POOL+48), 4-len(self.sent), "dequeued buffer released")


def check(data):
    for vt, name, slots in (
        (0x91524AE0, "COPNOInitComStartUp", {0: 0x900324B6}),
        (0x9151724C, "COPNOStartUp", {0: 0x90032494}),
        (0x915171E8, "COPNOHandler", {16: 0x90111440}),
        (0x91524B04, "COPNOProductManager", {8: 0x9015B250, 16: 0x90151C6E,
                                            28: 0x901517F4, 48: 0x901512CA}),
        (0x91524B78, "COPNOProductManager", {0: 0x90151EB6}),
        (0x91516674, "COPNOSwitch", {44: 0x9013DB74}),
        (0x9151DE6C, "COPNOQueueButton", {44: 0x9013DDCC}),
        (0x9152BD48, "CKRRCCameraSwitchInfo", {8: 0x9019A8E4, 24: 0x9019A96C, 28: 0x9019A9B2}),
        (0x915432C0, "CSTGCInformationManagerImpl", {72: 0x90045BA4}),
    ):
        rtti(data, vt, name, slots)


def run_case(p, sample, info, release, bits, delivered):
    p.send(bits)
    if delivered:
        p.drain()
    a, b = p.state(42), p.state(25)
    expected42 = (bits >> 9) & 1 if delivered else 0xFFFFFFFF
    expected25 = 1 if delivered and bits & (1 << 22) else 0xFFFFFFFF
    assert_equal((a, b), (expected42, expected25), "stored switch words")
    # Only rollout's assertion plan uses these. Any intercepted OPNO call is fatal.
    p.switches[42], p.switches[25] = int(bool(a & 255)), int(b == 1)
    start = len(p.trace)
    result = rollout(p, sample, info, "preinit", release, RELEASE)
    path = p.trace[start:]
    seen(path, 0x903283C8, 0x90111440, 0x901512CA, 0x90151362, 0x903283F0)
    if a & 255:
        seen(path, 0x90330804, 0x90111440, 0x90151362, 0x90330810)
    assert_equal(p.queries, [], "no host OPNO queries")
    return {"switch_bits": [i for i in (9, 22) if bits & (1 << i)],
            "delivered": delivered, "opno42": h(a), "opno25": h(b),
            "pending": len(p.sent), "switch_ids": [n for t, n, _ in p.events[2:-1]],
            **{k: result[k] for k in ("field", "44", "controller_modes", "foreground_stop",
                                      "steps", "pc_sha256_le32")}}


def verify(data):
    exact_image(data)
    check(data)
    cases = []
    for field, variants in (
        (2, ((0, False), (0, True), (1 << 9, True))),
        (0, ((1 << 9, True), ((1 << 9) | (1 << 22), True))),
    ):
        sample, info, ram = process(data, record_setup(data, "immediate"), "immediate", 0, field)
        p = Switch(data, ram)
        p.start()
        p.init_switches()
        p.boot_opno()
        x = Launch(data)
        x.before_sysc()
        p.preinit(info)
        x.messages.append(p.posts[-1])
        x.after_sysc()
        key = x.release_key(0)
        assert_equal(key, 0x54, "release key")
        if field == 2:
            repeat = deepcopy(p).repeat_zero()
        for bits, delivered in variants:
            q = deepcopy(p)
            cases.append(run_case(q, sample, info, x.messages[-1][1], bits, delivered))
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False,
            "task": "OPNOMAIN", "priority_argument": 38, "host_expirations_per_case": 1,
            "input_size": 18, "power_updates": [53, 57], "repeat_zero_only": repeat, "cases": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
