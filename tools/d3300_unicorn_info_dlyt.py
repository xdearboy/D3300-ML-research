#!/usr/bin/env python3
"""D3300 B: follow one DLYT request through its callback and JAFF task, not a clock."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from d3300_info_boot_path import rtti, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_info_lcd_dispatch import OK
from d3300_unicorn_info_start_event import C, pack, word
from d3300_unicorn_info_kr_record import setup as record_setup, process, put, peek
from d3300_unicorn_info_jfbs import Launch, SYS_PORT, ALLOC, POST as ENQUEUE
from d3300_unicorn_info_preinit import Preinit, RELEASE
from d3300_unicorn_info_resume import AP, SUSPEND, seen, rollout

GEN, TIMER, MANAGER = 0x1031A9CC, 0x104B14CC, 0x10145F60
POOL, BUF, DATA = 0x20010000, 0x20010100, 0x20010200
FLAG, TASK, ALARM = 15, 16, 17  # Opaque handles returned by the host.
ENTRY = (
    (0x90021094, 0x900210CA), (0x900233CC, 0x9002347E), (0x90025514, 0x90025598),
    (0x9002C950, 0x9002CB2E), (0x90030076, 0x9003007A), (0x900300BE, 0x90030222),
    (0x90030232, 0x900302B0), (0x9003854C, 0x9003857C), (0x900385C0, 0x900385EA),
    (0x9003861E, 0x9003868C), (0x900E6298, 0x900E62A6), (0x900E62C0, 0x900E62CA),
    (0x900E6340, 0x900E636A), (0x900F44A4, 0x900F44AE), (0x9011BA30, 0x9011BA9E),
    (0x9011BAD0, 0x9011BAFA), (0x9011BBCA, 0x9011BBE2), (0x90129530, 0x9012953C),
    (0x90163CA8, 0x90163CBC), (0x90163D00, 0x90163DD0), (0x90164BE6, 0x90164C56),
    (0x90164C5A, 0x90164C84), (0x90225F44, 0x90225F4C), (0x90274500, 0x90274576),
    (0x902747D0, 0x902748C2), (0x902748CC, 0x90274910), (0x90274AB0, 0x90274AC6),
    (0x902763EE, 0x90276418), (0x902850CE, 0x902850EE), (0x90285102, 0x90285106),
    (0x9028B59C, 0x9028B5D2), (0x9028BA6A, 0x9028BAD6), (0x9028D328, 0x9028D364),
    (0x9028D36E, 0x9028D384), (0x903333C2, 0x90333444), (0x90382CB0, 0x90382D18),
)
RO = (
    (0x90023480, 24), (0x9002CB30, 16), (0x9003868C, 4), (0x900E62E4, 4),
    (0x900E6370, 8), (0x900F4510, 4), (0x9011BBE4, 12), (0x90163DF4, 8),
    (0x90164C98, 4), (0x90274578, 4), (0x902748C4, 8), (0x90274910, 4),
    (0x90276420, 8), (0x90285128, 12), (0x9028BAEC, 4), (0x90382D18, 4), (0x91281AFF, 13), (0x91499ACB, 8),
)
CREATE = ((0x90225FC8, 0x90274802, FLAG), (0x90225F0C, 0x9011BA86, TASK),
          (0x90225F04, 0x9011BAE4, 0), (0x90025058, 0x900210B2, OK))
ARM = ((0x90225F78, 0x90274966, ALARM), (0x90225EDC, 0x902749F2, 0))
CALLBACK = ((0x90225F2C, 0x9002CA2C, 7), (0x90225FD0, 0x90274852, 0),
            (0x90225DA0, 0x9028D35A, 0))
WAIT = ((0x90225F24, 0x9002CA50, 0), (0x90225FB8, 0x9027489E, 0))
TAKE = ((0x90225F2C, 0x9002CACA, 7), (0x90225F1C, 0x9002CADE, 0))
FORWARD = ((ALLOC, 0x9002CAF8, OK), (ENQUEUE, 0x9002CB1C, OK))


class Timed(Preinit):
    windows = Preinit.windows + ENTRY

    def __init__(self, data, ram):
        super().__init__(data, ram)
        self.task = self.timer = self.wake = self.delay = None
        for lo, hi in ENTRY:
            self.mem.map(lo, read(data, lo, hi-lo), "rx")
        for addr, n in RO:
            self.mem.map(addr, read(data, addr, n), "r")
        # A pre-existing, unlocked one-item pool at slot 1, not a system allocator.
        for addr, val in ((0x1011D424, 1), (MANAGER, 0x9152F768), (MANAGER+20, POOL+128),
                          (POOL+132, POOL), (0x1011E138, 1), (0x102FDB68, 0x9151F698)):
            self.mem.map(addr, pack(val), "r")
        self.mem.map(GEN, b"\xa5"*100, "rw")
        self.mem.map(POOL, pack(0x9153924C, 0x91539278)+bytes(36)+pack(BUF, 1, BUF), "rw")
        self.mem.map(BUF, b"\xa5"*52, "rw")
        self.mem.map(DATA, b"\xa5"*12, "rw")
        self.walk(0x9003854C, (BUF,))
        self.walk(0x90038574, (BUF, DATA))
        put(self.mem, BUF+20, pack(POOL+4))

    def boundary(self, cpu, arm, target, lr):
        r0, r1, r2, r3 = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4)]
        if target == 0x90225F0C:
            self.task = peek(cpu, r0+8)-1, peek(cpu, r0)
            assert_equal(self.task, (0x900E62A4, GEN), "registered task")
            assert_equal((peek(cpu, r0+12), peek(cpu, r0+20), bytes(cpu.mem_read(r0+40, 8))),
                         (25, 2048, b"FTIMMSGG"), "task parameters")
        elif target == 0x90225F04:
            assert_equal((r0, r1), (TASK, 0), "task start")
        elif target == 0x90225FC8:
            assert_equal(bytes(cpu.mem_read(r0+12, 8)), b"FTIMMSGG", "flag name")
        elif target == 0x90025058:
            assert_equal(r0, 0x102FDB68, "debug manager")
        elif target == 0x90225F78:
            self.timer = peek(cpu, r0+8)-1, peek(cpu, r0)
            assert_equal(self.timer, (0x9028D362, TIMER+8), "registered alarm")
            assert_equal((peek(cpu, r0+4), bytes(cpu.mem_read(r0+12, 8))),
                         (0x80000041, b"DLYT"+bytes(4)), "alarm parameters")
            assert_equal(bytes(cpu.mem_read(TIMER+16, 20)), pack(SYS_PORT, 204, 0, 0, 1), "target")
        elif target == 0x90225EDC:
            self.delay = r1
            assert_equal((r0, r1), (ALARM, 10), "arm delay argument")
        elif target == 0x90225FD0:
            assert_equal((r0, r1), (FLAG, 1), "wake")
            self.wake = r1
        elif target == 0x90225FB8:
            assert_equal((r0, r1, r2), (FLAG, 1, 0), "wait")
            put(self.mem, r3, pack(self.wake))
        elif target in (0x90225F24, 0x90225F2C):
            assert_equal(r0, GEN+52, "generator lock")
        elif target in (0x90225DA0, 0x90225F1C):
            assert_equal((r0, r1), (GEN+52, 7), "restore generator lock")
        elif target == 0x90225FA0:
            assert_equal((r0, r1), (FLAG, 0), "clear event")
        elif target == 0x9022599C:
            assert_equal(r0, ALARM, "already armed")
            put(self.mem, r1, pack(0, 1, 10))
        else:
            super().boundary(cpu, arm, target, lr)

    def start(self):
        from unicorn import arm_const as arm
        self.walk(0x9002345A, (), ((0x90226040, 0x9002346A, 0),), stop=0x90023472)
        cpu, path = self.walk(0x90021094, (), CREATE)
        seen(path, 0x902850D4, 0x900233CC, 0x9002C998, 0x90163D00, 0x90163D6E, 0x9011BAD0)
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 1, "launch slot")
        assert_equal(bytes(cpu.mem_read(GEN+16, 12)), pack(GEN+84, GEN+88, 0x9153C500), "signal ports")
        assert_equal((peek(cpu, GEN+60), peek(cpu, GEN+40)), (POOL, 0), "empty generator")

    def system(self, msg, stops=()):
        if stops == SUSPEND:
            assert_equal(stops[-1][0], 0x903333C2, "old timer boundary")
            stops = stops[:-1]+ARM
        return super().system(msg, stops)

    def supplied(self, key):
        # Override the resume harness's host key with the actual timer message.
        from unicorn import arm_const as arm
        assert_equal(key, 204, "no other key supplied")
        before = len(self.posts)
        assert_equal((self.wake, self.mem.read(AP+632, 4, 0, "r")), (None, AP+364), "still suspended")
        entry, ctx = self.timer
        cpu, path = self.walk(entry, (ctx,), CALLBACK)
        seen(path, 0x9028D328, 0x90285102, 0x9002CA42, 0x9002CA1C, 0x9002C9BC, 0x900300BE,
             0x90164BE6, 0x90274842)
        assert_equal(bytes(cpu.mem_read(DATA, 12)), pack(SYS_PORT, 204, 0), "enqueued triple")
        assert_equal(bytes(cpu.mem_read(GEN+32, 12)), pack(BUF, BUF, 1), "one queue element")
        assert_equal((peek(cpu, POOL+48), cpu.mem_read(BUF+48, 1)[0], len(self.posts)),
                     (0, 2, before), "not yet forwarded")
        pc, obj = self.task
        cpu, path = self.walk(pc, (0, obj), WAIT+TAKE+FORWARD, stop=0x90225FB8)
        seen(path, 0x900E6298, 0x9028BA8C, 0x9002CA46, 0x9027487E, 0x9002CB20, 0x9002CAB8,
             0x9002CA5E, 0x90164C1E, 0x900385C0, 0x900302AC, 0x90030232, 0x9002CB02, 0x9027487E)
        assert_equal(bytes(cpu.mem_read(GEN+32, 12)), bytes(12), "task drained queue")
        assert_equal((peek(cpu, POOL+44), peek(cpu, POOL+48), cpu.mem_read(BUF+48, 1)[0]),
                     (BUF, 1, 0), "returned buffer")
        expected = pack(0x10010401, 0, 0, 0x10000004, key, 0, 0, 0)
        assert_equal(self.posts[before:], [(SYS_PORT, expected)], "timer post")
        raw = self.posts[-1][1]
        put(self.mem, C, raw)
        cpu, path = self.walk(0x903207B8, (C,))
        seen(path, 0x90320AFE, 0x90320B00)
        self.decoded = cpu.reg_read(arm.UC_ARM_REG_R0)
        assert_equal(self.decoded, key, "decoded timer key")
        return raw

    def controls(self):
        from unicorn import arm_const as arm
        # A separate instance with no callback: ignore 0, then force a wake on an empty queue.
        self.walk(0x9032916E, (), SUSPEND[4:-1]+ARM)
        assert_equal((self.posts, self.wake), ([], None), "arm alone does not post")
        _, inactive = self.walk(0x9002CB20, (GEN, 0))
        assert_equal(0x9002CAB8 in inactive, False, "no wake")
        # A repeated arm request with an already-active host reply cannot allocate again.
        cpu, path = self.walk(0x903333C2, (TIMER, 204, 10, 0x91499ACB),
                              ((0x9022599C, 0x90274A1E, 0),))
        seen(path, 0x90274A06, 0x90165CA0, 0x903333B8, 0x903333D6)
        status = cpu.reg_read(arm.UC_ARM_REG_R0)
        assert_equal(status, 0xF000000C, "active alarm refusal")
        # The task cannot forward a message from an empty queue.
        before = len(self.posts)
        _, path = self.walk(0x9002CB20, (GEN, 1), TAKE[:1]+((0x90225FA0, 0x90274870, 0),)+TAKE[1:])
        seen(path, 0x90164C1E, 0x9002CAA0, 0x90274860)
        assert_equal(len(self.posts), before, "empty wake posts")
        return h(status)


def verify(data):
    exact_image(data)
    for vt, name, slots in (
        (0x91519D1C, "CJFBSJafPlugin", {0: 0x90021094}),
        (0x91521430, "CSYSCOneShotTimer", {}),
        (0x9153C4D4, "CJAFFTimerMessageGenerator", {8: 0x9028BA8C, 16: 0x9002CA46, 20: 0x9002CB20}),
        (0x9153C500, "CJAFFTimerMessageGenerator", {0: 0x9002CA42}),
        (0x9153924C, "CJAFFConcreteFixedBufPool", {0: 0x900300BE}),
        (0x915241A0, "CJAFFSignalEvntPort", {0: 0x90274860, 4: 0x90274842}),
    ):
        rtti(data, vt, name, slots)
    assert_equal(thumb_branch(data, 0x903291B0), 0x903333C2, "suspend one-shot")
    assert_equal((u32(data, 0x9145EED4), u32(data, 0x9145EEDC)),
                 (0x10010401, 0x90320AFF), "timer decoder row")
    sample, info, ram = process(data, record_setup(data, "immediate"), "immediate", 0, 2)
    p = Timed(data, ram)
    p.start()  # Independent execution of the first plugin assumed successful in Launch.
    x = Launch(data)
    x.before_sysc()
    p.preinit(info)
    x.messages.append(p.posts[-1])
    x.after_sysc()
    key = x.release_key(0)
    main = rollout(p, sample, info, "preinit", x.messages[-1][1], RELEASE)
    seen(p.trace, 0x90021094, 0x900233CC, 0x9032C1C4, 0x9032C276, 0x9032916E, 0x90333354,
         0x903333C2, 0x90274934, 0x902749E6, 0x9028D362, 0x9002C9BC, 0x9002CB20, 0x9002CB02,
         0x902416A6, 0x90320AFE, 0x9032948E, 0x903284A8, 0x901FAE80)
    assert_equal((p.trace.count(0x9028D362), p.trace.count(0x9002CB02)), (1, 1), "one expiration")
    q = Timed(data, ram)
    q.start()
    duplicate = q.controls()
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False,
            "host_expirations": 1, "delay_argument": p.delay, "delay_unit": None,
            "callback": h(p.timer[0]), "signal": p.wake, "task": "FTIMMSGG",
            "posted_message": h(word(p.posts[-1][1], 0)), "timer_key": p.decoded,
            "active_refusal": duplicate, "no_callback_posts": len(q.posts),
            "jfbs_key": key, "system_and_ui": main}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
