#!/usr/bin/env python3
"""Verify the stock GPU initializer and completion IRQ through guarded ABI stops."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import rom
from d3300_unicorn_info_descriptor import RESET, origin, rt
from d3300_unicorn_info_gpu_binding import setup
from d3300_unicorn_info_gpu_flip import verify as verify_flip
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import RET, arm_jump

LIMIT = 256
DEV, IRQ_MASK, MODE = 0x1013DBB8, 0x10138C88, 0x104A1784
IRQ, BIT, SEMAPHORE = 159, 0x01000000, 0x123
CONFIG_REGISTER = 0xA200007C
INIT, IRQ_HANDLER = 0x9165AEEC, 0x9164F844


def static(data):
    aperture = u32(data, 0x9165AFCC)
    assert_equal(aperture, 0xA1100000, "stock hardware GPU aperture")
    assert_equal(u32(data, 0x9165AFC8), DEV, "stock GPU driver context")
    assert_equal(u32(data, 0x9164F8D0), DEV, "IRQ reads same driver context")
    def syscall(site, encoded, actual):
        result = arm_jump(data, site, encoded)
        assert_equal(rom(rt(encoded)), actual, "real syscall wrapper from independent copy")
        result["actual_rom"] = loc(actual)
        result["runtime"] = h(rt(encoded))
        return result
    irq_desc = origin(DEV+12, RESET)
    assert_equal((u32(data, irq_desc), u32(data, irq_desc+4)), (1, rt(IRQ_HANDLER)),
                 "real IRQ descriptor from reset data")
    sem_desc = origin(DEV+28, RESET)
    assert_equal(read(data, sem_desc, 24), struct.pack("<4I", 0, 0x41, 0, 0xFF)+b"A3DSEM\0\0",
                 "real named semaphore descriptor")
    return aperture, {
        "init": arm_jump(data, 0x91657718, INIT),
        "aperture_store": loc(0x9165AF00), "ring_reset": loc(0x9165AF08),
        "irq_argument": loc(0x9165AF40), "irq_descriptor": loc(irq_desc), "irq_entry": loc(IRQ_HANDLER),
        "registration": syscall(0x9165AF44, 0x915C4420, 0x915C4418),
        "create_semaphore": syscall(0x9165AF68, 0x915C3EF8, 0x915C3EF0),
        "semaphore_descriptor": loc(sem_desc),
        "signal": syscall(0x9164F8B0, 0x915C3F38, 0x915C3F30),
        "wait": syscall(0x9164F78C, 0x915C3F60, 0x915C3F58),
    }


def initialize(data, aperture):
    initial = read(data, origin(DEV, RESET), 24)
    words = (0x9165AFC8, 0x9165AFCC)
    windows = ((INIT, 0x9165AF20),)
    mem, relocated = setup(data, windows, words)
    mem.map(DEV, initial, "rw")
    mem.map(CONFIG_REGISTER, b"\xCC"*4, "rw")
    cpu, _, trace = run_cpu(mem, registers(thumb=False), rt(INIT), rt(windows[0][1]), relocated,
                            thumb=False, limit=LIMIT)
    after = bytes(cpu.mem_read(DEV, len(initial)))
    af = struct.unpack("<6I", after)
    assert_equal(af[:3], (0xFFEE0000, aperture, 0), "real init writes only I/O aperture, ring initially null")
    assert_equal(af[3:], struct.unpack_from("<3I", initial, 12), "real initializer preserves the IRQ descriptor")
    assert_equal(struct.unpack("<I", cpu.mem_read(CONFIG_REGISTER, 4))[0], 2, "stock reset/config final write")

    window = ((0x9165AF3C, 0x9165AF44),)
    mem, relocated = setup(data, window)
    regs = registers(thumb=False)
    regs[4] = DEV
    cpu, arm, registration = run_cpu(mem, regs, rt(window[0][0]), rt(window[0][1]), relocated,
                                     thumb=False, limit=LIMIT)
    assert_equal((cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R1)),
                 (IRQ, DEV+12), "actual registration call arguments")
    return after, {"init_steps": len(trace), "gpu_aperture": h(aperture), "ring_past_init": h(af[2]),
                   "config_register": h(CONFIG_REGISTER), "config_final_value": 2,
                   "registration_steps": len(registration), "irq": IRQ,
                   "handler_pointer": h(af[4]), "handler_attribute": af[3]}


def handle_irq(data, aperture, init, irq_bits, expected, *, enabled=BIT):
    windows = ((0x9164F850, 0x9164F8B0), (0x9164F6D0, 0x9164F6EC), (0x9164F718, 0x9164F728))
    slots = (0x9164F8D0, 0x9164F8F8, 0x9164F728)
    mem, relocated = setup(data, windows, slots)
    device = struct.pack("<I", SEMAPHORE)+init[4:]
    mem.map(DEV, device, "r")
    mode = "rw" if irq_bits & enabled else "r"
    mem.map(IRQ_MASK, struct.pack("<I", enabled), mode)
    mem.map(aperture+0x0C, struct.pack("<2I", enabled, 0), mode)
    mem.map(aperture+0x14, struct.pack("<I", irq_bits), "r")
    stop = 0x9164F8B0 if expected else 0x9164F8C4
    cpu, arm, trace = run_cpu(mem, registers(thumb=False), rt(windows[0][0]), rt(stop), relocated,
                              thumb=False, limit=LIMIT)
    mask, ack = struct.unpack("<2I", cpu.mem_read(aperture+0x0C, 8))
    assert_equal((mask, ack), (0, enabled) if expected else (enabled, 0), "IRQ acknowledgement follows relevant bit")
    assert_equal(struct.unpack("<I", cpu.mem_read(IRQ_MASK, 4))[0], mask, "software mask matches written mask")
    result = {"steps": len(trace), "status": h(irq_bits), "mask": h(mask), "acknowledgement": h(ack),
              "stop": h(stop), "would_signal": expected}
    if expected:
        args = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(2)]
        assert_equal(args, [SEMAPHORE, 1], "matching IRQ attempts one signal to the configured semaphore")
        result["signal_arguments"] = args
    return result


def wait(data, init, *, mode):
    windows = ((0x9164F768, 0x9164F790), (0x916580D8, 0x916580F0))
    mem, relocated = setup(data, windows, (0x916581C8, 0x9164F8D0))
    mem.map(DEV, struct.pack("<I", SEMAPHORE)+init[4:], "r")
    mem.map(MODE+8, struct.pack("<I", mode), "r")
    stop = RET if mode == 2 else rt(0x9164F78C)
    cpu, arm, trace = run_cpu(mem, registers(thumb=False), rt(windows[0][0]), stop, relocated,
                              thumb=False, limit=LIMIT)
    if mode == 2:
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), 1, "mode 2 returns before kernel semaphore wait")
        return {"steps": len(trace), "backend_mode": mode, "wait_bypassed": True}
    args = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(3)]
    assert_equal(args, [SEMAPHORE, 1, 0xFFFFFFFF], "stock hardware mode waits on the same semaphore")
    return {"steps": len(trace), "backend_mode": mode, "wait_arguments": [args[0], args[1], h(args[2])],
            "stop": h(0x9164F78C)}


def verify(data):
    exact_image(data)
    aperture, mapping = static(data)
    initialized, info = initialize(data, aperture)
    captures = verify_flip(data, aperture=aperture)["flips"]
    capture = captures[0]["synthetic_registers"]
    observed = {h(aperture+int(off, 16)): val for off, val in capture.items()}
    enabled = int(capture["0x0C"], 16)
    return {"image": {"size": SIZE, "sha256": SHA256}, "stock": mapping, "initialize": info,
            "observed_submit_writes": observed,
            "matching_completion": handle_irq(data, aperture, initialized, BIT, True, enabled=enabled),
            "hardware_wait": wait(data, initialized, mode=1),
            "controls": {"unmasked_status": handle_irq(data, aperture, initialized, 0x2, False),
                         "no_status": handle_irq(data, aperture, initialized, 0, False),
                         "mode2_wait": wait(data, initialized, mode=2)},
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Stock numerical device addresses in isolated Unicorn; immutable injected status and "
                      "CPU writes only. Doesn't execute OS IRQ registration, signal, or wait, identify "
                      "the GPU model, or render any pixels."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE+1)), indent=2))
        except (ValueError, ProbeFault) as exc:
            parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
