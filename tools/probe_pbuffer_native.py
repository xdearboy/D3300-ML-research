#!/usr/bin/env python3
"""Guarded warm EGL pbuffer path for the stock Nikon D3300 warning image."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, h, read, u32
from d3300_thumb_caption_probe import ProbeFault
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_hif_glyph import RETURN, SP, rom, rt
from d3300_unicorn_info_gpu_binding import VG, reset_word, setup as irq_memory
from d3300_unicorn_info_gpu_command_pool import COMMAND_BASE
from d3300_unicorn_info_gpu_submit import RING, SLOT_TABLE
from d3300_unicorn_info_gpu_irq import BIT, DEV, IRQ_MASK, MODE, SEMAPHORE
from d3300_unicorn_info_gpu_source import registers
from probe_glyph_geometry import prepare

DISPLAY, DISPLAYS, API_STATE, CFG_TABLE = 0x101424C8, 0x10142414, 0x101423FC, 0x100F0928
ATTRS, CHOICE, OLD = 0x100E0504, 0x22500000, 0x22501000
INIT, CHOOSE, CREATE, PBUFFER = 0x91649130, 0x916475BC, 0x91647844, 0x91648044
VG_API = 0x30A1


def need(ok, why):
    if not ok:
        raise ProbeFault(why)


def ptr(run, address):
    return run.f.mem.read(address, 4, 0)


def call(run, entry, *args, end=RETURN):
    return run.native(rt(entry), args, thumb=False, stop=RETURN if end == RETURN else rt(end))


def egl_setup(data, run):
    code = (
        (0x9030DAC8, 0x9030DADA, False), (0x902A3FF0, 0x902A4046, False),
        (0x91618E48, 0x91618E4C, True), (0x91618E50, 0x91618E54, True),
        (0x91656AF8, 0x91656B18, True), (0x91656E50, 0x91656E9C, True),
        (0x91656FD4, 0x91656FFC, True), (0x91657048, 0x91657090, True),
        (0x91657098, 0x916570C0, True), (0x916490EC, 0x9164925C, True),
        (0x916493AC, 0x916493F0, True), (0x916475BC, 0x916476F0, True),
        (0x9163D25C, 0x9163DB94, True), (0x9163DB94, 0x9163DFA0, True),
        (0x91647844, 0x91647938, True), (0x916487F0, 0x91648A98, True),
        (0x9164865C, 0x916487F0, True), (0x9165A7D0, 0x9165A7D8, True),
        (0x91623538, 0x91623560, True), (0x91623584, 0x916235A4, True),
    )
    for a, b, gui in code:
        run.code(a, b, gui=gui)
    for a, n in ((0x91618E4C, 4), (0x91618E54, 4), (0x91656B18, 4), (0x91656FD0, 4),
                 (0x916493F0, 8), (0x9164906C, 128), (0x91623E2C, 4)):
        run.literal(a, n)
    def reset(address, n):
        return b"".join(reset_word(data, x) for x in range(address, address+n, 4))
    state = bytearray(reset(API_STATE, DISPLAY+4-API_STATE))
    # Warm platform initialization flag only. The new EGL display registry
    # and stock config list are still created by original instructions.
    struct.pack_into("<I", state, DISPLAYS+4-API_STATE, 1)
    run.f.mem.map(API_STATE, state, "rw")
    need(ptr(run, DISPLAYS) == 0, "fresh EGL list before original initializer")
    run.f.mem.map(CFG_TABLE, read(data, rom(CFG_TABLE), 30*132), "r")
    run.f.mem.map(ATTRS, read(data, rom(ATTRS), 17*4), "r")
    run.f.mem.map(CHOICE, bytes(16), "rw")
    ok, init = call(run, INIT, DISPLAY, CHOICE+8, CHOICE+12)
    need(ok == 1 and (ptr(run, CHOICE+8),ptr(run, CHOICE+12)) == (1,3), "stock EGL initialization")
    display_record = ptr(run, ptr(run, DISPLAYS))
    need((ptr(run, display_record+4), ptr(run, display_record+8), ptr(run, display_record+12)) ==
         (DISPLAY, CFG_TABLE, 30), "original display has real fixed config table")
    run.f.put(SP, CHOICE+4)
    ok, choose = call(run, CHOOSE, DISPLAY, ATTRS, CHOICE, 1)
    need(ok == 1 and ptr(run, CHOICE+4) == 1, "stock chooses exactly requested one config")
    config = ptr(run, CHOICE)
    need(CFG_TABLE <= config < CFG_TABLE+30*132 and (config-CFG_TABLE)%132 == 0, "chosen stock EGL config")
    samples = [ptr(run, config+64), ptr(run, config+68)]
    need((ptr(run, config), samples) == (23, [1,4]), "exact firmware warning EGL config")
    ok, bound = call(run, 0x9164865C, VG_API)
    need(ok == 1 and ptr(run, API_STATE) == VG_API, "original OpenVG API binding")
    # This warm fixture already has the GPU ring from the stock successful
    # allocator; its success branch returns exactly 1 at 0x9161F200.
    run.f.put(VG, 1)
    ctx, creator = call(run, CREATE, DISPLAY, config, 0, 0)
    need(ctx != 0 and ptr(run, ctx+4) != 0, "real native EGL context allocation")
    need(ptr(run, ctx+8) == config, "original EGL context references chosen config")
    return {"display_record": h(display_record), "config": h(config), "id": ptr(run, config),
            "stock_sample_buffer_and_samples": samples,
            "config_steps": len(choose), "display_steps": len(init), "bind_steps": len(bound),
            "context_steps": len(creator), "new_context": h(ctx), "vg_context": h(ptr(run,ctx+4))}


def create_pbuffer(run, setup, glyph_image, old_vg, *, capture_ready=False, capture_irq=False, capture_resume=False, capture_caller=False):
    for a, b in (
        (0x91648044, 0x916482A0), (0x9164B09C, 0x9164B140),
        (0x91648EE0, 0x91648EF4), (0x91648EF4, 0x91648F14),
        (0x9165AAD8, 0x9165AB68), (0x91623808, 0x91623988),
        (0x91642CFC, 0x91642D20), (0x9164A21C, 0x9164A500),
        (0x9164A51C, 0x9164A764), (0x9165AA48, 0x9165AAC8),
        (0x916236D8, 0x91623764), (0x9161E538, 0x9161E5B4), (0x9165A67C, 0x9165A708),
        (0x9165D004, 0x9165D080), (0x9165A96C, 0x9165A97C), (0x916235A4, 0x916235E8),
        (0x9161B72C, 0x9161B818), (0x9163F4D4, 0x9163F5C4),
        (0x91641034, 0x916410C4), (0x9163F44C, 0x9163F46C),
    ):
        run.code(a, b)
    for address, n in ((0x9164B1A4, 8), (0x9164A500, 28), (0x9161DD90, 16),
                       (0x9165D100, 8), (0x916410C4, 12), (0x91640398, 28), (0x9161AA34, 4)):
        run.literal(address, n)
    table = u32(run.data, 0x9161DD90)
    run.f.mem.map(table, read(run.data, rom(table), 16), "r")
    # A warm caller wrapper points to the actual old VG context holding the
    # already-allocated image. This is the sole synthetic EGL current object.
    config = int(setup["config"], 16)
    run.f.mem.map(OLD, struct.pack("<3I", 0, old_vg, config)+bytes(36), "rw")
    run.f.put(API_STATE+16, OLD)
    run.f.put(SP, 0)
    image = int(glyph_image["image_handle"], 16)
    args = (DISPLAY, 0x3096, image, config)
    regs = [*args]+[0]*9+[SP, RETURN]
    cpu, arm, trace = run_cpu(run.f.mem, regs, rt(PBUFFER), rt(0x9164F74C), tuple(run.windows),
                              limit=70000, wall_seconds=1, thumb=False, vfp=True)
    anchors = (0x916493AC, 0x916493DC, 0x9163DEE4, 0x9164B09C, 0x9164B0E8,
               0x9164A21C, 0x9164A58C, 0x9165A6C4, 0x9165D004, 0x9161B72C,
               0x9163F4D4, 0x9163F4F8)
    visited = [trace.index(rt(pc)) for pc in anchors]
    need(visited == sorted(visited), "orig validation, pbuffer assembly then aux allocation and flush")
    need([cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in (0,1)] == [32,2],
         "driver polls original graphics status offset and bit")
    old_at_stop, vg_at_stop = [struct.unpack("<I", cpu.mem_read(at, 4))[0] for at in (API_STATE+16, VG+8)]
    need((old_at_stop, vg_at_stop) == (OLD, old_vg), "new pbuffer and VG context never became current")
    before = len(glyph_image["queued_words"])
    base, capacity, count, slot = struct.unpack("<4I", cpu.mem_read(RING, 16))
    need((base, capacity, slot) == (COMMAND_BASE, 2048, 0) and before < count < 128,
         "known original clear is followed by native flush command words")
    words = struct.unpack(f"<{count}I", cpu.mem_read(base, count*4))
    need([h(w) for w in words[:before]] == glyph_image["queued_words"], "unchanged stock clear prefix")
    try:
        call(run, PBUFFER, *args)
    except ProbeFault as fault:
        need(str(fault) == f"unmapped/protected memory at 0xA1100020 (4 bytes), PC={h(rt(0x9164F754))}",
             f"unexpected pbuffer blocker: {fault}")
    else:
        raise ProbeFault("pbuffer accepted an unmodeled accelerator status")
    added = words[before:]
    need(added == (0x46041001, 0, 0x48318001, 1, 0x46041001, 0, 0x48022001, 1),
         "exact native pending state and flush suffix")
    controls = []
    for name, cargs, expected in (
        ("null_client_image", (DISPLAY, 0x3096, 0, config), 0x300C),
        ("unregistered_config", (DISPLAY, 0x3096, image, config+4), 0x3005),
    ):
        run.f.put(SP, 0)
        out, negative = call(run, PBUFFER, *cargs)
        need((out, ptr(run, API_STATE+20), ptr(run, RING+8)) == (0, expected, before),
             "original rejection happens without allocating/queuing any pbuffer state")
        controls.append({"name": name, "egl_error": h(expected), "steps": len(negative), "added_words": 0})
    result = {"entry": loc(PBUFFER), "steps_to_poll": len(trace), "image": h(image),
            "visited_anchors": [{"stock": loc(pc), "index": index} for pc, index in zip(anchors, visited)],
            "first_hardware_instruction": loc(0x9164F754), "address": "0xA1100020",
            "native_appended_words": [h(w) for w in added],
            "combined_pending_words": count, "pbuffer_returned": False, "became_current": False,
            "same_old_context_at_stop": h(old_at_stop), "controls": controls}


    if capture_ready or capture_irq or capture_resume:
        result["ready_only_submission"] = capture_pbuffer_wait(
            run, regs, words, old_vg, capture_irq=capture_irq or capture_resume, capture_resume=capture_resume,
            capture_caller=capture_caller,
        )
    return result


def capture_pbuffer_wait(run, regs, combined_words, old_vg, *, capture_irq=False, capture_resume=False, capture_caller=False):
    """Capture the native 67-word submit before entering the kernel wait."""
    aperture = ptr(run, DEV+4)
    for a, b in (
        (0x9164F6D0, 0x9164F6EC), (0x9164F768, 0x9164F790),
        (0x9164F7A8, 0x9164F7D8), (0x916580D8, 0x916580F0),
    ):
        run.code(a, b)
    for address in (0x9164F728, 0x9164F8D0, 0x9164F8F8, 0x916581C8):
        run.literal(address)
    run.f.mem.map(MODE+8, struct.pack("<I", 1), "r")
    run.f.mem.map(IRQ_MASK, bytes(4), "rw")
    dev, at = run.f.mem.access(DEV, 4, "r", 0)
    # This fixture seeds only the kernel semaphore ID (not a signal or its
    # completion). DEV's aperture was initialized by stock code.
    struct.pack_into("<I", dev.data, at, SEMAPHORE)
    run.f.mem.map(aperture+0x20, bytes(4), "r")
    observed_offsets = (0x0C, 0x10, 0x50, 0x54)
    sentinel = b"\xCC"*4
    for off in observed_offsets:
        run.f.mem.map(aperture+off, sentinel, "rw")
    if capture_resume:
        for lo, hi in ((0x9164F790, 0x9164F798), (0x9164F7D8, 0x9164F80C), (0x91657BA8, 0x91657BB4)):
            run.code(lo, hi)
        run.literal(0x91657BB8)
        run.f.mem.map(IRQ_MASK-4, b"\xCC"*4, "rw")
    if capture_caller:
        # Resume only through the stock return and status accessor entry. Do
        # not execute the later MMIO read using the initial ready seed.
        run.code(0x9164F718, 0x9164F720)
    cpu, arm, trace = run_cpu(run.f.mem, regs, rt(PBUFFER), rt(0x9164F78C), tuple(run.windows),
                              limit=4096, wall_seconds=1, thumb=False, vfp=True)
    order = (0x9164F754, 0x9163F500, 0x9163F510, 0x9163F524, 0x9163F528)
    indexes = [trace.index(rt(pc)) for pc in order]
    need(indexes == sorted(set(indexes)), "ready poll, interrupt arm, address, count, then wait")
    values = tuple(struct.unpack("<I", cpu.mem_read(aperture+off, 4))[0] for off in observed_offsets)
    need(values == (BIT, BIT, COMMAND_BASE, len(combined_words)-1), "native synchronous submit register values")
    need(tuple(cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(3)) ==
         (SEMAPHORE, 1, 0xFFFFFFFF), "native wait uses matching A3DSEM and indefinite timeout")
    need(struct.unpack("<4I", cpu.mem_read(RING, 16)) ==
         (COMMAND_BASE, 2048, len(combined_words), 0), "ring not retired before completion")
    raw = struct.pack(f"<{len(combined_words)}I", *combined_words)
    need(cpu.mem_read(COMMAND_BASE, len(raw)) == raw, "exact clear-plus-flush batch submitted")
    need([struct.unpack("<I", cpu.mem_read(at, 4))[0] for at in (API_STATE+16, VG+8)] ==
         [OLD, old_vg], "no pbuffer completion or context activation before wait")
    result = {"steps_to_kernel_wait": len(trace), "write_order_anchors": [loc(pc) for pc in order],
            "registers": {h(aperture+off): h(value) for off, value in zip(observed_offsets, values)},
            "pending_words_at_wait": len(combined_words), "wait": loc(0x9164F78C),
            "irq_injected": False, "pbuffer_returned": False, "pixels_proven": False}
    if capture_irq:
        # Capture *from the live waiting CPU*, never reconstructing the device
        # fields, software mask, or old ack from expectations.
        result["completion_replays"] = irq_at_same_wait(run, cpu, arm, aperture, raw, capture_resume=capture_resume, capture_caller=capture_caller)
    return result


def irq_at_same_wait(run, waiting, arm, aperture, raw, *, capture_resume=False, capture_caller=False):
    """Fork three guarded handler-body slices from one unchanged submit snapshot."""
    wait_sem = waiting.reg_read(arm.UC_ARM_REG_R0)
    ranges = ((DEV, 8), (IRQ_MASK, 4), (aperture+0x0C, 8), (aperture+0x50, 8),
              (RING, 16), (COMMAND_BASE, len(raw)))
    saved = {}
    for address, size in ranges:
        # Some registers were explicitly declared as adjacent four-byte cells.
        for off in range(0, size, 4):
            run.f.mem.access(address+off, 4, "r", 0)
        saved[address] = bytes(waiting.mem_read(address, size))
    need(struct.unpack("<2I", saved[DEV]) == (wait_sem, aperture), "same driver/semaphore as submitter")
    need(struct.unpack("<2I", saved[aperture+0x0C]) == (BIT, BIT), "mask and old ack really armed at wait")
    need(saved[COMMAND_BASE] == raw, "snapshot contains submitted packet")
    windows = ((0x9164F850, 0x9164F8B0), (0x9164F6D0, 0x9164F6EC), (0x9164F718, 0x9164F728))
    cases = []
    resumed = None
    for status in (0, 2, BIT):
        mem, code = irq_memory(run.data, windows, (0x9164F8D0, 0x9164F8F8, 0x9164F728))
        for address, payload in saved.items():
            mem.map(address, payload, "rw" if address in (IRQ_MASK, aperture+0x0C) else "r")
        mem.map(aperture+0x14, struct.pack("<I", status), "r")
        signal = status == BIT
        stop = 0x9164F8B0 if signal else 0x9164F8C4
        stores = []
        handler, a, trace = run_cpu(mem, registers(thumb=False), rt(0x9164F850), rt(stop), code,
                                    thumb=False, limit=256, write_watch=({aperture+0x0C, aperture+0x10}, stores))
        observed = [(address-aperture, size, value) for address, size, value, _ in stores]
        need(observed == ([(16, 4, BIT), (12, 4, 0)] if signal else []),
             f"IRQ {h(status)}: expected actual mask/ack stores, observed {observed}")
        masks = [struct.unpack("<I", handler.mem_read(addr, 4))[0] for addr in (IRQ_MASK, aperture+0x0C)]
        need(masks == [0 if signal else BIT]*2, "software and device masks agree after handler")
        need(bytes(handler.mem_read(COMMAND_BASE, len(raw))) == raw and
             bytes(handler.mem_read(RING, 16)) == saved[RING], "no packet retirement from this slice")
        args = [handler.reg_read(getattr(a, f"UC_ARM_REG_R{i}")) for i in range(2)] if signal else None
        need(not signal or args == [wait_sem, 1], "actual signal arguments match suspended submit")
        cases.append({"injected_status": h(status), "handler_steps": len(trace), "stop_before": loc(stop),
                      "mask_ack_writes": [[h(off), h(value)] for off, _, value in observed],
                      "signal_call_args": args})
        if capture_resume and signal:
            resumed = resume_after_modeled_wait(run.data, waiting, arm, handler, aperture, raw, capture_caller=capture_caller)
    if resumed is not None:
        return {"cases": cases, "handler_body_entry": loc(windows[0][0]),
                "snapshot_pending_words": len(raw)//4, "kernel_calls_executed": 0,
                "modeled_wait_return": resumed, "device_consumption_verified": False}
    return {"cases": cases, "handler_body_entry": loc(windows[0][0]),
            "snapshot_pending_words": len(raw)//4, "kernel_calls_executed": 0,
            "waiting_task_resumed": False, "device_consumption_verified": False}


def resume_after_modeled_wait(data, waiting, arm, handler, aperture, raw, *, capture_caller=False):
    """Continue the waiting CPU, with one explicitly modeled kernel result."""
    import unicorn as u

    stop = rt(0x9163F56C)
    original_wait = rt(0x9164F78C)
    resume_at = original_wait + 4
    need(waiting.reg_read(arm.UC_ARM_REG_PC) == original_wait, "unchanged suspended CPU")
    need(struct.unpack("<4I", waiting.mem_read(RING, 16)) ==
         (COMMAND_BASE, 2048, len(raw)//4, 0), "packet still pending at modeled return")
    # Transfer only the acknowledged handler stores into the suspended CPU.
    # This return models a one-waiter successful semaphore rendezvous, not
    # native scheduling or independently generated hardware completion.
    for address in (IRQ_MASK, aperture+0x0C, aperture+0x10):
        waiting.mem_write(address, bytes(handler.mem_read(address, 4)))
    waiting.reg_write(arm.UC_ARM_REG_R0, 0)
    waiting.reg_write(arm.UC_ARM_REG_LR, resume_at)
    old_context = bytes(waiting.mem_read(API_STATE+16, 4)), bytes(waiting.mem_read(VG+8, 4))
    trace = []
    hook = waiting.hook_add(u.UC_HOOK_CODE, lambda _u, pc, _n, _d: trace.append(pc))
    try:
        # Original run_cpu instruction and memory guard hooks stay installed.
        waiting.emu_start(resume_at, stop, timeout=1_000_000, count=128)
    finally:
        waiting.hook_del(hook)
    need(waiting.reg_read(arm.UC_ARM_REG_PC) == stop, "did not reach stock submit epilogue")
    anchors = (0x9164F790, 0x9164F794, 0x9163F52C, 0x9164F7D8,
               0x9163F538, 0x91657BAC, 0x9163F544, 0x9163F554, 0x9163F568)
    indices = [trace.index(rt(at)) for at in anchors]
    need(indices == sorted(set(indices)), "native post-wait order")
    slot_offsets = struct.unpack("<3I", waiting.mem_read(SLOT_TABLE, 12))
    need(slot_offsets[0] == COMMAND_BASE and slot_offsets[1] != slot_offsets[0],
         "captured slot table addresses distinguish old and next ring slots")
    retired = struct.unpack("<4I", waiting.mem_read(RING, 16))
    need(retired == (slot_offsets[1], 2048, 0, 1), "native ring advanced from slot 0 to 1")
    need(bytes(waiting.mem_read(COMMAND_BASE, len(raw))) == raw, "retired packet words not rewritten")
    need(struct.unpack("<2I", waiting.mem_read(IRQ_MASK-4, 8)) == (0, 0),
         "stock post-wait submit flag and mask clear")
    need((bytes(waiting.mem_read(API_STATE+16, 4)), bytes(waiting.mem_read(VG+8, 4))) == old_context,
         "submit retirement does not activate the new EGL or VG context")
    result = {"modeled_kernel_result": 0, "native_instructions": len(trace),
            "anchors": [loc(at) for at in anchors], "stopped_before": loc(0x9163F56C),
            "ring_before": [h(COMMAND_BASE), 2048, len(raw)//4, 0],
            "ring_after": [h(retired[0]), *retired[1:]], "pbuffer_returned": False}
    if capture_caller:
        result["caller_boundary"] = follow_submit_epilogue(data, waiting, arm, aperture, retired, old_context)
    return result


def follow_submit_epilogue(data, cpu, arm, aperture, retired, old_context):
    """Run natural return/poll setup, never issue the later status read."""
    import unicorn as u

    entry, boundary = rt(0x9163F56C), rt(0x9164F720)
    stack_before = cpu.reg_read(arm.UC_ARM_REG_SP)
    stack_frame = struct.unpack("<4I", cpu.mem_read(stack_before, 16))
    need(stack_frame[3] == rt(0x9163F590), "stock stacked return reaches post-flush poll")
    trace = []
    hook = cpu.hook_add(u.UC_HOOK_CODE, lambda _u, pc, _n, _d: trace.append(pc))
    try:
        # Original guard hooks still enforce mapped memory and declared code.
        cpu.emu_start(entry, boundary, timeout=1_000_000, count=32)
    finally:
        cpu.hook_del(hook)
    anchors = (0x9163F56C, 0x9163F590, 0x9163F594, 0x9164F718, 0x9164F71C)
    need(cpu.reg_read(arm.UC_ARM_REG_PC) == boundary and trace == [rt(at) for at in anchors],
         "only native epilogue, original caller and MMIO address setup ran")
    need(cpu.reg_read(arm.UC_ARM_REG_SP) == stack_before+16 and
         tuple(cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in (4, 5, 6)) == stack_frame[:3],
         "original epilogue unwinds one frame and restores r4-r6")
    need((cpu.reg_read(arm.UC_ARM_REG_R0), cpu.reg_read(arm.UC_ARM_REG_R1),
          cpu.reg_read(arm.UC_ARM_REG_LR)) == (0x20, aperture, rt(0x9163F598)),
         "later status and its actual consumer selected by stock code")
    need(struct.unpack("<4I", cpu.mem_read(RING, 16)) == retired and
         (bytes(cpu.mem_read(API_STATE+16, 4)), bytes(cpu.mem_read(VG+8, 4))) == old_context,
         "status boundary keeps retired ring and current EGL/VG contexts")
    status_load, consumer = (u32(data, at) for at in (0x9164F720, 0x9163F598))
    need(status_load == 0xE7910000 and consumer & 0xFFFFF000 == 0xE3100000,
         "status boundary is a word load and the original consumer tests an immediate mask")
    rotation, immediate = 2*((consumer >> 8) & 15), consumer & 255
    mask = ((immediate >> rotation) | (immediate << (32-rotation))) & 0xFFFFFFFF
    need(mask == 0x2A4, "later caller mask differs from initial ready bit")
    return {"native_instructions": len(trace), "anchors": [loc(at) for at in anchors],
            "popped_frame_bytes": 16, "next_status_read": loc(0x9164F720),
            "effective_status_address": h(aperture+0x20), "status_read_executed": False,
            "return_to_status_consumer": loc(0x9163F598), "status_consumer_mask": h(mask)}



def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("stock", type=Path)
    arg.add_argument("--capture-ready", action="store_true")
    arg.add_argument("--capture-irq", action="store_true", help="replay three modeled device statuses from the actual ready/wait snapshot")
    arg.add_argument("--capture-resume", action="store_true", help="model one successful kernel wait return after the matching IRQ")
    arg.add_argument("--capture-caller", action="store_true", help="retire the ring, take the natural return and stop before a new status read")
    ns = arg.parse_args()
    with ns.stock.open("rb") as stream:
        data = stream.read(SIZE+1)
    run, glyph, font, font_obj, image = prepare(data)
    vg_ctx = ptr(run, VG+8)
    result = egl_setup(data, run)
    blocked = create_pbuffer(run, result, image, vg_ctx, capture_ready=ns.capture_ready, capture_irq=ns.capture_irq,
                             capture_resume=ns.capture_resume or ns.capture_caller, capture_caller=ns.capture_caller)
    print(json.dumps({"stock_b": {"size": SIZE, "sha256": SHA256},
                      "native_egl": result, "native_pbuffer": blocked,
                      "limits": "warm EGL and GPU initialized markers only; no returned pbuffer, binding, " +
                                ("render batch or pixels; joined handler inputs are explicitly modeled" if ns.capture_irq or ns.capture_resume or ns.capture_caller else
                                 "render batch, IRQ or pixels")}, indent=2))


if __name__ == "__main__":
    main()
