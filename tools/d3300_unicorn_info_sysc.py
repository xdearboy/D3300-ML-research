#!/usr/bin/env python3
"""D3300 B: post-wake SYSC manager initialization, not physical boot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from d3300_info_boot_path import rtti, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_dlyt import SUSPEND, ARM
import d3300_unicorn_info_kr_record as kr
from d3300_unicorn_info_kr_record import RAM, peek
from d3300_unicorn_info_jfbs import Launch, SYS_PORT
from d3300_unicorn_info_lcd_dispatch import OK, RET
from d3300_unicorn_info_preinit import SYS, RELEASE, MANAGER, QUEUE, INTERNAL, NOTICE, FIRST, FINISH
from d3300_unicorn_info_resume import AP, LOCK, rollout, seen
from d3300_unicorn_info_rx import Reception, supplement, INFO
from d3300_unicorn_info_start_event import pack, word, returned

LIVE, DEVICE, MODE, ERROR = 0x103DBDA4, 0x103DC864, 0x103DC9A4, 0x103DCA74
WMA, CHANGE, STMA = DEVICE+228, 0x10126680, 0x103C30AC
VALID, VALUES, TABLE = 0x103FBE54, 0x103FBE78, 0x9145FEF0
# Host-side expectations only: these addresses are never written into the manager arrays.
SUBSCRIBERS = (
    (SYS, (DEVICE+48, AP+60)),
    (LIVE, (DEVICE+56, MODE+44, AP+44)),
    (AP, (DEVICE+40, MODE+40, LIVE+32)),
    (DEVICE, (ERROR+36, MODE+36, LIVE+40, AP+52)),
    (MODE, (LIVE+36, AP+56)),
    (ERROR, (DEVICE+44, LIVE+44, AP+48)),
)
ENTRY = (
    (0x9004D748, 0x9004D78C), (0x900ECE8A, 0x900ECEB6), (0x90241478, 0x9024147C),
    (0x9024151E, 0x90241522), (0x90241542, 0x90241546), (0x902415A0, 0x902415C4),
    (0x90274B08, 0x90274B6C), (0x9031FBF2, 0x9031FCA0), (0x9031FCEE, 0x9031FCF2),
    (0x90321F64, 0x90321FC2), (0x90322032, 0x90322036), (0x90322B40, 0x90322B68),
    (0x90322C0C, 0x90322C14), (0x90322DF4, 0x90322DFC), (0x9032315C, 0x9032318E),
    (0x90323232, 0x9032327E), (0x903232CA, 0x903232CE), (0x9032385E, 0x90323872),
    (0x903239F4, 0x90323A08), (0x903243C8, 0x903243E2), (0x903249E4, 0x90324A1A),
    (0x90324F2C, 0x90324F8A), (0x903253CC, 0x90325414), (0x903254B4, 0x903254B8),
    (0x9032575C, 0x90325766), (0x903257AE, 0x903257EA), (0x90325928, 0x903259AE),
    (0x90325BE4, 0x90325BE8), (0x9032614E, 0x90326168), (0x90326268, 0x9032626C),
    (0x903262CC, 0x90326304), (0x903264D6, 0x903264F2), (0x9032665C, 0x903266F0),
    (0x90326700, 0x90326702), (0x90326A1C, 0x90326A5A), (0x90326AE4, 0x90326B00),
    (0x90326D34, 0x90326FDC), (0x90326FE4, 0x90327004), (0x90329792, 0x90329798),
    (0x9032A29A, 0x9032A29C), (0x9032A33E, 0x9032A34C), (0x9032A5F8, 0x9032A600),
    (0x9032AC6E, 0x9032AC7C), (0x9032B18E, 0x9032B192), (0x9032B324, 0x9032B32C),
    (0x9032B6C8, 0x9032B6D8), (0x9032C2EE, 0x9032C2F2), (0x90352A58, 0x90352A5E),
    (0x90352A68, 0x90352A6C), (0x90352A92, 0x90352A96), (0x90352D7E, 0x90352D82),
)
RO = (
    (0x9004D800, 4), (0x900ECEB8, 12), (0x9031FECC, 4), (0x90321FF0, 4), (0x9032356C, 16),
    (0x903251D0, 4), (0x903255C0, 4), (0x90325824, 4), (0x90325C18, 4), (0x903262C8, 4),
    (0x90326B38, 8), (0x9145FA84, 72), (0x9145FEF0, 108), (0x91477AD0, 220), (0x9151B07C, 8),
)

SETUP = (((0x90166408, 0x902415F6, OK),)+LOCK+((0x901661C6, 0x9032EAC4, OK),)
         + LOCK+INTERNAL+LOCK+((0x90166408, 0x9032326A, OK),))
AFTER_RISC = (NOTICE[:2]+((0x90241454, 0x90322E34, OK),)+LOCK*2
              + ((0x9024144C, 0x9032762E, 0xF0062C00),)+LOCK)
# Extra property reads after installing the subscribers.
ACTIVATE = RELEASE[:1]+LOCK*5+RELEASE[10:]
WMA_NOTICE = pack(0x20030071, 0, 0, 0x30000000)+bytes(16)
RISC_NOTICE = pack(0x20030060, 0, 0, 0x30000000)+bytes(16)


class Bind(Reception):
    windows = Reception.windows+ENTRY

    def __init__(self, data):
        super().__init__(data)
        mem = self.mem
        for lo, hi in ENTRY:
            supplement(mem, lo, read(data, lo, hi-lo), "rx")
        for at, size in RO:
            supplement(mem, at, read(data, at, size), "r")
        mem.map(CHANGE, b"\xA5"*8, "rw")
        mem.map(VALID, b"\xA5"*72, "rw")
        self.walk(0x900ECEA0, (), stop=0x90225CFC)
        assert_equal(mem.read(CHANGE+4, 4, 0), 0, "unbound CJAPFChangeMode")
        self.group_calls = []
        self.service = None

    def boundary(self, cpu, arm, target, lr):
        if target == 0x90166408:
            observer = {0x902415F6: SYS+332, 0x9032326A: ERROR+44, 0x90326A52: DEVICE+60,
                        0x9032C598: AP+1732}[lr]
            assert_equal((cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R1)),
                         (MANAGER, observer), "external property-group request")
            self.group_calls.append(observer)
        elif target == 0x902414DA:
            assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), DEVICE+32, "external device callback")
        else:
            super().boundary(cpu, arm, target, lr)

    def walk(self, pc, args, stops=(), stop=RET):
        from unicorn import arm_const as arm
        cpu, path = super().walk(pc, args, stops, stop)
        if pc == 0x902415C4 and stop == 0x902415E8:
            # The parent already synchronized memory including the active stack.
            self.service = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(15)]
        return cpu, path

    def continue_frame(self, pc, regs, stops, stop=RET):
        """Run a suspended Thumb frame with a preserved host register/stack snapshot."""
        path = []
        for target, lr, result in stops:
            cpu, arm, trace = run_cpu(self.mem, regs, pc, target, self.windows, limit=8000)
            path.extend(trace)
            regs = returned(self.mem, cpu, arm, result, lr)
            self.boundary(cpu, arm, target, lr)
            pc = lr
        cpu, arm, trace = run_cpu(self.mem, regs, pc, stop, self.windows, limit=8000)
        path.extend(trace)
        returned(self.mem, cpu, arm, 0, RET, at_call=True)
        self.trace.extend(path)
        return cpu, path

    def register(self):
        assert_equal(self.service is not None, True, "must reach the service call after KRCCWKUP")
        for owner, _ in SUBSCRIBERS:
            assert_equal(tuple(self.mem.read(owner+i, 4, 0) for i in range(4, 32, 4)),
                         (0,)*7, "empty subscriber slots")
        assert_equal(self.mem.read(WMA+56, 1, 0), 0, "WMA state before activation")
        before = len(self.posts)
        # Resume at the exact BLX, not a fresh entry with guessed arguments.
        cpu, path = self.continue_frame(0x902415E8, self.service, SETUP)
        self.service = None
        seen(path, 0x9032614E, 0x900ECE8E, 0x90326160, 0x9031FBF2, 0x90326FFC, 0x90326DBE,
             0x90326F62, 0x9032EAEE, 0x90326FE6, 0x90320026, 0x902416E8, 0x90323232,
             0x90325928, 0x903253CC, 0x90321F64)
        assert_equal((path.count(0x903257AE), path.count(0x903257E6), path.count(0x9032315C)),
                     (17, 17, 43), "subscriber attempts, writes and error rows")
        for owner, pointers in SUBSCRIBERS:
            assert_equal(bytes(cpu.mem_read(owner+4, 28)), pack(*pointers)+bytes(28-4*len(pointers)),
                         "subscriber entries in order")
        assert_equal((peek(cpu, CHANGE+4), peek(cpu, WMA), cpu.mem_read(WMA+56, 1)[0], peek(cpu, WMA+60)),
                     (AP+32, 0x91523BB8, 1, 0x38D0), "binding and WMA transition")
        assert_equal(self.posts[before:], [(SYS_PORT, WMA_NOTICE)], "notice before dispatch")
        return path

    def system(self, msg, stops=()):
        if stops == SUSPEND:
            stops = stops[:-1]+ARM+LOCK
        if stops == FINISH:
            assert_equal(stops[-1][0], 0x9031FC68, "formerly external DeviceManager hook")
            stops = stops[:-1]+((0x902414DA, 0x9031FC7E, OK), (0x90166408, 0x90326A52, OK))+LOCK*9
        return super().system(msg, stops)

    def process_risc(self, msg):
        cpu, path = self.system(msg, FIRST+QUEUE)
        seen(path, 0x9032C1C4, 0x90322C66, 0x9031FE72, 0x90352A68, 0x90352A58, 0x9032575C,
             0x90322B64, 0x9031FD84, 0x9031FDA8)
        assert_equal((cpu.mem_read(SYS+288, 1)[0], peek(cpu, SYS+300), peek(cpu, SYS+304)),
                     (0, 0, 1), "primary selector")
        assert_equal(self.messages(SYS_PORT)[-1], RISC_NOTICE, "RiscControl posts the second notice")

    def process_power(self, msg):
        before = len(self.posts)
        _, path = self.system(msg, LOCK*2)
        seen(path, 0x9032C1F6, 0x9032C1FC, 0x90326F9E, 0x90326FFA)
        assert_equal((len(self.posts), path.count(0x90320026)), (before, 0), "no second WMA notice")

    def process_info(self, msg):
        cpu, path = self.system(msg)
        seen(path, 0x903327B4, 0x90332354)
        assert_equal((peek(cpu, AP+944), peek(cpu, AP+632)), (1, AP+64), "pre-release latch")

    def process_notices(self, wma, risc):
        assert_equal((wma, risc), (WMA_NOTICE, RISC_NOTICE), "actual post order")
        self.system(wma, LOCK)
        _, path = self.system(risc, AFTER_RISC)
        seen(path, 0x9032C116, 0x9032C120)
        self.check("111101")

    def finish_preinit(self):
        before = len(self.trace)
        super().finish_preinit()
        path = self.trace[before:]
        seen(path, 0x90323ABC, 0x9032C24E, 0x9031FC68, 0x9004D748, 0x90326A1C,
             0x9032665C, 0x90324F2C, 0x90274B08)
        assert_equal((path.count(0x90326A3C), path.count(0x90326AE4), path.count(0x903249E4)),
                     (9, 9, 6), "property reads, row lookups and mask updates")
        assert_equal((self.mem.read(STMA+1140, 4, 0), self.mem.read(DEVICE+316, 1, 0)),
                     (DEVICE+52, 0), "STMA subscriber slot")
        self.reads = []
        for i in range(9):
            row = TABLE+12*i
            key = u32(self.data, row)
            target = u32(self.data, row+8)
            assert_equal((u32(self.data, row+4), target, self.mem.read(VALID+4*i, 4, 0)),
                         (4, VALUES+4*i, 1), "property width, destination and enabled row")
            self.reads.append([key, self.mem.read(target, 4, 0)])
        assert_equal(tuple(v for _, v in self.reads), (1, 1, 0, 0, 0, 0, 0, 1, 0), "property results")

    def preinit(self, info):
        risc, power, early = self.producers(info)
        path = self.register()
        self.process_risc(risc)
        self.check("101100")
        self.process_power(power)
        self.check("101101")
        self.process_info(early)
        waiting = self.messages(SYS_PORT)[3:]
        self.process_notices(*waiting)
        self.finish_preinit()
        return path


def verify(data):
    exact_image(data)
    for table, name, slots in (
        (0x9151B07C, "CJAPFChangeMode", {0: 0x900ECE8E}),
        (0x9151D23C, "CSYSCSysManager", {20: 0x9032614E, 24: 0x90326160}),
        (0x9152B3BC, "CSYSCLiveViewManager", {20: 0x903253CC}),
        (0x9151CFA8, "CSYSCAppManager", {20: 0x90321F64}),
        (0x91523814, "CSYSCDeviceManager", {20: 0x9031FCEE}),
        (0x9151ED84, "CSYSCModeManager", {20: 0x90325928}),
        (0x915212D0, "CSYSCErrorManager", {20: 0x90323232}),
        (0x91523BB8, "CSYSCWMAController", {8: 0x9032738C}),
        (0x9152754C, "CSTMAProductService", {192: 0x9004D748}),
    ):
        rtti(data, table, name, slots)
    assert_equal(thumb_branch(data, 0x90326FE6), 0x90320026, "WMA post site")
    assert_equal((u32(data, 0x9145ED74), u32(data, 0x9145ED80)), (0x20030071, 0xA3), "notice key")
    return drive(Bind(data))


def drive(p):
    data = p.data
    p.start()
    p.init_switches()
    p.boot_rx()
    p.boot_opno()
    p.prepare()
    p.order = (45, 24, 3, 17)
    path = p.preinit(kr.MESSAGE)
    initial = p.messages(SYS_PORT)
    jf = Launch(data)
    jf.before_sysc()
    jf.messages.append(p.posts[-1])
    jf.after_sysc()
    key = jf.release_key(0)
    summary = {"field": INFO[0], "44": p.mem.read(RAM+60, 4, 0)}
    out = rollout(p, summary, initial[2], "preinit", jf.messages[-1][1], ACTIVATE)
    assert_equal((key, out["controller_modes"], out["foreground_stop"], p.trace.count(0x90320026)),
                 (0x54, [9, 1], "0x901FAE8E", 1), "single WMA notice and successful foreground")
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False,
            "rx_order": p.handled, "manager_steps": len(path), "subscriber_writes": path.count(0x903257E6),
            "subscribers_by_service": [len(s) for _, s in SUBSCRIBERS],
            "deferred_subtypes": [word(m, 4) for m in initial[:3]],
            "subsequent_sysc_posts": [h(word(m, 0)) for m in initial[3:]],
            "wma_post_pc": h(0x90326FE6), "wma_posts": p.trace.count(0x90320026),
            "flags": p.flags, "stma_first_slot": h(p.mem.read(STMA+1140, 4, 0)),
            "device_reads": p.reads, "property_group_boundaries": [h(x) for x in p.group_calls],
            "jfbs_key": key, **{k: out[k] for k in ("controller_modes", "foreground_stop", "steps",
                                                     "pc_sha256_le32")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
