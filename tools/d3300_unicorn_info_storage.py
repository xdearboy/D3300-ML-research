#!/usr/bin/env python3
"""D3300 B: SD-slot branch in PreInit. No SD access, no reset or clock."""
from __future__ import annotations

import argparse
import json
from copy import deepcopy
from pathlib import Path

from d3300_info_boot_path import rtti, tbb, thumb_branch
from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_info_lcd_dispatch import OK
from d3300_unicorn_info_start_event import pack, word
from d3300_unicorn_info_kr_record import setup as record_setup, process, put, peek
from d3300_unicorn_info_jfbs import Launch, SYS_PORT, ALLOC, POST as ENQUEUE
from d3300_unicorn_info_preinit import FIRST, RELEASE, MANAGER, QUEUE, KR_PORT
from d3300_unicorn_info_resume import LOCK, reset_copy, rollout, seen
from d3300_unicorn_info_opno import Switch, POST_SWITCH

STMA, SERVICE, SLOTS = 0x104DBB38, 0x103C30AC, 0x1049A9F4
CONTROL, VOL, CACHE, SD = STMA+36, 0x103E6100, 0x10139548, 0x103DEF28
VINFO, POOL, REQUEST, COMMAND = VOL+14064, 0x20014F00, 0x20015000, 0x20015100
ENTRY = (
    (0x9003E428, 0x9003E43A), (0x9004C370, 0x9004C450), (0x9011BC04, 0x9011BC24),
    (0x9012961A, 0x9012963A), (0x9012EA70, 0x9012EA7E), (0x90132A7C, 0x90132A8C),
    (0x90132AB8, 0x90132ABE), (0x90132AC8, 0x90132AD8), (0x90163CBC, 0x90163CDC),
    (0x901675F4, 0x901675FA), (0x90276218, 0x9027623A),
    (0x9028FEF2, 0x9028FEFE),
    (0x90166296, 0x901662C8), (0x90169900, 0x9016997E), (0x901720D8, 0x901720E2),
    (0x902AB0D8, 0x902AB11A), (0x9028F220, 0x9028F222), (0x9028F246, 0x9028F252),
    (0x902AB138, 0x902AB1B6), (0x902AB1E0, 0x902AB1EA),
    (0x902414BA, 0x902414BE), (0x9028FF24, 0x9028FF56),
    (0x9004C794, 0x9004C7E0), (0x9004C7E4, 0x9004C8A8),
    (0x9004DA76, 0x9004DA7A), (0x9004DCA2, 0x9004DCA6), (0x9004E038, 0x9004E088),
    (0x9004E3C6, 0x9004E45C), (0x9004E470, 0x9004E47A),
    (0x9004E82A, 0x9004E898), (0x9004E8A4, 0x9004E8CE), (0x9015A940, 0x9015A9E8),
    (0x901295B0, 0x9012961A), (0x9013D7BC, 0x9013D7F0),
    (0x9015A1C0, 0x9015A1D0), (0x9015A9EC, 0x9015AA5E), (0x90170460, 0x90170464),
    (0x901704E4, 0x90170506), (0x901AA5C0, 0x901AA5D2), (0x901FDF72, 0x901FE008),
    (0x90276204, 0x9027620A),
    (0x9004C2F4, 0x9004C302), (0x9004C7E0, 0x9004C7E4), (0x9004C8A8, 0x9004C952),
    (0x900FDC96, 0x900FDCD4), (0x901114CE, 0x901114E2), (0x9013D6B2, 0x9013D748),
    (0x90151258, 0x9015125C), (0x90151770, 0x901517B2), (0x9016A54E, 0x9016A56C), (0x9016E088, 0x9016E0A4),
    (0x901718A0, 0x9017197E), (0x90171992, 0x90171A74), (0x90171A9E, 0x90171ABE),
    (0x90171C1C, 0x90171D52), (0x90171E20, 0x90171E5A), (0x901FDB26, 0x901FDB2A),
    (0x901FE286, 0x901FE308), (0x90241458, 0x9024145C), (0x90241480, 0x90241484),
    (0x902744B6, 0x902744C6), (0x90276142, 0x90276160), (0x902AB1EA, 0x902AB20C),
)
RO = (
    (0x9003E44C, 4), (0x9004C754, 8), (0x9012964C, 4), (0x9012965C, 4), (0x9012EB04, 4),
    (0x90132AB4, 4), (0x90132AC4, 4), (0x90132B1C, 4), (0x90167600, 4), (0x9028FF58, 4),
    (0x902AB4DC, 8), (0x9028F28C, 4), (0x91458BE8, 28), (0x9154B468, 4), (0x901663AC, 4),
    (0x9028FF5C, 4), (0x9015A9E8, 4), (0x9004E45C, 20), (0x9015A1D0, 4), (0x9015AA60, 4), (0x91458A80, 12),
    (0x9004C35C, 8), (0x9004CBC4, 4), (0x9013D618, 4), (0x9013D7F4, 16), (0x901519A8, 4),
    (0x9016E108, 4), (0x901FDD38, 4), (0x902744C8, 8),
)
CTOR = ((0x90226030, 0x901718FE, 1), (0x90226038, 0x9017190E, 0),
        (0x90226030, 0x901718C4, 1), (0x90226038, 0x901718D4, 0),
        (0x90226030, 0x90171964, 1), (0x90226038, 0x90171978, 0))
PREP = LOCK*2+((0x901661C6, 0x901719D6, OK),)
SD_READ = LOCK[:1]+LOCK*2+((0x900E6B88, 0x9016E098, 0), (0x901661C6, 0x9013D5E8, OK))+LOCK[1:]
STORAGE = (
    (0x901707AA, 0x901FE29E, OK), (0x90177D8E, 0x901FE2AA, OK), (0x901FDBC0, 0x901FE2CA, OK),
    (0x901FDEB8, 0x901FE2D8, OK), (0x901661C6, 0x901719D6, OK),
    (0x901FDB72, 0x901FE2F0, OK), (0x901FDB54, 0x901FE2FA, OK),
    (0x901FFE52, 0x9004C928, OK),
)

SD_HIT = LOCK[:1]+LOCK+SD_READ[-3:]
QUEUED = ((0x901FFE52, 0x9004C928, OK),
          (0x9004C5BC, 0x9004C7D2, OK),
          (0x9011BAFA, 0x9004C7AA, OK),
          (0x9004C4DA, 0x9004C88C, OK), (0x90274842, 0x9004C89C, OK))
DEQUEUE = ((0x9004C5BC, 0x9015A956, OK), (0x9004C5DC, 0x9015A9CC, OK),
           (0x90200044, 0x9015A9D8, OK), (0x9004C4DA, 0x9015A9DE, OK))
POST_RESULT = ((0x9011BAFA, 0x9004C7AA, OK), (0x901FFE52, 0x9004E084, OK),
               (0x9004C5DC, 0x9004E420, OK), (ALLOC, 0x9004E440, OK), (ENQUEUE, 0x9004E47A, OK))


class Storage(Switch):
    windows = Switch.windows+ENTRY

    def __init__(self, data, ram):
        super().__init__(data, ram)
        self.sd_signal = None
        self.suppressed = []
        self.priorities = []
        mem = self.mem
        for lo, hi in ENTRY:
            mem.map(lo, read(data, lo, hi-lo), "rx")
        for addr, n in RO:
            mem.map(addr, read(data, addr, n), "r")
        for addr, n, mode in ((0x10138B8C, 8, "r"), (0x1012BBB4, 4, "r"), (CACHE, 4, "rw"),
                              (0x10138B9C, 8, "r"), (0x1013AC28, 60, "rw")):
            mem.map(addr, read(data, reset_copy(data, 0x903531F8, addr, n), n), mode)
        mem.map(SERVICE, b"\xa5"*1296, "rw")
        mem.map(STMA, bytes(16)+pack(VOL)+bytes(1148), "rw")
        mem.map(POOL, pack(0x9153924C, 0x91539278)+bytes(36)+pack(REQUEST, 1, REQUEST), "rw")
        mem.map(REQUEST, pack(0x91524090, COMMAND, 0, 112, 0, POOL+4)+bytes(28), "rw")
        mem.map(COMMAND, b"\xa5"*112, "rw")
        mem.map(SLOTS, b"\xa5"*12, "rw")
        mem.map(0x101287D4, bytes(4), "rw")
        mem.map(0x20014300, bytes(12), "rw")

    def prepare(self):
        cpu, path = self.walk(0x9004C370, (SERVICE,), ((0x902905B4, 0x9004C39C, SERVICE+20),
                                                       (0x90168BC4, 0x9004C3D2, SERVICE+168)))
        seen(path, 0x9003E428, 0x9012961A, 0x90164C78, 0x9003E434, 0x9004C3E8)
        assert_equal(tuple(peek(cpu, SERVICE+i) for i in (0, 4, 32, 104, 660, 1072, 1076)),
                     (0x9152754C, 0x91527778, 0, 0x915241A0, 0x915392E8, 0, 37), "service")
        # Supply the manager link and one-item pool. Do not start a storage device.
        put(self.mem, SERVICE+32, pack(STMA))
        put(self.mem, SERVICE+1072, pack(POOL))
        cpu, _ = self.walk(0x9004C2F4, (0x20014300,))
        assert_equal((peek(cpu, 0x101287D4), peek(cpu, CACHE), peek(cpu, SD)),
                     (SERVICE, 0xFFFFFFFF, 0), "factory, cache, property")
        cpu, _ = self.walk(0x90171914, (CONTROL, 0), CTOR)
        assert_equal(peek(cpu, CONTROL+24), SLOTS, "slot table")
        cpu, _ = self.walk(0x90171A02, (CONTROL,), PREP)
        assert_equal((cpu.mem_read(SLOTS, 1)[0], cpu.mem_read(SLOTS+8, 1)[0]), (0, 5), "first slot")
        self.walk(0x90171E20, (CONTROL, 1), ((0x901662C8, 0x90171E4C, OK),))
        self.mem.map(VINFO, b"\xa5"*156, "rw")
        self.walk(0x902AB0D8, (VINFO,))
        _, path = self.walk(0x902AB138, (VINFO, 0), LOCK)
        seen(path, 0x90166296, 0x90169900)
        cpu, _ = self.walk(0x90171AA8, (CONTROL, 0, VINFO))
        assert_equal((peek(cpu, SLOTS+4), peek(cpu, VINFO+96)), (VINFO, 0), "linked storage information")

    def boundary(self, cpu, arm, target, lr):
        r0, r1, r2 = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(3)]
        if target == 0x90166310 and lr == 0x90322D0A:
            assert_equal((r0, r1, r2), (MANAGER, 1303, 0x4000), "reply property operation")
        elif target == 0x901662C8 and lr == 0x90171E4C:
            assert_equal((r0, r1, r2), (MANAGER, 1303, 8), "setup property operation")
        elif target == 0x901661C6 and lr in (0x901719D6, 0x9013D5E8):
            assert_equal(r0, MANAGER, "property manager")
            self.suppressed.append((r1, peek(cpu, r2)))
        elif target == 0x900E6B88:
            assert_equal(r0, int(self.card), "device argument")
        elif target == 0x90274842:
            assert_equal((r0, r1), (SERVICE+104, 1), "signal request")
        elif target == 0x9011BAFA:
            assert_equal(r0, SERVICE+84, "service task")
            self.priorities.append(r1)
        elif target == 0x901FE130:
            assert_equal((r0, r1, bytes(cpu.mem_read(r2, 13))), (STMA, 0, pack(1, 0, 1)+b"\0"), "operation")
        elif target in (0x90241458, 0x90241480):
            raise ValueError("the card decision must execute in the stock code")
        else:
            super().boundary(cpu, arm, target, lr)

    def producers(self, info):
        posts = super().producers(info)
        if self.sd_signal is not None:
            # Model one invocation by the SD driver, but do not run its OPNO work yet.
            cpu, path = self.walk(0x9013D7BC, (0, self.sd_signal), POST_SWITCH)
            seen(path, 0x9013D7D8, 0x901AA5C0, 0x90151EB6)
            assert_equal((peek(cpu, CACHE), self.events[2:], len(self.sent)),
                         (1, [(0x20062C10, 56, 1)], 1), "SD callback before query")
        return posts

    def system(self, msg, stops=()):
        if stops[:len(FIRST)] != FIRST:
            return super().system(msg, stops)
        # self.card controls the expected immediate/deferred assertion path, not stock RAM.
        calls = SD_READ+STORAGE if self.card else SD_HIT+QUEUED
        cpu, path = super().system(msg, FIRST[:-2]+calls+stops[len(FIRST):])
        seen(path, 0x9032ECBA, 0x90241458, 0x901114CE, 0x90151770, 0x900FDC96, 0x9013D71A,
             0x9013D58C, 0x9016E088, 0x90241480, 0x90324432, 0x90324440, 0x9004C8A8)
        if self.card:
            seen(path, 0x9013D738, 0x9013D6DE, 0x9016A556, 0x9013D700, 0x9013D710,
                 0x901FE292, 0x90171C28, 0x90171C32, 0x901FE2E0, 0x90322CAC)
            assert_equal(self.suppressed, [(1373, 0), (1300, 0), (1373, 2)], "uncached writes")
            assert_equal(peek(cpu, POOL+48), 1, "unused pool")
        else:
            seen(path, 0x9013D734, 0x901FDF7E, 0x901704E4, 0x902AB1EA, 0x90170500,
                 0x901FDFB0, 0x901FE004, 0x9004C938, 0x9015A9EC, 0x9028FF24, 0x901295B0,
                 0x9004C89A, 0x90322CA6, 0x90322CB0)
            assert_equal(self.suppressed, [(1373, 0), (1300, 1)], "callback writes")
            assert_equal((peek(cpu, SERVICE+688), peek(cpu, POOL+48), cpu.mem_read(REQUEST+48, 1)[0]),
                         (REQUEST, 0, 2), "pending command")
            assert_equal((peek(cpu, COMMAND), peek(cpu, COMMAND+4), cpu.mem_read(COMMAND+8, 1)[0],
                          peek(cpu, COMMAND+12), peek(cpu, COMMAND+16), peek(cpu, COMMAND+108)),
                         (1, SYS_PORT, 0, 1, 0, 0), "command fields, not padding")
        assert_equal(self.state(56), int(not self.card), "queried switch")
        return cpu, path

    def service_reply(self, result):
        # Invoke the actual secondary vtable callback, not the switch-arm body.
        vptr = self.mem.read(SERVICE+4, 4, 0, "r")
        callback = u32(self.data, vptr+4)-1
        steps = DEQUEUE+((0x901FE130, 0x9004E056, result),)+POST_RESULT
        cpu, path = self.walk(callback, (SERVICE+4,), steps, stop=0x9004E47A)
        seen(path, 0x9004E82A, 0x9015A940, 0x901295FA, 0x9015A9B0, 0x9004E8AA,
             0x9004E3C6, 0x9004E402, 0x9004E038, 0x9004E42C, 0x9004E456, 0x9004E478)
        assert_equal((peek(cpu, SERVICE+688), self.priorities), (0, [59, 53]), "dequeued command")
        port, reply = self.posts[-1]
        status, key, event = ((OK, 0x71, 0x9032030C) if result == OK
                              else (0xF0000009, 0x73, 0x90320340))
        assert_equal((port, reply), (SYS_PORT, pack(0x10061601, 0, 0, 0x60000016, status, 0)+bytes(8)),
                     "STMA completion packet")
        _, path = self.system(reply, ((0x90166310, 0x90322D0A, OK),)+QUEUE)
        seen(path, 0x90320A4E, 0x90320A66 if result == OK else 0x90320A6A, event,
             0x90322CE2, 0x9032ED36, 0x90322C50, 0x9032C200, 0x9032C210)
        selector_pc = 0x90320A66 if result == OK else 0x90320A6A
        assert_equal(read(self.data, selector_pc, 2), bytes([key, 0x21]), "MOVS r1, #key")
        assert_equal([word(m, 0) for m in self.messages(KR_PORT)], [0x61A67], "single parser request")
        self.check("111101")
        self.finish_preinit()
        self.drain()
        return {"operation": h(result), "reply": h(word(reply, 0)), "reply_status": h(status),
                "system_key": key, "handler": h(event), "priority_arguments": self.priorities}

def verify(data):
    exact_image(data)
    for vt, label, slots in (
        (0x91524B04, "COPNOProductManager", {92: 0x900FDC96}),
        (0x91524B8C, "COPNOReceiverSdCard", {12: 0x9013D748}),
        (0x9151EB30, "CSTMAStorageInfo", {0: 0x902AB1E0}),
        (0x9152754C, "CSTMAProductService", {0: 0x9004C8A8}),
        (0x91527778, "CSTMAProductService", {4: 0x9004E8CA}),
        (0x915392E8, "CJAFFNonExclusivePriQueue", {32: 0x901295FA}),
    ):
        rtti(data, vt, label, slots)
    assert_equal((read(data, 0x9013D7F8, 6), u32(data, 0x9013D804), u32(data, 0x91478AF8)),
                 (b"/sd0/\0", 0x91478AF4, 0x9013D7BD), "device and callback")
    assert_equal(read(data, 0x91458BE8, 28), pack(1381, 1382, 1385, 1386, 1387, 1388, 1400), "storage group")
    assert_equal(thumb_branch(data, 0x900FDCA0), 0x9013D71A, "receiver call")
    assert_equal(tbb(data, 0x9004E3EA, 1), 0x9004E402, "command one")
    sample, info, ram = process(data, record_setup(data, "immediate"), "immediate", 0, 2)
    launch = Launch(data)
    launch.before_sysc()
    base = Storage(data, ram)
    base.start()
    base.init_switches()
    base.boot_opno()
    base.prepare()
    pending = deepcopy(base)
    pending.sd_signal = 1
    pending.card = 0  # Expect the asynchronous branch, never a substituted result.
    pending.preinit(info)
    base.preinit(info)
    cases = []
    for result in (None, OK, 0xF0000005):
        p, jf = (base if result is None else deepcopy(pending)), deepcopy(launch)
        reply = None if result is None else p.service_reply(result)
        jf.messages.append(p.posts[-1])
        jf.after_sysc()
        key = jf.release_key(0)
        p.send(1 << 9)
        p.drain()
        assert_equal((p.state(42), p.state(25), p.queries), (1, 0xFFFFFFFF, []), "switch inputs")
        out = rollout(p, sample, info, "preinit", jf.messages[-1][1], RELEASE)
        assert_equal((key, out["controller_modes"], out["foreground_stop"]),
                     (0x54, [9, 1], "0x901FAE8E"), "release and foreground")
        cases.append({"callback": p.sd_signal, "id56": p.state(56),
                      "flags": p.flags, "worker": reply, "jfbs_key": key,
                      **{k: out[k] for k in ("controller_modes", "foreground_stop", "steps", "pc_sha256_le32")}})
    return {"stock_sha256": SHA256, "cold_boot": False, "scheduler": False, "storage_io": False,
            "waiting_flags": pending.flags, "waiting_ui_messages": len(pending.wire), "cases": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
