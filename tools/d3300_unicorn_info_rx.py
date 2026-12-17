#!/usr/bin/env python3
"""D3300 B: controlled KR receive worker replay. No device, reset or clock."""
from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path

from d3300_info_boot_path import rtti, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_lcd_dispatch import OK
from d3300_unicorn_info_start_event import pack, word, returned
import d3300_unicorn_info_kr_record as kr
from d3300_unicorn_info_kr_record import RAM, OPERATOR, REGISTRY, SCRATCH, KR, CNT, put, peek
from d3300_unicorn_info_jfbs import Launch, SYS_PORT
from d3300_unicorn_info_preinit import SYS, RELEASE, MANAGER, QUEUE, KR_CTRL, POWER, RISC, OPNO, PIPE, BUS, PARSER, KR_PORT
from d3300_unicorn_info_resume import LOCK, reset_copy, rollout, seen
from d3300_unicorn_info_opno import SW, POST_SWITCH
from d3300_unicorn_info_storage import Storage

RX, CMD, FILTER = KR_CTRL+12, KR_CTRL+1804, KR_CTRL+104
G, DRIVER = 0x1013D910, 0x10320544
INFO = bytes([2])+bytes(37)+bytes([30])+bytes(11)
FRAMES = {45: INFO, 3: bytes(15), 24: bytes(4), 17: pack(1 << 9)+bytes(14)}

CTX, RING, WAITS = KR_CTRL+176, KR_CTRL+180, KR_CTRL+1808
HANDLERS, RECEIVERS = 0x1012B708, 0x91478640
RX_WAIT, RX_POST = 0x90225F34, 0x90225F3C
K_WAKE, K_RX, K_MAIL, K_PARSE, K_RING = 21, 22, 23, 24, 25
ENTRY = (
    (0x9024134E, 0x90241352), (0x902415CA, 0x90241634), (0x90323B92, 0x90323BAC),
    (0x900323C4, 0x9003240C), (0x900F4A3A, 0x900F4A58), (0x900FA71C, 0x900FA832),
    (0x900FBB20, 0x900FBB98), (0x900FCCA2, 0x900FCCC4), (0x900FCD30, 0x900FCD54),
    (0x900FCD76, 0x900FCD78), (0x900FD1C0, 0x900FD1FE), (0x900FD298, 0x900FD2BC),
    (0x900FD3A6, 0x900FD56A), (0x900FD5D4, 0x900FD5D8), (0x900FD710, 0x900FD74A),
    (0x900FD980, 0x900FD994), (0x9011BB18, 0x9011BB68), (0x9013B6B0, 0x9013B6B6),
    (0x9013B786, 0x9013B7AA), (0x9013B8BE, 0x9013B8C6), (0x9013B8D6, 0x9013BA90),
    (0x9013BAF4, 0x9013BAFC), (0x9013C164, 0x9013C180), (0x9013C1A4, 0x9013C24E),
    (0x9013C938, 0x9013C93E), (0x9013C98C, 0x9013C996), (0x9013C99C, 0x9013C9A2),
    (0x9013CA04, 0x9013CA44), (0x9013CA4A, 0x9013CA90), (0x9013CA98, 0x9013CAA6),
    (0x9013CAC2, 0x9013CB7A), (0x9013CBB8, 0x9013CBBC), (0x9013CC04, 0x9013CC08),
    (0x9013CCD2, 0x9013CDC4), (0x90154980, 0x901549E0), (0x90154A30, 0x90154A4C),
    (0x90161A72, 0x90161A90), (0x90165CB2, 0x90165CBE), (0x90165FF0, 0x90165FF4),
    (0x90168ACC, 0x90168B78), (0x90168B7C, 0x90168BC4),
    (0x9017A6B4, 0x9017A6D0), (0x9017A6F4, 0x9017A7A8), (0x9017A814, 0x9017AA34),
    (0x9017AA48, 0x9017AA52), (0x9017AA58, 0x9017AA64), (0x90274A7E, 0x90274A82),
    (0x90276446, 0x90276480), (0x9028D270, 0x9028D27C), (0x9028D28E, 0x9028D2FE),
    (0x902D00C0, 0x902D00C6),
)
RO = (
    (0x90032470, 16), (0x900F4A58, 8), (0x900FAC1C, 4), (0x900FBD10, 16),
    (0x900FCD78, 24), (0x900FD5D8, 20), (0x900FD974, 4), (0x900FDB98, 4),
    (0x9013BA90, 56), (0x9013BEC8, 4), (0x9013C548, 12), (0x9013C984, 4),
    (0x9013C9F4, 4), (0x9013CA90, 8), (0x9013CDC4, 12), (0x90154A4C, 12),
    (0x90161BB4, 4), (0x901663A8, 4), (0x90168B78, 4), (0x9017AA34, 20),
    (0x9017AB04, 8), (0x9028D30C, 28), (0x902D04B0, 4), (0x9144C210, 8),
    (RECEIVERS, 106*4+8), (0x91478AD0, 24), (0x915892D6, 8),
)
GUARDS = tuple((fn, lr, int(fn == 0x90226030))
               for a, b, c in ((0x900323D8, 0x900323EA, 0x900323F0),
                               (0x9028D2A2, 0x9028D2B2, 0x9028D2BA),
                               (0x9028D2C8, 0x9028D2D8, 0x9028D2E0))
               for fn, lr in ((0x90226030, a), (0x90226040, b), (0x90226038, c)))
START = GUARDS+(
    (0x9013B6BC, 0x901549A6, OK), (0x90225F0C, 0x9011BA86, K_RX),
    (0x90225F98, 0x90168AF0, K_WAKE), (0x90225FE0, 0x90274730, 26),
    (0x90225E3C, 0x902745B8, K_MAIL), (0x90225F0C, 0x9011BA86, K_PARSE),
    (0x90225F04, 0x9011BAE4, 0), (0x9012B7C8, 0x900FD512, 0),
    (0x9012B800, 0x900FD516, 0x1035C938), (0x90166F2C, 0x900FD52C, 0x20013C00),
    (0x90225C24, 0x9011BB42, 0), (0x90225F04, 0x9011BAE4, 0),
)


def supplement(mem, addr, raw, mode):
    """Map only uncovered portions of a stock region; reject byte conflicts."""
    end, pos = addr+len(raw), addr
    for seg in sorted(mem.regions, key=lambda r: r.base):
        lo, hi = max(addr, seg.base), min(end, seg.base+len(seg.data))
        if lo >= hi:
            continue
        if pos < lo:
            mem.map(pos, raw[pos-addr:lo-addr], mode)
        assert_equal(seg.data[lo-seg.base:hi-seg.base], raw[lo-addr:hi-addr], "same source")
        if not set(mode).issubset(seg.mode):
            raise ValueError("different mapping permission")
        pos = hi
    if pos < end:
        mem.map(pos, raw[pos-addr:], mode)


class Reception(Storage):
    windows = kr.WIN+Storage.windows+ENTRY

    def __init__(self, data):
        source = kr.setup(data, "absent")
        ram = bytes(next(s for s in source.regions if s.base == RAM).data)
        super().__init__(data, ram)
        mem = self.mem
        # Replace the smaller harness's prebound KR controller with uninitialised storage.
        mem.regions[:] = [s for s in mem.regions if s.base not in (0x10128734, OPERATOR, REGISTRY)
                          and not KR_CTRL <= s.base < KR_CTRL+3176]
        for s in mem.regions:
            if s.base in (RAM, 0x103DCAD0):
                s.mode = "rw"
        for s in source.regions:
            if s.base not in (0x20001000, kr.PIPE, kr.FRAME):
                supplement(mem, s.base, s.data, s.mode)
        for lo, hi in ENTRY:
            supplement(mem, lo, read(data, lo, hi-lo), "rx")
        for at, size in RO:
            supplement(mem, at, read(data, at, size), "r")
        for at, size in ((G-12, 40), (HANDLERS, 106*4+32), (0x1013F3C4, 4)):
            mem.map(at, read(data, reset_copy(data, 0x903531F8, at, size), size),
                    "r" if at == HANDLERS else "rw")
        for at, size in ((0x101257DC, 8), (0x101274A4, 16), (0x10128734, 8),
                         (KR_CTRL, 3176), (0x1038DC48, 12), (DRIVER, 12)):
            mem.map(at, bytes(size), "rw")
        supplement(mem, 0x10491120, self.extra_records(), "rw")
        # Keep hot-lookup ordering cheap without widening the decoder's execution budget.
        hot = (0x20001000, RAM, OPERATOR, 0x103DCAD0, kr.DESCRIPTORS, kr.TABLE, kr.OUT, SCRATCH)
        mem.regions.sort(key=lambda s: (s.base not in hot, "w" not in s.mode))
        self.rx_tasks, self.rx_posts, self.tx, self.names, self.registered = [], [], [], [], []
        self.handled, self.changes, self.waits = [], [], []
        self.order = ()

    def extra_records(self):
        buf = bytearray(0x10495608-0x10491120)
        for r in self.mem.regions:
            if 0x10491120 <= r.base < 0x10495608:
                lo = r.base-0x10491120
                buf[lo:lo+len(r.data)] = r.data
        return buf

    def boundary(self, cpu, arm, target, lr):
        r0, r1, r2, r3 = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4)]
        if target == 0x90225F0C and not self.registering and peek(cpu, r0) in (RX, PARSER):
            self.rx_tasks.append((peek(cpu, r0+8)-1, peek(cpu, r0), peek(cpu, r0+12),
                                  bytes(cpu.mem_read(r0+40, 8))))
        elif target == 0x90225F04 and r0 in (K_RX, K_PARSE):
            assert_equal(r1, 0, "KR task start")
            self.registered.append(r0)
        elif target == 0x90225F98:
            self.names.append((peek(cpu, r0+8), peek(cpu, r0+12), bytes(cpu.mem_read(r0+16, 8))))
        elif target == RX_POST:
            self.rx_posts.append((r0, r1))
        elif target == RX_WAIT:
            assert_equal((r0, r1, r2), (K_WAKE, 1, 0xFFFFFFFF), "SYSC wait arguments")
            assert_equal(self.rx_posts.count((K_WAKE, 1)), 1, "not woken")
            self.waits.append(r0)
        elif target == 0x90225F80:
            assert_equal((r0, self.waits), (K_WAKE, [K_WAKE]), "delete after wait")
        elif target == 0x9013291C:
            assert_equal((r0, r2), (kr.NOTIFIER, u32(self.data, kr.DESCRIPTORS+r1*20)), "changed property")
            self.changes.append(r1)
        elif target == 0x9017AA68 and lr in (0x900FBB38, 0x900FD1E0):
            assert_equal((r0, r3), (KR_CTRL+4, 0), "TX boundary")
            self.tx.append((r1, peek(cpu, r2)))
        else:
            super().boundary(cpu, arm, target, lr)

    def boot_rx(self):
        self.walk(0x9013BBD2, (), stop=0x9013BBDA)
        self.walk(0x9013BD14, (), stop=0x9013BD1C)
        self.walk(0x9019F05E, (RISC,))
        self.walk(0x9019EB70, (POWER,))
        self.walk(0x9017AA1E, (), stop=0x90225CFC)
        cpu, path = self.walk(0x900323C4, (), START)
        seen(path, 0x9028D28E, 0x900FA71C, 0x90154A30, 0x9017A6B4, 0x9013CA04, 0x9013B6B0,
             0x9029BE18, 0x900F4A4C, 0x90154980, 0x9017A6F4, 0x9013CA4A, 0x900FD3AC,
             0x9013CAC2, 0x9013CB32, 0x9013C1A4, 0x9013B8D6, 0x9013B91C, 0x9017A790)
        assert_equal(self.rx_tasks, [(0x900E62A4, RX, 20, b"KRCCRCVC"),
                                     (0x900E62A4, PARSER, 20, b"KRCCMSGA")], "task registrations")
        assert_equal(self.registered, [K_PARSE, K_RX], "task start requests")
        assert_equal(tuple(peek(cpu, a) for a in (G+8, G+12, RX+56, RX+60, SW+376, SW+380, POWER+124,
                                                  KR+696, KR+704, KR_CTRL+3088, WAITS+24, WAITS+76, WAITS+128)),
                     (CMD, FILTER, RING, 100, OPNO, 0x1035C938, OPNO, PIPE, MANAGER, KR_PORT, 0x32, 1, 0x70000),
                     "links and waiting masks")

        from unicorn import arm_const as arm
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), OK, "KR InitCom")
        entry, arg, _, _ = self.rx_tasks[0]
        cpu, path = self.walk(entry, (0, arg), ((0x90225F98, 0x90168AF0, K_RING),
                                                (0x9017AA68, 0x900FBB38, OK)), stop=RX_WAIT)
        seen(path, 0x9017A9DA, 0x9017A918, 0x90161A72, 0x900FBB3A, 0x90168B2A)
        assert_equal(self.names, [(0, 1, b"KRCCWKUP"), (0, 0x7FFFFFFF, b"KRCCRSEM")], "semaphores")
        assert_equal((peek(cpu, G), peek(cpu, G+4), peek(cpu, DRIVER+4)), (RING, RING, 0x9017A89D), "reader")
        for i in range(100):
            assert_equal(peek(cpu, RING+i*12), RING+(i+1) % 100*12, "RX ring link")
        self.rx_suspend(cpu, arm)
        assert_equal(self.tx, [(1, 1)], "initial TX request")

    def rx_suspend(self, cpu, arm):
        assert_equal(tuple(cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(3)),
                     (K_RING, 1, 0xFFFFFFFF), "ring semaphore")
        self.rx_stack = bytes(cpu.mem_read(0x20001000, 4096))
        self.rx_regs = returned(self.mem, cpu, arm, 0, 0x90168B3E)

    def receive(self, kind):
        """Only the registered driver callback receives host-supplied bytes."""
        raw = FRAMES[kind]
        ptr = self.mem.read(G, 4, 0)
        callback = self.mem.read(DRIVER+4, 4, 0)-1
        obj = u32(self.data, RECEIVERS+4*kind)
        assert_equal(self.mem.read(obj+4, 2, 0), kind+256*len(raw), "kind and length")
        put(self.mem, kr.FRAME, raw)
        before = len(self.rx_posts)
        cpu, path = self.walk(callback, (kind, kr.FRAME, len(raw), 0), ((RX_POST, 0x90168B6A, 0),))
        seen(path, 0x900FBB94, 0x9013B786, u32(self.data, peek(cpu, obj)+24)-1, 0x9017A8EA,
             0x9017A8F2, 0x90168B58, 0x9013B7A4)
        assert_equal((peek(cpu, G), peek(cpu, ptr+4), cpu.mem_read(ptr+8, 1)[0]),
                     (peek(cpu, ptr), 1, kind), "queued")
        assert_equal(self.rx_posts[before:], [(K_RING, 1)], "signal")

    def consume(self):
        ptr = self.mem.read(G+4, 4, 0)
        assert_equal(self.mem.read(ptr+4, 4, 0), 1, "must have record")
        assert_equal(self.rx_posts.count((K_RING, 1)) > len(self.handled), True, "pending wake")
        kind = self.mem.read(ptr+8, 1, 0)
        obj = u32(self.data, RECEIVERS+kind*4)
        wake = ((RX_POST, 0x90168B6A, 0),)
        group = LOCK[:1]+((0x9013291C, 0x90169848, OK),)*5+((0x901329D8, 0x90166286, OK),)+LOCK[1:]
        # A bound selector posts through the stock port wrapper before the post-hook.
        direct = QUEUE if self.mem.read(PIPE, 4, 0) else ()
        calls = {
            3: ((0x9016620E, 0x9019ECC0, OK),)+POST_SWITCH*2+direct+LOCK+LOCK[:1]+wake+LOCK[1:],
            24: direct+LOCK*2,
            45: group+direct,
            17: POST_SWITCH*3+((0x90045BA4, 0x9019B2EC, OK), (0x9017AA68, 0x900FD1E0, OK)),
        }
        self.input = FRAMES[kind]  # logger assertion only
        put(self.mem, 0x20001000, self.rx_stack)
        last = len(self.rx_posts)
        pc, regs, path = 0x90168B3E, self.rx_regs, []
        for target, lr, result in calls[kind]:
            cpu, arm, trace = run_cpu(self.mem, regs, pc, target, self.windows, limit=24000)
            path.extend(trace)
            regs = returned(self.mem, cpu, arm, result, lr)
            self.boundary(cpu, arm, target, lr)
            pc = lr
        cpu, arm, trace = run_cpu(self.mem, regs, pc, RX_WAIT, self.windows, limit=24000)
        path.extend(trace)
        self.trace.extend(path)
        self.rx_suspend(cpu, arm)
        seen(path, 0x9017AA08, 0x9017A852, 0x9013B786, u32(self.data, peek(cpu, obj)+28)-1,
             0x900FBB5E, peek(cpu, HANDLERS+4*kind)-1, 0x9013B7A4, 0x9017AA14, 0x90168B2A)
        assert_equal((peek(cpu, G+4), peek(cpu, ptr+4)), (peek(cpu, ptr), 0), "consumed")
        assert_equal(self.rx_posts[last:], [(K_WAKE, 1)] if kind == 3 else [], "KRCCWKUP")
        if kind == 3:
            seen(path, 0x9019ED6C, 0x900FCD30, 0x9013CD42, 0x9013CCD2, 0x900FCCC0,
                 0x900FD710, 0x90168B58, 0x900FD73C)
            assert_equal(peek(cpu, WAITS+76), 0, "one-shot wake delivered")
        if kind == 45:
            seen(path, 0x9019CD66, 0x90166252, 0x9019DF06, 0x9029C0A2)
            assert_equal((path.count(0x9016981C), path.count(0x90169A5E), peek(cpu, CNT)),
                         (79, 79, 1), "group assignments and latch")
        self.handled.append(kind)
        if self.sent:
            self.drain()

    def producers(self, info):
        from unicorn import arm_const as arm
        for kind in self.order:
            self.receive(kind)
        assert_equal((self.posts, self.events, self.mem.read(CNT, 4, 0)), ([], [], 0), "pending records")
        for _ in self.order:
            self.consume()
        have_info, have_risc = 45 in self.order, 24 in self.order
        expected_changes = [44, 47, 48, 823, 80] if have_info else []
        assert_equal((self.handled, self.tx, self.changes),
                     (list(self.order), [(1, 1), (16, 31)], expected_changes), "stock dispatch")
        assert_equal((self.state(42), self.state(25), self.mem.read(kr.CELL, 4, 0), self.mem.read(RAM+60, 4, 0)),
                     (1, 0xFFFFFFFF, 1, int(have_info)), "switch and property state")
        assert_equal(self.posts, [], "no early port posts")
        ready = 3 in self.order
        expected = (0, PIPE+104 if have_risc else 0, PIPE+200 if ready else 0,
                    PIPE+488 if have_info else 0)
        assert_equal(tuple(self.mem.read(PIPE+i, 4, 0) for i in (0, 24, 36, 80)), expected, "unbound buffer")
        hooks = ((0x90241394, 0x902415CE, OK), (0x90241398, 0x902415D2, OK))
        wait = ((RX_WAIT, 0x90168B3E, 0), (0x90225F80, 0x90168B16, 0))
        ports = ((0x902414C2, 0x902415DA, OK), (0x902414D6, 0x902415DE, OK))
        steps = QUEUE*(int(have_risc)+int(ready)+int(have_info))+hooks+(wait+ports if ready else ())
        cpu, path = self.walk(0x902415C4, (BUS,), steps, stop=0x902415E8 if ready else RX_WAIT)
        seen(path, 0x9024134A, 0x90323B6C, 0x900FA9F0, 0x9029BE70, 0x9029BE3C, 0x9024134E,
             0x90323B92, 0x900FA92C, 0x90168B2A)
        risc = pack(0x20061A00, 0, 0, 0x6000001A, 0x103)+bytes(12)
        power = pack(0x20061A00, 3, 0, 0x6000001A, 0x201)+bytes(12)
        messages = ([risc] if have_risc else [])+([power] if ready else [])+([info] if have_info else [])
        assert_equal(self.posts, [(SYS_PORT, m) for m in messages], "deferred order")
        if ready:
            seen(path, 0x90168B04, 0x902415D6, 0x902415DE)
            assert_equal((cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R1),
                          peek(cpu, KR_CTRL+172)), (SYS, 0x9032614F, 0), "released to first callback")
        else:
            args = tuple(cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(3))
            assert_equal((args, self.waits, self.rx_posts.count((K_WAKE, 1)), self.wire),
                         ((K_WAKE, 1, 0xFFFFFFFF), [], 0, []), "unsignalled wait")
        return self.messages(SYS_PORT)


def verify(data):
    exact_image(data)
    for vt, name, slots in (
        (0x91536480, "CKRCCReceptionController", {8: 0x9017A9DA}),
        (0x915241F8, "CKRCCCommandManager", {8: 0x9013B786, 16: 0x9013B7A4}),
        (0x915162A8, "CKRCCConfig", {0: 0x9013CA4A}),
        (0x9151B36C, "CKRCCController", {0: 0x900FBB3A, 4: 0x900FBB5E, 8: 0x900FBB94}),
        (0x9151B460, "CKRCCController", {0: 0x900FCCC0}),
        (0x9151D23C, "CSYSCSysManager", {20: 0x9032614E}),
    ):
        rtti(data, vt, name, slots)
    assert_equal(thumb_branch(data, 0x902415D2), 0x9024134E, "startup wait")
    assert_equal(tuple(u32(data, RECEIVERS+4*i) for i in (3, 17, 24, 45)),
                 (POWER, SW, RISC, KR), "record table")
    launch = Launch(data)
    launch.before_sysc()
    base = Reception(data)
    base.start()
    base.init_switches()
    base.boot_rx()
    base.boot_opno()
    base.prepare()
    missing = deepcopy(base)
    missing.order = (45, 24, 17)
    missing.producers(kr.MESSAGE)
    cases = []
    for order in ((45, 24, 3, 17), (3, 17, 24, 45)):
        p, jf = deepcopy(base), deepcopy(launch)
        p.order = order
        p.preinit(kr.MESSAGE)  # expected bytes only, not written to PIPE
        jf.messages.append(p.posts[-1])
        jf.after_sysc()
        key = jf.release_key(0)
        summary = {"field": INFO[0], "44": p.mem.read(RAM+60, 4, 0)}
        messages = p.messages(SYS_PORT)[:3]
        out = rollout(p, summary, messages[2], "preinit", jf.messages[-1][1], RELEASE)
        assert_equal((key, out["controller_modes"], out["foreground_stop"]),
                     (0x54, [9, 1], "0x901FAE8E"), "release and foreground")
        cases.append({"rx_order": p.handled, "opno_messages": [s[1] for s in p.events if s[1]],
                      "deferred_subtypes": [word(m, 4) for m in messages], "writes": p.changes,
                      "wake_posts": p.rx_posts.count((K_WAKE, 1)), "flags": p.flags, "jfbs_key": key,
                      **{k: out[k] for k in ("controller_modes", "foreground_stop", "steps", "pc_sha256_le32")}})
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False, "external_link": False,
            "rx_callback": h(base.mem.read(DRIVER+4, 4, 0)-1), "ring_slots": base.mem.read(RX+60, 1, 0),
            "without_power": {"rx_order": missing.handled, "stop": h(RX_WAIT),
                              "deferred_subtypes": [word(m, 4) for m in missing.messages(SYS_PORT)],
                              "wake_posts": missing.rx_posts.count((K_WAKE, 1)),
                              "ui_messages": len(missing.wire)}, "cases": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
