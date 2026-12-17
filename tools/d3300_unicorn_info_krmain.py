#!/usr/bin/env python3
"""D3300 C1.02 B KRMAIN driver's modeled receive aperture to INFO."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import d3300_unicorn_info_kr_record as kr
from d3300_info_table_evidence import SHA256, assert_equal, h, read
from d3300_thumb_caption_probe import Memory, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_start_event import pack
from d3300_unicorn_info_resume import seen, reset_copy, RET
from d3300_unicorn_info_rx import RX_POST, K_RING, G, DRIVER, FRAMES, supplement
from d3300_unicorn_info_sysc import Bind, drive

IO, KRG, HEAD = 0xA3100000, 0x10121D1C, 0x1031BF6C
CALLBACK, IRQ_ADDR = 0x1012529C, 0x101252E8
TASK, FLAG, MUTEX = 0x510, 0x511, 0x512
TAIL = 0x1000386C
ARM_CODE = ((0x1003B5B4, 0x1003BD88), (0x1003A778, 0x1003A878))
DRIVER_CODE = ((0x90160EEA, 0x90160FA0), (0x90161104, 0x90161774), (0x90161774, 0x9016185A),
               (0x901619D6, 0x90161A22), (0x90161C86, 0x90161CBC), (0x902259AC, 0x902259B4),
               (0x90225CCC, 0x90225CDC), (0x90225D18, 0x90225D20),
               (0x90226010, 0x90226018), (0x90274B6C, 0x90274BBA))
WINS = DRIVER_CODE + ARM_CODE


def copy_ram(mem, data, pc, base, n, mode):
    src = reset_copy(data, pc, base, n)
    mem.map(base, read(data, src, n), mode)


def driver_mem(data):
    m = Memory()
    for lo, hi in DRIVER_CODE:
        m.map(lo, read(data, lo, hi-lo), "rx")
    for lo, hi in ARM_CODE:
        copy_ram(m, data, 0x903531E0 if lo == 0x1003B5B4 else 0x903531D4, lo, hi-lo, "rx")
    for lo, n in ((0x90161B94, 52), (0x91282079, 8)):
        m.map(lo, read(data, lo, n), "r")
    copy_ram(m, data, 0x903531F8, KRG, 56, "rw")
    copy_ram(m, data, 0x903531F8, CALLBACK, 108, "rw")
    m.map(0x20001000, bytes(4096), "rw")
    m.map(0x20003000, bytes(4096), "rw")
    m.map(IO, bytes(0x600), "rw")
    m.map(0xA3008C00, bytes(4), "rw")
    assert_equal(HEAD+596*30, DRIVER, "driver ring extent")
    m.map(HEAD, b"\xa5"*(596*30), "rw")
    return m


class Driver:
    def __init__(self, data):
        self.mem = driver_mem(data)
        self.path, self.events, self.pin_flags = [], [], []
        self.windows = WINS

    def step(self, pc, regs, stop, *, thumb=True):
        cpu, arm, path = run_cpu(self.mem, regs, pc, stop, self.windows, thumb=thumb, limit=6000)
        self.path.extend(path)
        for region in self.mem.regions:
            if "w" in region.mode:
                region.data[:] = cpu.mem_read(region.base, len(region.data))
        return [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(15)]

    def start(self):
        regs = self.step(0x90161760, registers(), 0x90225F0C)
        self.entry = self.mem.read(regs[0]+8, 4, 0)-1
        assert_equal(self.entry, 0x901616DE, "KRMAIN entry")
        assert_equal(self.mem.read(regs[0]+40, 8, 0), int.from_bytes(b"KRMAIN  ", "little"), "task name")
        assert_equal(regs[14], 0x901617E3, "task creation")
        regs[:4] = [TASK, 0, 0, 0]
        regs = self.step(0x901617E2, regs, 0x90225FC8)
        assert_equal(regs[14], 0x90161803, "flag creation")
        regs[:4] = [FLAG, 0, 0, 0]
        regs = self.step(0x90161802, regs, 0x90027BC4)
        assert_equal((self.get(KRG+20), self.get(KRG+24)), (HEAD, HEAD), "KR task ring")
        for j in range(30):
            assert_equal(self.get(HEAD+596*j+588), HEAD+596*((j+1)%30), "KR next")
        irq = self.step(0x90161856, regs, 0x1003A0C0)
        assert_equal((irq[0], irq[1]), (174, IRQ_ADDR-4), "IRQ registration")
        assert_equal(self.get(IRQ_ADDR), 0x1003B728, "IRQ174 pointer")
        # Separate continuation: model GPIO setup and task creation returns.
        pc = 0x901619D6
        for target, lr, result in ((0x90274384, 0x901619E0, 0), (0x9027446E, 0x901619E8, 0),
                                   (0x9027442A, 0x901619F2, 0), (0x90225FE0, 0x901619FC, MUTEX),
                                   (0x90225F78, 0x90161A14, 0x513), (0x90225F04, 0x90161A22, 0)):
            regs = self.step(pc, regs, target)
            assert_equal(regs[14], lr+1, "driver setup return")
            if target == 0x90274384:
                assert_equal(regs[:3], [13, 7, 0x90160EEB], "pin registration")
                self.pin_callback = regs[2]-1
            if target == 0x90225F04:
                assert_equal(regs[:2], [TASK, 0], "KRMAIN start")
            regs[:4] = [result, 0, 0, 0]
            pc = lr
        assert_equal((self.get(KRG+8), self.get(KRG+16)), (FLAG, MUTEX), "kernel handles")

    def pin(self, level):
        regs = registers()
        regs[13] = 0x20003F00
        regs = self.step(self.pin_callback, regs, 0x902742C2)
        assert_equal(regs[:2], [13, 7], "pin read")
        self.mem.write(regs[2], 1, level, 0)
        regs[:4] = [0]*4
        pc = 0x90160EFC
        steps = [(0x9002EC32, 0x90160F6A, (FLAG, 2)), (0x90225F2C, 0x90160F84, (KRG+52,)),
                 (0x90225F1C, 0x90160F94, (KRG+52,)), (0x9027429E, 0x90160F9E, (20, 1, 0))] if level else [
                     (0x9002EC32, 0x90160F0E, (FLAG, 8))]
        steps.append((0x9002EC32, 0x90160F60, (FLAG, 64)))
        for target, lr, args in steps:
            regs = self.step(pc, regs, target)
            assert_equal((tuple(regs[:len(args)]), regs[14]), (args, lr+1), "pin callback")
            if target == 0x9002EC32:
                self.pin_flags.append(regs[1])
            regs[:4] = [0]*4
            pc = lr
        self.step(pc, regs, RET)

    def get(self, ptr):
        return self.mem.read(ptr, 4, 0)

    def interrupt(self, data, compare=0):
        desc = self.get(CALLBACK+8)
        assert_equal((self.get(CALLBACK), self.get(desc+16), self.get(IO+32)), (0x90161105, len(data), 16), "IRQ data")
        self.mem.write(IO+44, 4, 16, 0)
        self.mem.write(IO+76, 4, compare, 0)
        for i, b in enumerate(data):
            self.mem.write(IO+512+4*i, 4, 0xA5000000+b, 0)
        self.mem.write(IO+512+4*len(data), 4, 0, 0)
        regs = registers()
        regs[13] = 0x20003F00
        regs = self.step(self.get(IRQ_ADDR), regs, 0x9002EC32, thumb=False)
        assert_equal((regs[0], regs[1], regs[14]), (FLAG, 4, 0x90161111), "IRQ notify")
        regs[:4] = [0, 0, 0, 0]
        regs = self.step(0x90161110, regs, TAIL)
        assert_equal(regs[0], 174, "IRQ return")
        assert_equal(self.mem.read(self.get(desc+8), len(data), 0), int.from_bytes(data, "little"), "IRQ copy")
        self.events.append(len(data))
        self.mem.write(IO+44, 4, 0, 0)

    def arm_header(self):
        self.step(0x90161128, registers(self.get(KRG+24)), RET)
        return self.get(CALLBACK+8)

    def exchange(self, kind, *, compare=0):
        raw = FRAMES[kind]
        at = self.get(KRG+20)
        assert_equal(self.get(KRG+24), at, "ring synchronization")
        if not self.events:
            self.arm_header()
            self.pc, self.regs = self.entry, registers()
        assert_equal((self.get(CALLBACK+8), self.get(at+536)), (at+520, 2), "header descriptor")
        pc, regs = self.pc, self.regs
        checks = (
            (0x9002EC66, 0x901616FA, (FLAG, 35, 33)),
            (0x90225FD8, 0x9016123A, (MUTEX, 0xFFFFFFFF)),
            (0x9002EC66, 0x901612FE, (FLAG, 20, 17)),
            (0x902742C2, 0x9016130A, (13, 7)),
            (0x9027429E, 0x90161322, (20, 1, 1)),
            (0x9027429E, 0x9016149C, (20, 1, 0)),
            (0x902742C2, 0x901614C8, (13, 7)),
            (0x9002EC66, 0x901614E0, (FLAG, 20, 17)),
            (0x902742C2, 0x901614EC, (13, 7)),
            (0x9027429E, 0x90161502, (20, 1, 1)),
            (0x9027429E, 0x90161562, (20, 1, 0)),
            (0x9002EC66, 0x9016157A, (FLAG, 20, 17)),
            (0x902742C2, 0x90161586, (13, 7)),
        )
        for target, lr, args in checks:
            regs = self.step(pc, regs, target)
            assert_equal((tuple(regs[:len(args)]), regs[14]), (args, lr+1), "driver boundary")
            if target == 0x9002EC66:
                if lr == 0x901616FA:
                    self.pin(1)
                    self.mem.write(regs[3], 4, self.pin_flags[-2], 0)
                else:
                    chunk = {0x901612FE: bytes([kind, len(raw)]), 0x901614E0: raw,
                             0x9016157A: bytes([kind])}[lr]
                    self.interrupt(chunk, compare if lr == 0x901614E0 else 0)
                    self.mem.write(regs[3], 4, 4, 0)
            elif target == 0x902742C2:
                self.mem.write(regs[2], 1, 1, 0)
            regs[:4] = [0, 0, 0, 0]
            pc = lr
        regs = self.step(pc, regs, 0x90161186)
        self.regs, self.pc = regs, 0x90161186
        return [self.mem.read(at+n, 1, 0) for n in (258, 259, 260, 516)]

    def complete(self, p, kind, *, compare=0):
        from unicorn import arm_const as arm
        at = self.get(KRG+20)
        rx_ptr = p.mem.read(G, 4, 0)
        before = len(p.rx_posts)
        if not self.events:
            for region in self.mem.regions:
                if region.base in (HEAD, KRG):
                    p.mem.map(region.base, bytes(region.data), "rw")
                    p.mem.regions[-1].data = region.data  # same ring and context, not a second copy
            supplement(p.mem, 0x90161186, read(p.data, 0x90161186, 0x76), "rx")
            supplement(p.mem, 0x901612CC, read(p.data, 0x901612CC, 0x20), "r")
            p.windows += ((0x90161186, 0x901611FC),)
        got = self.exchange(kind, compare=compare)
        assert_equal(got, [255 if compare else kind, len(FRAMES[kind]), FRAMES[kind][0], kind], "rx header")
        stack = next(s for s in self.mem.regions if s.base == 0x20001000)
        kr.put(p.mem, stack.base, bytes(stack.data))
        stops = () if compare else ((RX_POST, 0x90168B6A, 0),)
        cpu, path = p.continue_frame(self.pc, self.regs, stops, stop=0x901611E8)
        if compare:
            seen(path, 0x901611AE, 0x901611B0, 0x901611CA)
            assert_equal((0x901611C8 in path, len(p.rx_posts), kr.peek(cpu, G)), (False, before, rx_ptr), "skip")
        else:
            seen(path, 0x901611C8, 0x9017A89C, 0x900FBB94, 0x9013B786, 0x9017A8F2, 0x9013B7A4, 0x901611CA)
            assert_equal((kr.peek(cpu, G), kr.peek(cpu, rx_ptr+4), cpu.mem_read(rx_ptr+8, 1)[0]),
                         (kr.peek(cpu, rx_ptr), 1, kind), "queued in KRCC")
            assert_equal(p.rx_posts[before:], [(K_RING, 1)], "worker wake")
        assert_equal((self.get(KRG+20), self.get(KRG+24)), (self.get(at+588),)*2, "both cursors")
        stack.data[:] = cpu.mem_read(stack.base, len(stack.data))
        regs = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(15)]
        pc = 0x901611E8
        for target, lr, args in ((0x9002EC22, 0x901611F2, (MUTEX,)),
                                 (0x9002EC7C, 0x9016120A, (FLAG, 64)),
                                 (0x9027429E, 0x90161214, (20, 1, 1)),
                                 (0x9002EC66, 0x90161224, (FLAG, 64, 32))):
            regs = self.step(pc, regs, target)
            assert_equal((tuple(regs[:len(args)]), regs[14]), (args, lr+1), "tail boundary")
            if lr == 0x90161224:
                self.pin(0)
                self.mem.write(regs[3], 4, self.pin_flags[-1], 0)
            regs[:4] = [0]*4
            pc = lr
        self.pc = 0x901616EA
        self.regs = self.step(pc, regs, self.pc)


class Wire(Bind):
    def __init__(self, data):
        super().__init__(data)
        self.driver = Driver(data)

    def receive(self, kind):
        if not self.driver.events:
            self.driver.start()
            assert_equal(kind, 45, "control pairs")
            self.driver.complete(self, kind, compare=1)
            assert_equal((self.handled, self.mem.read(kr.CNT, 4, 0)), ([], 0), "no InfoDispData yet")
        self.driver.complete(self, kind)


def verify(data):
    exact_image(data)
    p = Wire(data)
    result = drive(p)
    d = p.driver
    assert_equal(d.events, [2, 50, 1, 2, 50, 1, 2, 4, 1, 2, 15, 1, 2, 18, 1], "transfer sizes")
    assert_equal(d.pin_flags, [2, 64, 8, 64]*5, "pin flags")
    assert_equal([d.path.count(pc) for pc in (0x901616DE, 0x9016170A, 0x1003B728, 0x1003B75C,
                                            0x90161104, 0x90161514, 0x90161128)],
                 [1, 5, 15, 152, 15, 1, 6], "one task, five exchanges and one more header")
    assert_equal([p.trace.count(pc) for pc in (0x90161186, 0x901611C8, 0x9017A89C)],
                 [5, 4, 4], "driver dispatcher calls and KRCC callbacks")
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False, "external_link": False,
            "pin_handler": h(d.pin_callback), "irq_handler": h(d.get(IRQ_ADDR)),
            "task": h(d.entry), "driver_slots": 30, "channel": 0,
            "pin_flags_per_exchange": d.pin_flags[:4], "transfer_sizes": d.events,
            "irq_calls": d.path.count(0x1003B728), "rx_byte_writes": d.path.count(0x1003B75C),
            "discarded": d.path.count(0x90161514), "callback_calls": p.trace.count(0x901611C8),
            "driver_steps": len(d.path), "driver_sha256_le32": hashlib.sha256(pack(*d.path)).hexdigest(),
            **{k: result[k] for k in ("rx_order", "jfbs_key", "controller_modes", "foreground_stop",
                                      "steps", "pc_sha256_le32")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
