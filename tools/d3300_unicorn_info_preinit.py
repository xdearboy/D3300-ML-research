#!/usr/bin/env python3
"""D3300 C1.02 B: deferred KR records through SYSC PreInit, not a reset trace."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from d3300_info_boot_path import rtti, tbb, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_info_lcd_dispatch import OK
from d3300_unicorn_info_start_event import C, pack, word
from d3300_unicorn_info_kr_record import setup as record_setup, process, put, peek
from d3300_unicorn_info_jfbs import Launch, SYS_PORT, JF_PORT, ALLOC, POST as ENQUEUE
from d3300_unicorn_info_resume import (
    Probe, WIN, SYS, AP, BUS, LOCK, POST, SEND, seen, rollout, reset_copy, MANAGER,
)

PRE, REPLY_BUF, KR_CTRL = SYS+36, 0x2000F000, 0x1038CEE0
RISC, POWER, PIPE, OPNO = 0x10491CC4, 0x10491158, KR_CTRL+2080, 0x1038DC54+16
PARSER = KR_CTRL+2760
KR_PORT = PARSER+36
EXTRA = (
    (0x900F4A3A, 0x900F4A40), (0x900FA8F0, 0x900FAA02), (0x900FBE02, 0x900FBE82),
    (0x9013BBD2, 0x9013BBDA), (0x9013BD14, 0x9013BD1C), (0x9013C63C, 0x9013C64C),
    (0x9013C6E8, 0x9013C70C), (0x9013C7F8, 0x9013C7FE), (0x9013C91A, 0x9013C91E),
    (0x9016A534, 0x9016A54E), (0x9016A5B6, 0x9016A5D0), (0x9017AB10, 0x9017AB4C),
    (0x9019EB28, 0x9019EB4C), (0x9019EB70, 0x9019EDF2), (0x9019F030, 0x9019F04C),
    (0x9019F05E, 0x9019F298), (0x90226068, 0x90226070), (0x90241346, 0x9024134E),
    (0x90241352, 0x90241356), (0x90241450, 0x90241454), (0x9024145C, 0x90241460),
    (0x9024146C, 0x90241474), (0x902415C4, 0x902415CA), (0x902416E8, 0x90241738),
    (0x9027466E, 0x9027467C), (0x9029BE18, 0x9029BE3A), (0x9029BE3C, 0x9029BF9C),
    (0x9029C0A2, 0x9029C0A8), (0x9029C132, 0x9029C164), (0x902AFFFC, 0x902B0002),
    (0x902B3088, 0x902B3092), (0x90352E22, 0x90352F14),
)
RDATA = (
    (0x900F4A58, 4), (0x900FAC20, 12), (0x900FC128, 12), (0x9013BEE8, 4),
    (0x9013BF4C, 4), (0x9013C920, 12), (0x9017AB58, 4), (0x9019EDF4, 16),
    (0x9019F298, 8), (0x90241804, 4), (0x9029C164, 12), (0x902B0008, 4),
    (0x902B3094, 4), (0x9144B5E8, 904),
)

INTERNAL = ((ALLOC, 0x90241700, OK), (ENQUEUE, 0x9024172C, OK))
QUEUE = ((ALLOC, 0x9017AB28, OK), (ENQUEUE, 0x9017AB42, OK))
FIRST = (((0x9024153E, 0x9032C174, OK), (0x9024153E, 0x9032CA78, OK)) + INTERNAL
         + ((0x90241458, 0x9032ECCC, OK), (0x90241480, 0x90322C9E, OK)))
PARSING = ((0x9017AA68, 0x900FBE36, OK),)+QUEUE+((0x9013C24E, 0x900FBE70, OK),)
GET = ((0x90111440, 0x90323E14, OK),)
POWER_STOPS = LOCK + ((0x901661C6, 0x9032EAC4, OK),) + LOCK + INTERNAL + LOCK + GET*2 + LOCK
NOTICE = (
    ((0x9024142C, 0x9032C126, OK), (0x90241430, 0x9032C134, OK))
    + ((0x90111440, 0x90323DC2, OK),)*4 + GET*2 + LOCK + GET*2 + LOCK + GET
    + (GET+((0x90241454, 0x90322E34, OK),))*3
    + (GET+((0x901661C6, 0x90322F6A, OK),))*3
    + GET + ((0x90241454, 0x9032F0C8, OK),) + LOCK + GET + ((0x90111440, 0x90323E86, OK),)*2
    + LOCK + ((0x9024144C, 0x9032762E, 0xF0062C00), (0x90111440, 0x90327B54, OK))
    + LOCK + ((0x90111440, 0x90327B9A, OK),)
)
FINISH = LOCK*3 + ((0x90166310, 0x9032C05E, OK), (ALLOC, 0x90323AB0, OK),
                   (ENQUEUE, 0x90323ADE, OK), (0x9024177A, 0x9032C094, OK),
                   (0x9031FC68, 0x9032C266, OK))
RELEASE = (POST + LOCK + GET + LOCK*3 + ((0x90166408, 0x9032C598, OK),)
           + LOCK + ((0x900F01FC, 0x900F03C6, 0x2000A000),) + SEND)


class Preinit(Probe):
    windows = WIN+EXTRA
    expected_writes = (1323, 1307, 1494, 1569, 1479)
    power_opno = ((0x90151EB6, 0x9019ECF4, OK), (0x90151EB6, 0x9019ED22, OK))

    def __init__(self, data, ram, *, card=1, parser_state=0):
        super().__init__(data, ram, 1, 0, seed_release=False, system_port=SYS_PORT, jf_port=JF_PORT)
        self.card = card
        self.posts, self.queries, self.writes, self.flags = [], [], [], []
        mem = self.mem
        for lo, hi in EXTRA:
            mem.map(lo, read(data, lo, hi-lo), "rx")
        for addr, size in RDATA:
            mem.map(addr, read(data, addr, size), "r")
        for addr, length, mode in ((0x10138BBC, 8, "r"), (0x10138B84, 8, "r"),
                                   (0x1013F240, 8, "rw"), (0x1013F3D8, 4, "rw")):
            src = reset_copy(data, 0x903531F8, addr, length)
            mem.map(addr, read(data, src, length), mode)
        for addr, val in ((JF_PORT, 0x91524164), (SYS_PORT, 0x91524164), (SYS_PORT+16, 1),
                          (0x10128734, KR_CTRL), (KR_CTRL, 0x9151B19C), (KR_CTRL+108, 0x9151B380),
                          (PARSER, 0x91521B18), (PARSER+64, KR_CTRL+108), (KR_PORT, 0x91524164),
                          (KR_CTRL+3084, parser_state), (KR_CTRL+3088, KR_PORT), (OPNO, 0x91524B78)):
            mem.map(addr, pack(val), "r")
        mem.map(REPLY_BUF-8, bytes(40), "rw")
        mem.map(0x104B92D4, bytes(12), "rw")
        for obj, n in ((RISC, 64), (POWER, 128), (PIPE, 680)):
            mem.map(obj, b"\xA5"*n, "rw")
        self.check("000000")

    def check(self, expected):
        read32 = lambda addr: self.mem.read(addr, 4, 0, "r")
        flags = "".join(str(read32(PRE+i)) for i in range(36, 60, 4))
        state = SYS+108 if expected == "111111" else PRE
        assert_equal((flags, read32(SYS+280)), (expected, state), "flags and state")
        self.flags.append(flags)

    def boundary(self, cpu, arm, target, lr):
        r0, r1, r2, r3 = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4)]
        if target == 0x90111440 and self.flags[-1] != "111111":
            assert_equal(r0, 0x103C5978, "OPNO reader")
            self.queries.append(r1)
            put(self.mem, r2, bytes(12))
        elif target == 0x9016620E:
            assert_equal((r0, r1, peek(cpu, r1)), (MANAGER, POWER+80, 0x9151F768), "power group")
            assert_equal(bytes(cpu.mem_read(0x104B92D4, 12)), bytes(12), "power outputs")
        elif target == 0x90151EB6:
            prop = {0x9019ECF4: 53, 0x9019ED22: 57}[lr]
            assert_equal((r0, peek(cpu, r1) & 0xFFFF, peek(cpu, r1+4)), (OPNO, prop, 0), "switch set")
        elif target == 0x90241458:
            assert_equal(r0, 56, "card query")
            put(self.mem, r2, bytes(1))
        elif target == 0x90241480:
            assert_equal((r0, r1, r2), (0, 0, 0), "card arguments")
            put(self.mem, r3, pack(self.card))
        elif target == 0x9024153E:
            assert_equal(peek(cpu, r1), 0, "suppressed write")
            self.writes.append(r0)
        elif target == 0x901661C6 and lr == 0x90322F6A:
            assert_equal((r0, peek(cpu, r2)), (MANAGER, 0), "suppressed write")
            self.writes.append(r1)
        elif target == 0x90166310:
            assert_equal((r0, r1, r2), (MANAGER, 1303, 1), "property operation")
        elif target == 0x9017AA68:
            assert_equal((r0, r1, bytes(cpu.mem_read(r2, 12)), r3),
                         (KR_CTRL+4, 18, pack(10, 0, 0), 0), "parser operation")
        elif target == 0x9013C24E:
            assert_equal((r0, r1), (PARSER, 2), "parser priority")
        elif target == 0x9024177A:
            assert_equal((r0, r1), (BUS, 45), "SYSC priority")
        elif target == ALLOC:
            assert_equal(peek(cpu, r1), 0, "empty pointer")
            put(self.mem, REPLY_BUF-8, bytes(40))
            put(self.mem, r1, pack(REPLY_BUF))
        elif target == ENQUEUE:
            assert_equal((r1, peek(cpu, r1-8)), (REPLY_BUF, int(lr == 0x9024172C)), "port header")
            self.posts.append((r0, bytes(cpu.mem_read(r1, 32))))
        else:
            super().boundary(cpu, arm, target, lr)

    def messages(self, dest):
        return [m for port, m in self.posts if port == dest]

    def producers(self, info):
        from unicorn import arm_const as arm
        self.walk(0x9013BBD2, (), stop=0x9013BBDA)
        self.walk(0x9013BD14, (), stop=0x9013BD1C)
        self.walk(0x9019F05E, (RISC,))
        self.walk(0x9019EB70, (POWER,))
        self.walk(0x9029BE18, (PIPE,))
        # Replay the selector input from the separate 50-byte decoder, not its full state.
        put(self.mem, C, info[16:])
        self.walk(0x9029BF20, (PIPE, 14, C))
        put(self.mem, RISC+60, pack(PIPE))
        put(self.mem, POWER+116, pack(PIPE, MANAGER, OPNO))
        put(self.mem, C, bytes(16))
        for entry, obj, tag, size, handler, calls in (
            (0x9019F102, RISC, 24, 4, 0x9019F118, ()),
            (0x9019EC1C, POWER, 3, 15, 0x9019EC32, ((0x9016620E, 0x9019ECC0, OK),)+self.power_opno),
        ):
            cpu, _ = self.walk(entry, (obj, C))
            assert_equal(bytes(cpu.mem_read(obj+4, 2)), bytes([tag, size]), "record type and width")
            assert_equal(bytes(cpu.mem_read(obj+8, size)), bytes(size), "zero test record")
            cpu, path = self.walk(handler, (obj,), calls)
            seen(path, 0x9019F204 if obj == RISC else 0x9019ED6C, 0x9029BF20, 0x9029BE74)
            assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), OK, "handler status")
        assert_equal((peek(cpu, PIPE), peek(cpu, PIPE+24), peek(cpu, PIPE+36), peek(cpu, PIPE+80)),
                     (0, PIPE+104, PIPE+200, PIPE+488), "unbound buffer")
        assert_equal(self.posts, [], "no early port posts")
        cpu, path = self.walk(0x902415C4, (BUS,), QUEUE*3, stop=0x902415CA)
        seen(path, 0x9024134A, 0x90323B6C, 0x900FA9F0, 0x9029BE70, 0x9029BE3C)
        risc = pack(0x20061A00, 0, 0, 0x6000001A, 0x103)+bytes(12)
        power = pack(0x20061A00, 3, 0, 0x6000001A, 0x201)+bytes(12)
        assert_equal(self.posts, [(SYS_PORT, m) for m in (risc, power, info)], "deferred order")
        return self.messages(SYS_PORT)

    def preinit(self, info):
        risc, power, early = self.producers(info)
        cpu, path = self.system(risc, FIRST+(QUEUE if self.card else ()))
        seen(path, 0x90320844, 0x9032C1C4, 0x9032C14C, 0x9032C1AA, 0x90322C66)
        assert_equal((cpu.mem_read(SYS+288, 1)[0], peek(cpu, SYS+300), peek(cpu, SYS+304)),
                     (0, 0, 1), "primary selector")
        self.check("101100" if self.card else "100000")
        if self.card:
            seen(path, 0x90322C50, 0x9032C200, 0x90323BAC, 0x900FA9CC, 0x9032C210)
        _, path = self.system(power, POWER_STOPS)
        seen(path, 0x90320844, 0x9032C1F6, 0x9032C1FC)
        self.check("101101" if self.card else "100001")
        cpu, path = self.system(early)
        seen(path, 0x903327B4, 0x90332354)
        assert_equal((peek(cpu, AP+944), peek(cpu, AP+632)), (1, AP+64), "pre-release latch")
        system = self.messages(SYS_PORT)
        assert_equal(system[3:], [pack(k, 0, 0, 0x30000000)+bytes(16) for k in (0x20030060, 0x20030071)],
                     "SYSC internal messages")
        _, path = self.system(system[3], NOTICE)
        seen(path, 0x9032C116, 0x9032C120)
        self.system(system[4], LOCK)
        self.check("111101" if self.card else "110001")
        assert_equal(tuple(self.writes), self.expected_writes, "suppressed zero assignments")
        assert_equal(self.messages(JF_PORT), [], "no premature SYSC completion")
        if not self.card:
            assert_equal(self.messages(KR_PORT), [], "no callback or request")
            return
        self.finish_preinit()

    def finish_preinit(self):
        # A delayed InfoDispData record may leave this latch clear through Release.
        latch = self.mem.read(AP+944, 4, 0)
        assert_equal(latch in (0, 1), True, "initial latch value")
        request, = self.messages(KR_PORT)
        assert_equal(request, pack(0x61A67, 0, 0, 0x6000001A, SYS_PORT)+bytes(12), "callback address")
        put(self.mem, C, request)
        _, path = self.walk(0x9013C6E8, (PARSER, C), PARSING)
        seen(path, 0x9013C7F8, 0x9013C63C, 0x900FBE7E, 0x900FBE02, 0x900FBE5C)
        ack = self.messages(SYS_PORT)[-1]
        assert_equal(ack, pack(0x10061A67, 0, 0, 0x6000001A)+bytes(16), "parser reply")
        cpu, path = self.system(ack, FINISH)
        seen(path, 0x9032C1EC, 0x9032C1F2, 0x9032C0A2, 0x9032C0BC, 0x9032C03C, 0x9032BFC2,
             0x9032C056, 0x90241470, 0x90323ABC, 0x90326168, 0x9032C24E)
        self.check("111111")
        assert_equal((peek(cpu, AP+944), peek(cpu, SYS+108)), (latch, 0x915402C8), "latch preserved through Release")
        assert_equal(self.messages(JF_PORT), [pack(0x20030001, 0, 0, 0x30000000, OK)+bytes(12)],
                     "SYSC completion")


def verify(data):
    exact_image(data)
    for table, name, slots in (
        (0x9151D764, "CKRRCRiscControl", {8: 0x9019F05E, 24: 0x9019F102, 28: 0x9019F118}),
        (0x91519D84, "CKRRCPowerInfo", {8: 0x9019EB70, 24: 0x9019EC1C, 28: 0x9019EC32}),
        (0x9151B19C, "CKRCCController", {12: 0x900FA8F0, 16: 0x900FA9F0}),
        (0x9151B380, "CKRCCController", {32: 0x900FBE7E}),
        (0x91521B18, "CKRCCMessageParser", {16: 0x9013C6E8}),
        (0x91540264, "CSYSCSysBootUpPreInitState", {16: 0x9032C200, 20: 0x9032C116,
                                                  24: 0x9032C1EC, 32: 0x9032C1C4,
                                                  52: 0x9032C1F6, 56: 0x90332C76}),
    ):
        rtti(data, table, name, slots)
    for row, values in ((0x9145EF48, (0, 1, 3, 0, 0, 0, 0x2E)), (0x9145F124, (3, 0, 0, 0, 0, 0, 0x46)),
                        (0x9145FD90, (0x2E, 32, 1)), (0x9145FDCC, (0x46, 52, 1))):
        assert_equal(read(data, row, 4*len(values)), pack(*values), "event row")
    for row, msg, key in ((0x9145EC34, 0x20030060, 0x2B), (0x9145EC44, 0x10061A67, 0x2C),
                          (0x9145ED74, 0x20030071, 0xA3)):
        assert_equal((u32(data, row), u32(data, row+12)), (msg, key), "key")
    for pc, goal in ((0x9019F204, 0x9029BF20), (0x9019ED6C, 0x9029BF20), (0x900FD4B6, 0x9013B8D6),
                     (0x900FA9FA, 0x9029BE70)):
        assert_equal(thumb_branch(data, pc), goal, "producer call")
    for index, goal in ((0, 0x9029BE9E), (3, 0x9029BEB0), (14, 0x9029BEE6)):
        assert_equal(tbb(data, 0x9029BE86, index), goal, "deferred slot")
    sample, info, ram = process(data, record_setup(data, "immediate"), "immediate", 0, 2)
    x = Launch(data)
    x.before_sysc()
    p = Preinit(data, ram)
    for off in (52, 56):
        assert_equal(x.mem.read(BUS+off, 4, 0, "r"), p.mem.read(BUS+off, 4, 0, "r"), "matching ports")
    p.preinit(info)
    assert_equal(p.queries, [46, 47, 2, 3, 21, 6, 44, 46, 46, 49, 46, 47, 51, 53, 52, 48,
                             54, 45, 46, 59, 60, 0, 9], "zero switch reads")
    x.messages.append(p.posts[-1])
    x.after_sysc()
    key = x.release_key(0)
    msg = x.messages[-1][1]
    main = rollout(p, sample, info, "preinit", msg, RELEASE)
    assert_equal((p.trace.count(0x903327B4), p.trace.count(0x9032C276)), (1, 1), "single latch and release")
    q = Preinit(data, ram, card=0)
    q.preinit(info)
    cpu, path = q.system(msg)  # deliberately premature delivery, not a second JFBS run
    seen(path, 0x90332C76)
    assert_equal((peek(cpu, SYS+280), q.wire, q.messages(JF_PORT)), (PRE, [], []), "no early release")
    r = Preinit(data, ram, parser_state=2)
    put(r.mem, C, p.messages(KR_PORT)[0])
    _, path = r.walk(0x9013C6E8, (PARSER, C))
    seen(path, 0x900FBE02, 0x900FBE74)
    assert_equal(r.posts, [], "no parser reply")
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False,
            "deferred_selectors": [14, 0, 3], "posted_subtypes": [word(m, 4) for _, m in p.posts[:3]],
            "flags_36_to_56": p.flags, "sysc_completion": h(word(p.messages(JF_PORT)[0], 0)),
            "jfbs_key": key, "jfbs_steps": len(x.trace), "system_and_ui": main,
            "card_zero_flags": q.flags, "premature_activation_count": len(q.wire),
            "parser_state_2_replies": len(r.posts)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
