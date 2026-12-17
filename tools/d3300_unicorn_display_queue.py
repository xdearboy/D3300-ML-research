#!/usr/bin/env python3
"""Run stock C1.02 source-buffer enqueue to a modeled T-Kernel boundary."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc, rtti, signed, thumb_branch
from d3300_info_table_evidence import SIZE, SHA256, arm_lit, assert_equal, h, read, thumb_blx_imm, u32
from d3300_thumb_caption_probe import Memory, ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu

ENTRY, RETURN = 0x9003BE12, 0x20010000
STACK, SP = 0x20001000, 0x20001E00
RECORD, MUTEX = 0x1031AA80, 0x1031B434
DRIVER, FLAGS_TABLE = 0x101219D4, 0x91281B9C
PROFILE, FRAME = 0x20003000, 0x20008000
MUTEX_ID, WAKE_ID = 0x23, 0x31  # host fixture handles, not observed camera IDs
COOKIE, LIMIT = 0x1230ABCD, 512
LCD, LCD_THIS = 0x902D44D2, 0x20004000
LAYER, SOURCE_DESC = 0x20005000, 0x20006000
LAYER_REGISTRY, LAYER_STATE = 0x104A1268, 0x103F5A4C
MICROKERNEL = (0x9158A358, 0x10000000)
SVC, SYS_LOCK, SYS_WAKE, SYS_UNLOCK = 0x10036D70, 0x802B0300, 0x80340200, 0x802A0200
DIRECT = (
    (0x9003A82C, 0x9003A83E),  # original lock wrapper
    (0x9003ABDE, 0x9003ABEE),  # original unlock wrapper
    (0x9003B096, 0x9003B114),  # helper may link an already-installed layer target
    (0x9003BD34, 0x9003BF0A),  # position/bounds computation and named driver enqueue
    (0x9002EC32, 0x9002EC36),  # branch to event service veneer
    (0x90224E2C, 0x90224E34),
    (0x90225F34, 0x90225F38),
    (0x90225F3C, 0x90225F40),
)
RELOCATED = (
    (0x10036D6C, 0x10036D78),  # shared SVC #6 trap
    (0x10039BD8, 0x10039BFC),  # unlock ABI
    (0x10039C00, 0x10039C28),  # lock ABI
    (0x10039D58, 0x10039D7C),  # event ABI
)
CONTROLLER = (
    (0x902D44D2, 0x902D4506),  # CDPCNLCDCtrl virtual method +0x6C
    (0x9028F32A, 0x9028F356),  # ready-state singleton getter
    (0x902D1A5A, 0x902D1A86),  # layer registry getter
    (0x902D1B80, 0x902D1D86),  # source-buffer action
    (0x902D1E9E, 0x902D1EDA),  # LCD unit/layer lookup
    (0x902D1F66, 0x902D1FC6),  # layer operation, including shared epilogue
    (0x902D1ACE, 0x902D1AD2),  # tail-called stock epilogue
)


def rom(address: int) -> int:
    return MICROKERNEL[0] + address - MICROKERNEL[1]


def setup(data: bytes, *, driver_up: bool, controller: bool, source: int, profile: int) -> Memory:
    mem = Memory()
    for lo, hi in DIRECT:
        mem.map(lo, read(data, lo, hi-lo), "x")
    for lo, hi in RELOCATED:
        mem.map(lo, read(data, rom(lo), hi-lo), "x")
    for lo, hi in ((0x9003BF84, 0x9003BFA8), (0x9003B2BC, 0x9003B2C8),
                   (FLAGS_TABLE, FLAGS_TABLE+16), (0x90224E34, 0x90224E38),
                   (0x90225F38, 0x90225F3C), (0x90225F40, 0x90225F44)):
        mem.map(lo, read(data, lo, hi-lo), "r")
    for addr in (0x10039BFC, 0x10039C28, 0x10039D7C):
        mem.map(addr, read(data, rom(addr), 4), "r")
    mem.map(STACK, bytes(4096), "rw")
    mem.map(DRIVER, bytes(176), "r")
    mem.map(PROFILE, b"\1", "r")  # orientation branch is input, not a detected property
    mem.map(RECORD, bytes(44), "rw")
    mem.map(MUTEX, bytes(12), "rw")
    mem.map(0x1031AF6C, bytes(4), "r")  # optional callback target absent
    mem.map(FRAME, bytes(64*64*4), "r")
    for addr, value in ((DRIVER+116, WAKE_ID), (DRIVER+124, int(driver_up)),
                        (DRIVER+168, profile), (MUTEX+4, MUTEX_ID),
                        (RECORD+12, 64), (RECORD+36, 256)):
        region, offset = mem.access(addr, 4, "r", ENTRY)
        struct.pack_into("<I", region.data, offset, value)
    if controller:
        for lo, hi in CONTROLLER:
            mem.map(lo, read(data, lo, hi-lo), "x")
        for lo, span in ((0x9028F6DC, 8), (0x902D1E50, 16), (0x902D2098, 4)):
            mem.map(lo, read(data, lo, span), "r")
        mem.map(0x101388E0, struct.pack("<I", 1), "r")  # state has been initialized
        mem.map(0x1013D8D4, struct.pack("<I", 1), "r")  # registry has been initialized
        mem.map(LAYER_STATE, bytes(36), "r")           # selected LCD state permits submission
        registry, req, obj = bytearray(196), bytearray(40), bytearray(12)
        struct.pack_into("<I", registry, 128+2*16, FRAME+64)  # fixture has a previous source
        struct.pack_into("<I", obj, 0, 0x91516A40)
        req[1] = 2                                    # stock maps logical type 2 to unit 0
        struct.pack_into("<II", req, 8, SOURCE_DESC, 0)
        struct.pack_into("<I", req, 36, 4)             # source update; full configure not requested
        mem.map(LAYER_REGISTRY, registry, "rw")
        mem.map(LCD_THIS, obj, "r")
        mem.map(LAYER, req, "rw")
        mem.map(SOURCE_DESC, struct.pack("<7I", source, 0, 0, 0, 0, 0, 0), "r")
    return mem


def call(data: bytes, *, driver_up: bool = True, source: int = FRAME,
         wake_result: int = 0, intercept: bool = True, limit: int = LIMIT,
         controller: bool = False, profile: int = PROFILE) -> dict:
    mem = setup(data, driver_up=driver_up, controller=controller, source=source, profile=profile)
    regs = [0] * 15
    regs[:4] = (LCD_THIS, COOKIE, 0, LAYER) if controller else (0, 0, source, COOKIE)
    regs[4:12] = [0x3101C000+n for n in range(4, 12)]
    regs[13], regs[14] = SP, RETURN | 1
    calls = []
    protocol = (SYS_LOCK, SYS_WAKE, SYS_UNLOCK)

    def model(uc, arm, number: int) -> None:
        pc = uc.reg_read(arm.UC_ARM_REG_PC)
        fn = uc.reg_read(arm.UC_ARM_REG_R1)
        args = uc.reg_read(arm.UC_ARM_REG_R0)
        if number != 2 or pc != SVC + 4 or len(calls) >= len(protocol) or fn != protocol[len(calls)]:
            raise ProbeFault(f"undeclared service {h(fn)} interrupt {number} at {h(pc)}")
        size = 12 if fn == SYS_LOCK else 8
        mem.access(args, size, "r", pc)
        fields = struct.unpack("<"+"I"*(size//4), uc.mem_read(args, size))
        expected = {
            SYS_LOCK: (MUTEX_ID, 1, 0xFFFFFFFF),
            SYS_WAKE: (WAKE_ID, u32(data, FLAGS_TABLE+8)),
            SYS_UNLOCK: (MUTEX_ID, 1),
        }[fn]
        assert_equal(fields, expected, "original syscall wrapper payload")
        record = bytes(uc.mem_read(RECORD, 44))
        # Never dereference a guest-provided hardware/buffer address.
        if fn == SYS_WAKE:
            if source != FRAME:
                raise ProbeFault(f"not a declared synthetic framebuffer {h(source)}")
            assert_equal(struct.unpack_from("<2I", record), (FRAME, COOKIE), "queued pair before wake")
        result = wake_result & 0xFFFFFFFF if fn == SYS_WAKE else 0
        calls.append({"function": h(fn), "args": [h(x) for x in fields], "modeled_return": h(result),
                      "queued_pointer": h(struct.unpack_from("<I", record)[0])})
        uc.reg_write(arm.UC_ARM_REG_R0, result)

    windows = DIRECT + RELOCATED + (CONTROLLER if controller else ())
    cpu, arm, trace = run_cpu(mem, regs, LCD if controller else ENTRY, RETURN, windows,
                              limit=limit, interrupt=model if intercept else None)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_SP), SP, "balanced stack")
    assert_equal([cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{n}")) for n in range(4, 12)],
                 regs[4:12], "callee-saved registers")
    record = bytes(cpu.mem_read(RECORD, 44))
    start, cookie = struct.unpack_from("<2I", record)
    out = {
        "return": h(cpu.reg_read(arm.UC_ARM_REG_R0)), "instructions": len(trace), "services": calls,
        "staged_record": {"address": h(RECORD), "buffer": h(start), "cookie": h(cookie),
                          "row_start": h(struct.unpack_from("<I", record, 20)[0]),
                          "row_end": h(struct.unpack_from("<I", record, 28)[0])},
    }
    if controller:
        out["controller_path"] = [h(pc) for pc in (LCD, 0x902D1F6E, 0x902D1B80, ENTRY) if pc in trace]
        out["pending_source_flag"] = h(struct.unpack("<I", cpu.mem_read(LAYER+36, 4))[0])
        out["registered_source"] = h(struct.unpack("<I", cpu.mem_read(LAYER_REGISTRY+160, 4))[0])
    return out


def creation_boundary(data: bytes) -> dict:
    """Close a false present candidate with both ROM callsites and copied A32 bytes."""
    assert_equal(thumb_branch(data, 0x9012B37C), 0x902BCCAC, "constructor callback")
    assert_equal(thumb_blx_imm(data, 0x9012B384), 0x90225C9C, "following descriptor call")
    veneer = 0x90225C9C
    assert_equal(u32(data, veneer), 0xE51FF004, "A32 PC-relative veneer")
    runtime = u32(data, veneer+4)
    initializer = 0x915C70C0 + runtime - 0x1003CD60
    assert_equal(initializer, 0x91632F1C, "relocated A32 descriptor initializer")
    descriptor = arm_lit(data, initializer, 3)
    assert_equal(descriptor, 0x103851C8, "descriptor registry")
    assert_equal(read(data, 0x91632F28, 16).hex(), "041080e5011181e0042093e5012182e0",
                 "object stores id, then indexes the table in 20-byte strides")
    assert_equal(read(data, 0x91632F50, 4).hex(), "0410a0e1", "initial event is the zero local")
    branch = u32(data, 0x91632F58)
    assert_equal(branch >> 24, 0xEA, "unconditional A32 tail branch")
    dispatcher = 0x91632F58 + 8 + signed((branch & 0xFFFFFF) << 2, 26)
    assert_equal(dispatcher, 0x91632C48, "initializer tail calls event interpreter")
    assert_equal(read(data, 0x91632CB8, 20).hex(), "051181200810112554139f350511913731ff2fe1",
                 "event actions are indirect table calls")
    return {
        "callback": loc(0x9012B37C), "later_descriptor_call": loc(0x9012B384),
        "initializer": {**loc(initializer), "runtime": h(runtime)},
        "descriptor_registry": h(descriptor), "descriptor_pointer_field": h(descriptor+4),
        "dispatcher": loc(dispatcher), "initial_event": 0,
        "dynamic_action_call": loc(0x91632CC8),
        "scope": "Initialization and event dispatch; not an observed composed-buffer present.",
    }


def verify(data: bytes) -> dict:
    exact_image(data)
    assert_equal(read(data, 0x91281D6B, len(b"DispChangeSrcBuf\0")), b"DispChangeSrcBuf\0",
                 "stock function trace label")
    assert_equal(u32(data, 0x9003BF9C)+14, 0x91281D6B, "driver resolves its exact label")
    assert_equal(u32(data, rom(SVC)), 0xEF000006, "stock SVC")
    assert_equal(thumb_branch(data, 0x902D1CF4), ENTRY, "stock buffer wrapper calls named driver")
    assert_equal(thumb_branch(data, 0x902D44FA), 0x902D1F6E, "LCD controller calls layer wrapper")
    assert_equal(thumb_branch(data, 0x902D1FB4), 0x902D1B80, "layer wrapper reaches buffer path")
    assert_equal(thumb_branch(data, 0x9003BEEE), 0x9002EC32, "driver signals event")
    assert_equal(u32(data, FLAGS_TABLE+8), 8, "stock display flag bit")
    normal = call(data)
    assert_equal(len(normal["services"]), 3, "lock, wake, unlock")
    assert_equal(normal["return"], h(0), "stock success return")
    assert_equal(normal["services"][0]["queued_pointer"], h(0), "lock precedes queue write")
    assert_equal(normal["staged_record"],
                 {"address": h(RECORD), "buffer": h(FRAME), "cookie": h(COOKIE),
                  "row_start": h(FRAME), "row_end": h(FRAME+64*64*4-1)}, "independent row bounds")
    down = call(data, driver_up=False)
    empty = call(data, source=0)
    refused = call(data, wake_result=-1)
    controller = call(data, controller=True)
    controller_refused = call(data, controller=True, wake_result=-1)
    assert_equal((down["return"], empty["return"], refused["return"]),
                 (h(0xFFFFFFFA), h(0xFFFFFFFF), h(0xFFFFFFFE)), "driver return paths")
    assert_equal((down["services"], empty["services"]), ([], []), "no notification without driver or buffer")
    assert_equal(refused["staged_record"], normal["staged_record"], "write preceded failed wake")
    assert_equal((controller["return"], controller["controller_path"]),
                 (h(0xF000000C), [h(x) for x in (LCD, 0x902D1F6E, 0x902D1B80, ENTRY)]),
                 "stock LCD controller enters and returns from stock driver")
    assert_equal((controller["staged_record"], controller["services"],
                  controller["pending_source_flag"], controller["registered_source"]),
                 (normal["staged_record"], normal["services"], h(0), h(FRAME)),
                 "stock layer wrapper submits and records the source update")
    assert_equal((controller_refused["return"], controller_refused["services"][1]["modeled_return"]),
                 (controller["return"], h(0xFFFFFFFF)),
                 "wrapper return is not evidence the driver wake succeeded")
    negatives = {}
    for name, kwargs, expected in (
        ("unknown_frame", {"source": 0xF1000000}, "not a declared synthetic framebuffer"),
        ("unknown_profile", {"profile": 0xF1000000}, "unmapped/protected memory at 0xF1000000"),
        ("no_kernel_model", {"intercept": False}, "unexpected interrupt"),
        ("instruction_cap", {"limit": 2}, "cap reached"),
    ):
        try:
            call(data, **kwargs)
        except ProbeFault as exc:
            if expected not in str(exc):
                raise
            negatives[name] = str(exc)
        else:
            raise ProbeFault(f"negative control {name} did not stop")
    return {
        "image": {"size": SIZE, "sha256": SHA256}, "engine": "Unicorn A32/Thumb-2",
        "static": {
            "display_driver": {**loc(ENTRY), "name": "DispChangeSrcBuf"},
            "lcd_controller": rtti(data, 0x91516A40, "CDPCNLCDCtrl",
                                   {0x68: 0x902D442C, 0x6C: 0x902D44D2}),
            "controller_to_driver_calls": [loc(x) for x in (0x902D44FA, 0x902D1FB4, 0x902D1CF4)],
            "svc_instruction": {**loc(rom(SVC)), "runtime": h(SVC)},
            "gui_creation_boundary": creation_boundary(data),
        },
        "controller": controller, "normal": normal, "driver_down": down,
        "empty_source": empty, "wake_failure": refused, "controller_wake_failure": controller_refused,
        "negative_controls": negatives, "limits": {
            "instructions": LIMIT, "seconds": WALL_SECONDS,
            "stock": "driver stage, set-event call and status propagation",
            "modeled": "caller buffer and handles; kernel service returns only",
            "unknown": "ordinary INFO linkage to this driver, post-wake scheduling and physical first frame",
        },
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    args = p.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE+1)), indent=2))
        except (ValueError, ProbeFault) as exc:
            p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
