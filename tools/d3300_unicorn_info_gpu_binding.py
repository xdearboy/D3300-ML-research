#!/usr/bin/env python3
"""Verify a stock INFO buffer's OpenVG binding, flip, and source query."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, assert_equal, h, read, thumb_blx_imm, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import rt
from d3300_unicorn_info_gpu_pool import addresses, plan_pool, select_pair, serialize, surface
from d3300_unicorn_info_gpu_source import query, registers
from d3300_unicorn_info_lcd_dispatch import RET, SP, arm_jump, make, tbb

LIMIT = 512
CTX, CFG, NATIVE, SURFACE, VG_CTX, EGL = (0x20002000, 0x20003000, 0x20004000, 0x20006000,
                                        0x20008000, 0x20009000)
BLOCK, FRONT, BACK = 0x104BACDC, 0x104BAD0C, 0x104BAD28
VG, GPU = 0x101273F4, 0x10128B20
NATIVE_DISPLAY, NATIVE_CALLBACK = 0x101424C8, 0x10142434
MAKE_GL, MAKE_VG, SWAP_VG, EGL_API = 0x10142478, 0x10142498, 0x101424A0, 0x101423FC
WINDOW = (640, 480)
NONE, VG_API = 0x3038, 0x30A1
SWAP_STOP = 0x9161E4A0


def reset_word(data, address):
    assert 0x1011D420 <= address <= 0x1011D420 + 0x28B3C - 4
    return read(data, address-0x1011D420+0x916A73A0, 4)


def setup(data, windows, literals=(), stack=None):
    mem = make(data, (), stack=stack)
    for lo, hi in windows:
        mem.map(rt(lo), read(data, lo, hi-lo), "x")
    for literal in literals:
        mem.map(rt(literal), read(data, literal, 4), "r")
    return mem, tuple((rt(lo), rt(hi)) for lo, hi in windows)


def rom_run(mem, regs, entry, stop, windows):
    return run_cpu(mem, regs, rt(entry), rt(stop), windows, limit=LIMIT, thumb=False)


def static(data):
    for caller, veneer, target in ((0x9029E790, 0x90225AC4, 0x91656BF8),
                                    (0x9029E888, 0x90225C40, 0x9164799C),
                                    (0x9029E980, 0x90225A6C, 0x91636914)):
        assert_equal(thumb_blx_imm(data, caller), veneer, "verified A32 veneer")
        assert_equal((u32(data, veneer), u32(data, veneer+4)),
                     (0xE51FF004, rt(target)), "copied graphics entry address")
    for literal, value in ((0x91649078, MAKE_VG), (0x9164907C, MAKE_GL),
                           (0x91656FD0, NATIVE_DISPLAY), (0x9164A500, NATIVE_CALLBACK),
                           (0x9165AB68, BLOCK), (0x9165AB6C, FRONT), (0x9165AB70, BACK),
                           (0x91623E2C, VG), (0x9161DD98, GPU),
                           (0x9163E248, SWAP_VG), (0x9164906C, EGL_API)):
        assert_equal(u32(data, literal), value, "copied graphics-state literal")
    for address in (MAKE_GL, MAKE_VG, SWAP_VG, NATIVE_CALLBACK):
        assert_equal(reset_word(data, address), bytes(4), "stock reset callback word")
    assert_equal(int.from_bytes(reset_word(data, EGL_API), "little"), NONE, "reset API is unbound")
    assert_equal(read(data, 0x9029E6D8, 4).hex(), "43f2a100", "DrawBuffer selects OpenVG API")
    assert_equal(read(data, 0x9161EBC4, 4).hex(), "507084e5", "active source writer")
    assert_equal(read(data, 0x9161E4E4, 4).hex(), "500084e5", "active source flip writer")
    return {
        "native_create": [loc(0x9029E790), loc(0x91656BF8), loc(0x91656C64)],
        "format_selector": tbb(data, 0x90154352, 7, 0x9015436E),
        "dimensions_and_aligned_pitch": [arm_jump(data, src, 0x916570CC)
                                          for src in (0x916495E8, 0x91649610, 0x91649638)],
        "binding": [loc(0x9029E888), loc(0x9164799C),
                    arm_jump(data, 0x91647B08, 0x91648B5C),
                    arm_jump(data, 0x91648D5C, 0x9165A7D8),
                    arm_jump(data, 0x9165A944, 0x9162361C),
                    arm_jump(data, 0x91623670, 0x9161EACC), loc(0x9161EBC4)],
        "swap": [loc(0x9029E980), loc(0x91636914), loc(0x9163DF34), loc(0x9163E014),
                 arm_jump(data, 0x9163E0B4, 0x9165A97C),
                 arm_jump(data, 0x9165A990, 0x916236B0),
                 arm_jump(data, 0x916236D4, 0x9161E464), loc(0x9161E4E4), loc(0x9029E990)],
        "reset_callback_words": {h(addr): h(int.from_bytes(reset_word(data, addr), "little"))
                                 for addr in (MAKE_GL, MAKE_VG, SWAP_VG, NATIVE_CALLBACK)},
    }


def stock_config(data):
    windows = ((0x901FAF66, 0x901FAF88), (0x901FAF9C, 0x901FAF9E))
    cpu, _, area_trace = run_cpu(make(data, windows), registers(), *windows[0], windows, limit=LIMIT)
    width, height = struct.unpack("<2H", cpu.mem_read(SP+24, 4))
    assert_equal((width, height), WINDOW, "ordinary INFO area setup")
    cpu, arm, fmt_trace = run_cpu(make(data, windows), registers(), *windows[1], windows, limit=LIMIT)
    format_id = cpu.reg_read(arm.UC_ARM_REG_R1)
    assert_equal(format_id, 7, "ordinary INFO area format")
    windows = ((0x90154332, 0x90154356), (0x9015435E, 0x9015437E), (0x90154384, 0x901543A0))
    stack = bytearray(4096)
    struct.pack_into("<I", stack, SP-0x20001000, CFG+4)
    mem = make(data, windows, ((0x90154356, 8), (0x9015437E, 5), (0x90154628, 4)), stack)
    mem.map(CFG, bytes(8), "rw")
    cpu, _, selector_trace = run_cpu(mem, registers(0, format_id, 0, CFG), windows[0][0], RET,
                                     windows, limit=LIMIT)
    index = cpu.mem_read(CFG, 1)[0]
    assert_equal(index, 3, "format 7 maps to DrawBuffer native config index 3")
    assert_equal(struct.unpack("<I", cpu.mem_read(CFG+4, 4))[0], 4, "format 7 bytes per pixel")

    windows = ((0x9029E774, 0x9029E790),)
    stack = bytearray(4096)
    struct.pack_into("<2I", stack, SP+100-0x20001000, width, height)
    mem = make(data, windows, ((0x9029EAD0, 4), (0x9147FAF4, 40)), stack)
    mem.map(CFG, bytes(12), "r")
    regs = registers()
    regs[5], regs[10] = CFG, index
    cpu, _, bpp_trace = run_cpu(mem, regs, *windows[0], windows, limit=LIMIT)
    native_height, bpp = struct.unpack("<2I", cpu.mem_read(SP, 8))
    assert_equal((native_height, bpp), (height, 32), "stock native pixmap creation parameters")
    return (width, height, bpp), {
        "format": format_id, "native_config": index, "bpp": bpp,
        "stock_steps": [len(area_trace), len(fmt_trace), len(selector_trace), len(bpp_trace)],
    }


def native(data, width, height, bpp, pair):
    windows = ((0x91656C64, 0x91656CA0), (0x91656F6C, 0x91656F9C))
    mem, ticks = setup(data, windows)
    mem.map(NATIVE, bytes(40), "rw")
    mem.map(NATIVE_DISPLAY, bytes(4), "rw")
    regs = registers(1, thumb=False)
    regs[4:11] = [NATIVE, NATIVE_DISPLAY, width, height, 0, 0, bpp]
    cpu, _, record_trace = run_cpu(mem, regs, rt(windows[0][0]), rt(0x91656C9C),
                                   ticks, limit=LIMIT, thumb=False)
    pixmap = bytes(cpu.mem_read(NATIVE, 40))
    expected_stride = (width+7)//8*8
    assert_equal(struct.unpack_from("<4I", pixmap, 12), (width, height, expected_stride, height),
                 "stock native pixmap original geometry and rounded stride")
    assert_equal(struct.unpack_from("<I", pixmap, 28)[0], bpp, "stock native pixmap bpp input retained")
    assert_equal(bytes(cpu.mem_read(NATIVE_DISPLAY, 4)), struct.pack("<I", NATIVE), "stock registration")

    windows = ((0x916495C0, 0x9164963C), (0x916570CC, 0x916570FC),
               (0x91656E9C, 0x91656F58), (0x91656F9C, 0x91656FD0))
    stack = bytearray(4096)
    struct.pack_into("<I", stack, SP+68-0x20001000, NATIVE)
    mem, ticks = setup(data, windows, (0x9164A500, 0x91656FD0), stack)
    desc = bytearray(164)
    for off, val in ((0, 4), (56, 0x3084), (60, 0x3089), (64, 0x308B), (88, pair[0]), (92, pair[1])):
        struct.pack_into("<I", desc, off, val)
    mem.map(SURFACE, desc, "rw")
    mem.map(NATIVE, pixmap, "r")
    mem.map(NATIVE_DISPLAY, struct.pack("<I", NATIVE), "r")
    mem.map(NATIVE_CALLBACK, reset_word(data, NATIVE_CALLBACK), "r")
    regs = registers(thumb=False)
    regs[4:6], regs[10] = [SURFACE, SURFACE+24], NATIVE_DISPLAY
    cpu, _, attr_trace = rom_run(mem, regs, windows[0][0], windows[0][1], ticks)
    result = bytes(cpu.mem_read(SURFACE, 164))
    assert_equal(struct.unpack_from("<2I", result, 28), (width, height), "stock parsed logical geometry")
    assert_equal(struct.unpack_from("<I", result, 124)[0], expected_stride, "stock parsed native stride")
    return result, {"dimensions": [width, height], "stride_pixels": expected_stride,
                    "constructor_tail_steps": len(record_trace), "surface_query_steps": len(attr_trace)}


def bind(data, desc, bpp, pair, index, *, single=False, detached=False, command_state=False, context=VG_CTX):
    windows = ((0x91648C3C, 0x91648C60), (0x91648CF4, 0x91648D34), (0x91648D4C, 0x91648D64),
               (0x9165A72C, 0x9165A73C), (0x9165A7D8, 0x9165A96C),
               (0x9162361C, 0x91623674), (0x9161EACC, 0x9161EE5C if command_state else 0x9161EBC8))
    mem, ticks = setup(data, windows, (0x91649078, 0x9164907C, 0x91649094,
                                      0x9165AB68, 0x9165AB6C, 0x9165AB70, 0x91623E2C, 0x9161DD98))
    size = list(struct.unpack_from("<2I", desc, 28))
    pitch = struct.unpack_from("<I", desc, 124)[0]*bpp//8
    desc = bytearray(desc)
    struct.pack_into("<I", desc, 84, index)
    if single:
        struct.pack_into("<I", desc, 56, 0x3085)
    ctx = struct.pack("<3I", 0, 0 if detached else context, CFG)
    cfg = bytearray(120)
    struct.pack_into("<I", cfg, 4, bpp)
    mem.map(CTX, ctx, "r")
    mem.map(CFG, cfg, "r")
    mem.map(SURFACE, desc, "r")
    mem.map(context+1108, bytes(4), "rw")
    mem.map(EGL, struct.pack("<I", VG_API), "r")
    mem.map(MAKE_GL, reset_word(data, MAKE_GL), "r")
    mem.map(MAKE_VG, reset_word(data, MAKE_VG), "r")
    mem.map(VG, bytes(12), "rw")
    state_size = 168 if command_state else 160
    mem.map(GPU, bytes(state_size), "rw")
    mem.map(BLOCK, bytes(48), "rw")
    mem.map(FRONT, bytes(20), "rw")
    mem.map(BACK, bytes(20), "rw")
    regs = registers(thumb=False)
    regs[4:10] = [SURFACE, CTX, VG_API-1, EGL, SURFACE, 0]
    stop = 0x91648CB0 if detached else windows[-1][1]
    cpu, _, trace = rom_run(mem, regs, windows[0][0], stop, ticks)
    state = {addr: bytes(cpu.mem_read(addr, n))
             for addr, n in ((VG, 12), (GPU, state_size), (BLOCK, 48), (FRONT, 20), (BACK, 20), (context+1108, 4))}
    if detached:
        assert all(not any(payload) for payload in state.values()), "detached context leaves binding untouched"
        return state, {"steps": len(trace), "result": "no GPU address installed"}
    assert_equal(struct.unpack("<3I", state[VG]), (0, 1, context), "stock VG current-context marker")
    assert_equal(struct.unpack("<5I", state[FRONT]), (*size, pitch, bpp, pair[0]), "primary descriptor")
    assert_equal(struct.unpack("<5I", state[BACK]),
                 (0,)*5 if single else (*size, pitch, bpp, pair[1]), "second descriptor availability")
    assert_equal(struct.unpack_from("<6I", state[BLOCK]), (FRONT, 0 if single else BACK, 0, 0, 0 if single else 1, index),
                 "descriptor block selects index and buffering mode")
    expected = (FRONT, FRONT) if single else ((FRONT, BACK) if index == 0 else (BACK, FRONT))
    assert_equal(struct.unpack_from("<3I", state[GPU], 20), (*expected, index), "active and alternate device slots")
    assert_equal(struct.unpack_from("<4I", state[GPU], 52), (*size, pitch, bpp), "geometry reaches renderer")
    assert_equal(struct.unpack_from("<I", state[GPU], 80)[0], pair[index], "real INFO pool address reaches renderer")
    state[SURFACE], state[CTX] = bytes(desc), ctx
    return state, {"steps": len(trace), "index": index, "geometry": [*size, pitch, bpp],
                   "active_descriptor": h(expected[0]), "alternate_descriptor": h(expected[1]),
                   "active_target": h(pair[index]), "stop": h(stop)}


def swap(data, bound, pair, index, *, single=False):
    windows = ((0x9163DFF0, 0x9163E0B8), (0x916487F0, 0x91648818), (0x91656B0C, 0x91656B18),
               (0x9165A97C, 0x9165A99C), (0x916236B0, 0x916236D8),
               (0x9161E464, 0x9161E4A0), (0x9161E4C4, 0x9161E4E8))
    mem, ticks = setup(data, windows, (0x9164906C, 0x91656B18, 0x9163E248, 0x9165AB68,
                                       0x91623E2C, 0x9161DD98))
    for addr, payload in bound.items():
        mem.map(addr, payload, "rw" if addr in (SURFACE, BLOCK, GPU) else "r")
    mem.map(SWAP_VG, reset_word(data, SWAP_VG), "r")
    mem.map(EGL_API, struct.pack("<I", VG_API), "r")
    mem.map(0x10142410, bytes(4), "rw")
    regs = registers(thumb=False)
    regs[1] = 0x3084
    regs[4:8] = [SURFACE, SURFACE, VG_API-1, CTX]
    stop = 0x9163E098 if single else SWAP_STOP
    cpu, _, before = rom_run(mem, regs, windows[0][0], stop, ticks)
    selected = struct.unpack("<I", cpu.mem_read(SURFACE+84, 4))[0]
    assert_equal(selected, index if single else 1-index, "stock swap index")
    if single:
        assert_equal(bytes(cpu.mem_read(GPU, len(bound[GPU]))), bound[GPU], "single buffer does not flip")
        return {"steps": len(before), "stop": h(stop), "result": "single buffer unchanged"}
    assert_equal(struct.unpack("<I", cpu.mem_read(BLOCK+20, 4))[0], 1-index, "new index reaches VG")
    # No execution of device-specific command emission between this and the prior
    # span: the independently tested original state update starts here.
    mem, ticks = setup(data, (windows[-1],))
    mem.map(GPU, bytes(cpu.mem_read(GPU, len(bound[GPU]))), "rw")
    for addr in (FRONT, BACK):
        mem.map(addr, bound[addr], "r")
    regs = registers(thumb=False)
    regs[4] = GPU
    cpu, _, after = rom_run(mem, regs, *windows[-1], ticks)
    assert_equal(struct.unpack("<I", cpu.mem_read(GPU+80, 4))[0], pair[1-index],
                 "original renderer bookkeeping flips target address")
    assert_equal(struct.unpack("<I", cpu.mem_read(GPU+28, 4))[0], 1-index, "active target index changes")
    published = query(data, "side-88" if selected else "side-92", fields=pair)
    assert_equal(published["output"], h(pair[index]), "stock query reports previous render target")
    return {"before_device_steps": len(before), "pre_device_stop": h(SWAP_STOP),
            "post_device_steps": len(after), "post_device_start": h(windows[-1][0]),
            "new_target": h(pair[1-index]), "old_target_passed_to_source_query": published}


def verify(data: bytes) -> dict:
    exact_image(data)
    evidence = static(data)
    state, sizes, _ = plan_pool(data)
    pool, _ = addresses(data, state, sizes)
    pair, _ = select_pair(data, pool, 0)
    attrs, _ = serialize(data, pair)
    pair, _ = surface(data, attrs)
    (width, height, bpp), boot_params = stock_config(data)
    info, geometry = native(data, width, height, bpp, pair)
    runs = []
    for i in (0, 1):
        bound, status = bind(data, info, bpp, pair, i)
        runs.append({"bind": status, "flip": swap(data, bound, pair, i)})
    single, status = bind(data, info, bpp, pair, 0, single=True)
    reflow, nonaligned = native(data, width+1, height, bpp, pair)
    aligned = bind(data, reflow, bpp, pair, 0)[1]
    return {"image": {"size": SIZE, "sha256": SHA256}, "static": evidence,
            "ordinary_setup": boot_params, "native": geometry,
            "runs": runs, "controls": {"no_vg_context": bind(data, info, bpp, pair, 0, detached=True)[1],
                                      "single_buffer": {"bind": status, "flip": swap(data, single, pair, 0, single=True)},
                                      "nonaligned_width": {"native": nonaligned, "bind": aligned}},
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Separated stock native/OpenVG spans on warm fixtures; depth/stencil disabled, "
                      "no pixel memory mapped. Runtime callback replacement, omitted GPU flush, "
                      "physical display timing, and natural cold boot are not proven."}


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
