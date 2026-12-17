#!/usr/bin/env python3
"""D3300 B: controlled late arrival of PowerInfo, RiscControl or InfoDispData."""
from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path

from d3300_info_table_evidence import SHA256, assert_equal, h
from d3300_thumb_caption_probe import exact_image
import d3300_unicorn_info_kr_record as kr
from d3300_unicorn_info_jfbs import Launch, JF_PORT, SYS_PORT
from d3300_unicorn_info_lcd_dispatch import OK, RET
from d3300_unicorn_info_preinit import PIPE, KR_CTRL, KR_PORT
from d3300_unicorn_info_resume import AP, LOCK, finish_rollout, rollout, seen
from d3300_unicorn_info_rx import RX_WAIT, K_WAKE, K_RING, INFO
from d3300_unicorn_info_start_event import pack, word
from d3300_unicorn_info_sysc import ACTIVATE, AFTER_RISC, Bind, WMA_NOTICE, RISC_NOTICE

POWER = pack(0x20061A00, 3, 0, 0x6000001A, 0x201)+bytes(12)
RISC = pack(0x20061A00, 0, 0, 0x6000001A, 0x103)+bytes(12)
EXPECTED = {3: POWER, 24: RISC, 45: kr.MESSAGE}


class Late(Bind):
    pending = None

    def walk(self, pc, args, stops=(), stop=RET):
        cpu, path = super().walk(pc, args, stops, stop)
        if pc == 0x902415C4 and stop == RX_WAIT:
            # Keep this task's CPU only; it must not overwrite subsequent KR worker writes.
            self.pending = cpu
        return cpu, path

    def resume_after_signal(self):
        from unicorn import arm_const as arm
        cpu, self.pending = self.pending, None
        assert_equal(cpu is not None, True, "no waiting SYSC")
        # This verifies the original request arguments against the new signal log.
        self.boundary(cpu, arm, RX_WAIT, 0x90168B3E)
        regs = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(15)]
        assert_equal(regs[14], 0x90168B3F, "saved wait LR")
        kr.put(self.mem, 0x20001000, bytes(cpu.mem_read(0x20001000, 4096)))
        regs[:4] = [0]*4  # model a successful OS return, as in the already-signalled run
        stops = ((0x90225F80, 0x90168B16, 0), (0x902414C2, 0x902415DA, OK),
                 (0x902414D6, 0x902415DE, OK))
        cpu, path = self.continue_frame(regs[14]-1, regs, stops, stop=0x902415E8)
        seen(path, 0x90168B48, 0x900FA93A, 0x90168B04, 0x902415D6, 0x902415DE)
        self.service = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(15)]
        assert_equal((self.waits, kr.peek(cpu, KR_CTRL+172)), ([K_WAKE], 0), "resumed wait")
        self.register()

    def delayed(self, kind):
        assert_equal(self.mem.read(PIPE, 4, 0), SYS_PORT, "bound port")
        before = len(self.posts)
        self.receive(kind)
        assert_equal((self.rx_posts[-1], len(self.posts)), ((K_RING, 1), before), "queued, not handled")
        start = len(self.trace)
        self.consume()
        path = self.trace[start:]
        seen(path, {3: 0x9019ED6C, 24: 0x9019F204, 45: 0x9029C0A2}[kind],
             0x9029C146, 0x9017AB10, 0x9017AB40)
        assert_equal((path.count(0x9029BE74), self.posts[before:]),
                     (0, [(SYS_PORT, EXPECTED[kind])]), "direct post")
        return self.posts[-1][1]

    def mark(self, label):
        self.checkpoints.append({
            "state": label, "rx": list(self.handled), "flags": self.flags[-1],
            "latch": self.mem.read(AP+944, 4, 0), "44": self.mem.read(kr.RAM+60, 4, 0),
            "wakes": self.rx_posts.count((K_WAKE, 1)), "timer_forwards": self.trace.count(0x9002CAB8),
            "ui_starts": sum(word(m, 0) == 0x20101 for m in self.wire),
            "steps": len(self.trace),
        })

    def release(self, jf):
        self.finish_preinit()
        jf.messages.append(self.posts[-1])
        jf.after_sysc()
        assert_equal(jf.release_key(0), 0x54, "JFBS release")
        self.mark("release")
        return jf.messages[-1][1]

    def summary(self, present=True):
        value = self.mem.read(kr.RAM+60, 4, 0)
        assert_equal(value, int(present), "decoded property 44")
        return {"field": INFO[0] if present else None, "44": value}


def exercise(p, jf, omitted):
    p.checkpoints = []
    # Preserve callback order among the three initial records. Only one is held back.
    p.order = tuple(i for i in (45, 24, 3, 17) if i != omitted)
    first, second = p.producers(kr.MESSAGE if omitted != 45 else None)
    if omitted == 3:
        # The first two messages are already on the port, but SYSC is not processing them.
        p.mark("KRCCWKUP")
        late = p.delayed(3)
        p.resume_after_signal()
        p.process_risc(first)
        p.check("101100")
        p.process_info(second)
        p.check("101100")
        p.process_power(late)
        p.check("101101")
        p.process_notices(*p.messages(SYS_PORT)[3:])
        info = second
    elif omitted == 24:
        p.register()
        p.process_power(first)
        p.check("000001")
        p.process_info(second)
        wma = p.messages(SYS_PORT)[-1]
        assert_equal(wma, WMA_NOTICE, "first notice")
        p.system(wma, LOCK)
        p.check("000001")
        assert_equal((p.messages(KR_PORT), p.messages(JF_PORT), p.wire), ([], [], []), "no completion")
        p.mark("PreInit")
        p.process_risc(p.delayed(24))
        p.check("101101")
        notice = p.messages(SYS_PORT)[-1]
        assert_equal(notice, RISC_NOTICE, "second notice")
        _, path = p.system(notice, AFTER_RISC)
        seen(path, 0x9032C116, 0x9032C120)
        p.check("111101")
        info = second
    elif omitted == 45:
        p.register()
        p.process_risc(first)
        p.check("101100")
        p.process_power(second)
        p.check("101101")
        p.process_notices(*p.messages(SYS_PORT)[2:])
        info = None
    else:
        raise ValueError("unsupported record")
    release = p.release(jf)
    if omitted == 45:
        before = rollout(p, p.summary(False), None, "missing", release, ACTIVATE)
        assert_equal((before["controller_modes"], before["foreground_stop"], p.mem.read(kr.CNT, 4, 0)),
                     ([9], None, 0), "mode 9 only; no InfoDispData")
        p.mark("Suspend after timer")
        assert_equal((p.trace.count(0x9002CAB8), p.trace.count(0x903284A6)), (1, 1), "one timer miss")
        info = p.delayed(45)
        assert_equal((p.mem.read(kr.CNT, 4, 0), p.mem.read(AP+944, 4, 0)), (1, 0),
                     "record handled; system not notified yet")
        p.mark("record queued")
        out = finish_rollout(p, p.summary(), info, "late", list(before["controller_modes"]),
                             [word(m, 0) for m in p.wire])
    else:
        out = rollout(p, p.summary(), info, "preinit", release, ACTIVATE)
    p.mark("foreground gate")
    assert_equal((out["controller_modes"], out["foreground_stop"], p.trace.count(0x9002CAB8)),
                 ([9, 1], "0x901FAE8E", 1), "one expiration and normal gate")
    assert_equal((p.trace.count(0x9029C146), p.trace.count(0x90320026)), (1, 1), "one direct and one WMA")
    return {"delayed": omitted, "post_order": [word(m, 4) if word(m, 0) == 0x20061A00 else h(word(m, 0))
                                               for m in p.messages(SYS_PORT)],
            "checkpoints": p.checkpoints,
            **{k: out[k] for k in ("controller_modes", "foreground_stop", "steps", "pc_sha256_le32")}}


def verify(data):
    exact_image(data)
    p = Late(data)
    p.start()
    p.init_switches()
    p.boot_rx()
    p.boot_opno()
    p.prepare()
    jf = Launch(data)
    jf.before_sysc()
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False,
            "cases": [exercise(deepcopy(p), deepcopy(jf), missing) for missing in (3, 24, 45)]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
