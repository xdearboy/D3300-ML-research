#!/usr/bin/env python3
"""Follow the stock INFO caption into its actual OpenVG draw path, without devices."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_display_queue import rom as kernel_rom
from d3300_unicorn_hif_glyph import CONTEXT, FONT_DESC, RETURN, SP, rt
from d3300_unicorn_hif_glyph import reference as reference_glyph
from d3300_unicorn_info_gpu_binding import GPU, bind, native, stock_config
from d3300_unicorn_info_gpu_command_pool import COMMAND_BASE, HEAP_CTRL, SLOT_BYTES, load_base
from d3300_unicorn_info_gpu_irq import DEV, initialize, static as gpu_static
from d3300_unicorn_info_gpu_pool import addresses, plan_pool, select_pair, serialize, surface
from d3300_unicorn_info_gpu_submit import MEMPOOL, RING, SLOT_TABLE, submit
from d3300_unicorn_info_lens_align import PARAM, POSITION, paragraph, stock_parameters
from d3300_unicorn_info_lens_line import native_layout

HEAP = 0x24000000
HEAP_BYTES = 256*1024
SURFACE = 0x22000000
SECONDS, LIMIT = 0.9, 100000
CPU = ((0x9030DAC0, 0x9030DAC8), (0x902A3FB6, 0x902A3FF0), (0x90274B6C, 0x90274BBA))
CORE = ((0x91638874, 0x91638B2C), (0x91642DEC, 0x91642E70), (0x916431B4, 0x916431C8),
        (0x916415EC, 0x916415FC), (0x91618E40, 0x91618E44),
        (0x91626020, 0x9162607C), (0x91641AE4, 0x91641BC4), (0x9161B414, 0x9161B448),
        (0x91642FB0, 0x91642FE4))


class Run:
    def __init__(self, data, fixture, windows):
        self.data, self.f, self.windows = data, fixture, list(windows)

    def code(self, a, b, *, gui=True):
        lo = rt(a) if gui else a
        hi = lo+b-a
        self.f.mem.map(lo, read(self.data, a, b-a), "x")
        self.windows.append((lo, hi))

    def literal(self, a, b=4, *, gui=True):
        self.f.mem.map(rt(a) if gui else a, read(self.data, a, b), "r")

    def native(self, addr, args=(), *, thumb=True, stop=RETURN, preserved=None):
        regs = [0]*15
        regs[:len(args)] = args
        regs[13], regs[14] = SP, RETURN|int(thumb)
        for index, value in (preserved or {}).items():
            regs[index] = value
        cpu, arm, trace = run_cpu(self.f.mem, regs, addr, stop, tuple(self.windows), limit=LIMIT,
                                  wall_seconds=SECONDS, thumb=thumb, vfp=True)
        for entry in self.f.mem.regions:
            if "w" in entry.mode:
                entry.data[:] = cpu.mem_read(entry.base, len(entry.data))
        return cpu.reg_read(arm.UC_ARM_REG_R0), trace

    def context(self):
        for a, b in CPU:
            self.code(a, b, gui=False)
        for a, b in CORE:
            self.code(a, b)
        self.literal(0x9030DAF4, gui=False)
        for a, n in ((0x91618E44, 4), (0x91638B3C, 12), (0x91641DE4, 4), (0x91625234, 4)):
            self.literal(a, n)
        # Linked pointer is in the separate reset kernel copy, 8 ROM bytes
        # earlier than the high-level disassembly's synthetic GUI address.
        zero = rt(0x915A9274)
        physical = kernel_rom(zero)
        assert_equal((physical, u32(self.data, physical+4)), (0x915A926C, 0x90274B6D),
                     "real kernel memset veneer and ISA")
        self.f.mem.map(zero, read(self.data, physical, 4), "x")
        self.f.mem.map(zero+4, read(self.data, physical+4, 4), "r")
        self.windows.append((zero, zero+4))
        self.f.mem.map(HEAP_CTRL, struct.pack("<2I", HEAP, HEAP_CTRL), "rw")
        self.f.mem.map(HEAP, struct.pack("<2I", 0, HEAP_BYTES//16)+bytes(HEAP_BYTES-8), "rw")
        vg_ctx, trace = self.native(rt(0x91638874), (0,), thumb=False)
        reg = self.f.mem.read(vg_ctx+1120, 4, 0)
        assert_equal(self.f.mem.read(reg+1548, 4, 0), 1, "stock resource registry reference")
        assert_equal(self.f.mem.read(vg_ctx+180, 4, 0), 5120, "original OpenVG matrix mode")
        pair, target = self.bind_display(vg_ctx)
        return vg_ctx, reg, pair[0], {"context": h(vg_ctx), "registry": h(reg), "creator_steps": len(trace),
                                       "bound_stock_surface": target}

    def bind_display(self, context):
        data = self.data
        state, sizes, _ = plan_pool(data)
        pool, _ = addresses(data, state, sizes)
        pair, _ = select_pair(data, pool, 0)
        attrs, _ = serialize(data, pair)
        pair, _ = surface(data, attrs)
        (width, height, bpp), _ = stock_config(data)
        desc, _ = native(data, width, height, bpp, pair)
        bound, evidence = bind(data, desc, bpp, pair, 0, command_state=True, context=context)
        for address, payload in bound.items():
            if address in (0x20002000, 0x20006000):
                continue  # original binder's synthetic CPU-only outer handles
            try:
                region, start = self.f.mem.access(address, len(payload), "w", 0)
            except ProbeFault:
                self.f.mem.map(address, payload, "rw")
            else:
                region.data[start:start+len(payload)] = payload
        return pair, evidence

    def font_aux(self, vg_ctx, registry):
        # Original VFONT auxiliary constructor invokes the registered OpenVG
        # paint bridge and native allocator. CPU heap backing remains local.
        base_ctx = next(region for region in self.f.mem.regions if region.base == CONTEXT)
        base_ctx.data.extend(bytes(8812-len(base_ctx.data)))  # stock constructor at 0x915CB2FE
        for a, b in ((0x915CF85E, 0x915CF8A2), (0x915CF8AE, 0x915CF8FC),
                     (0x915CF90C, 0x915CF912), (0x915CF50E, 0x915CF51A),
                     (0x915CF2E4, 0x915CF408), (0x915CDBFA, 0x915CDC4A),
                     (0x915CDB50, 0x915CDBA6), (0x915CDBAE, 0x915CDBCC),
                     (0x915CB4EC, 0x915CB570), (0x915CB578, 0x915CB63C)):
            self.code(a, b)
        for a, n in ((0x915CDBA6, 8), (0x915CF908, 4), (0x915CB570, 8)):
            self.literal(a, n)
        self.f.put(CONTEXT, 0x9030DAC1)
        self.f.put(CONTEXT+28, 1024)
        status, trace = self.native(rt(0x915CF85E), (CONTEXT,))
        assert_equal(status, 0, "stock VFONT OpenVG auxiliary initialization")
        aux = self.f.mem.read(CONTEXT+8672, 4, 0)
        paint = self.f.mem.read(aux, 4, 0)
        assert HEAP <= paint < HEAP+HEAP_BYTES-1036
        assert_equal(self.f.mem.read(paint, 4, 0), 6912, "stock color paint subtype")
        assert_equal(self.f.mem.read(registry+1540, 4, 0), 1, "registered native paint")
        assert_equal(self.f.mem.read(vg_ctx+1112, 4, 0), 0, "no stock VG errors")
        return {"aux": h(aux), "paint": h(paint), "steps": len(trace)}

    def select_surface(self, width, height):
        self.f.mem.map(SURFACE, struct.pack("<5i", 5, width, height, 0, 0), "r")
        status, trace = self.native(rt(0x915CB4EC), (CONTEXT, SURFACE))
        assert_equal(status, 0, "actual INFO surface selector succeeds")
        assert_equal([self.f.mem.read(CONTEXT+x, 4, 0) for x in (168, 172, 176, 180, 184, 188)],
                     [SURFACE, 5, width, abs(height), 0, 0], "stock type five has no direct CPU framebuffer pointer")
        return {"type": 5, "width": width, "height": abs(height), "steps": len(trace), "direct_pixels": None}

    def create_glyph_handle(self, registry):
        for a, b in ((0x915CFE70, 0x915CFE80), (0x91627544, 0x916275BC),
                     (0x916410D0, 0x9164113C), (0x91643138, 0x91643164)):
            self.code(a, b)
        self.literal(0x9162711C)
        rc, trace = self.native(rt(0x915CFE70), (CONTEXT, FONT_DESC))
        handle = self.f.mem.read(FONT_DESC+48, 4, 0)
        assert_equal(rc, 0, "native HIF renderer attaches VG font")
        assert_equal(self.f.mem.read(registry+2576, 4, 0), 1, "registered native GPU font")
        assert_equal(self.f.mem.read(handle+4, 4, 0), 128, "stock VG font glyph capacity")
        return {"gpu_font": h(handle), "steps": len(trace)}

    def image(self, width, height):
        # Execute the actual renderer callsite, picking format/size only
        # from its previously verified incoming descriptor extent.
        for a, b in ((0x9163CB24, 0x9163CB74), (0x9162632C, 0x91626448),
                     (0x9164C30C, 0x9164C410), (0x9164BF8C, 0x9164C010),
                     (0x9161B200, 0x9161B290), (0x9163F5F8, 0x9163F654), (0x9163F684, 0x9163F6B4),
                     (0x9164F920, 0x9164F978), (0x9164F9CC, 0x9164FB54), (0x91642F3C, 0x91642F64)):
            self.code(a, b)
        for literal in (0x91627120, 0x9164C5F4, 0x9164FCE0, 0x9164FCE4):
            self.literal(literal)
        table = u32(self.data, 0x91627120)
        self.f.mem.map(table, read(self.data, 0x915C70C0+table-0x1003CD60, 16), "r")
        bytes_per_pixel = self.f.mem.read(table+1, 1, 0)//8
        assert_equal(bytes_per_pixel, 4, "stock format-1 bytes/pixel")
        slots, allocate_steps = self.command_slots()
        # Preserve the actual stock call arguments at the clear boundary.
        args = (PARAM, POSITION, CONTEXT, width)
        regs = list(args)+[0]*9+[SP, RETURN]
        self.f.put(SP, height & 0xFFFFFFFF)
        self.f.put(SP+4, SURFACE)
        cpu, arm, trace = run_cpu(self.f.mem, regs, rt(0x9163CB24), rt(0x9161D288), tuple(self.windows),
                                  limit=LIMIT, wall_seconds=SECONDS, thumb=False, vfp=True)
        clear = [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(4)]
        assert_equal(clear, [COMMAND_BASE+3*SLOT_BYTES, width*4, abs(height), 0],
                     "native GPU clear args for allocated image separate from command slots")
        self.prepare_clear(clear)
        handle, full = self.native(rt(0x9163CB24), args, thumb=False, stop=rt(0x9163CB74))
        assert HEAP <= handle < HEAP+HEAP_BYTES-56
        assert_equal(full.count(rt(0x9161D288)), 1, "one actual queued clear for the full image")
        ib = self.f.mem.read(handle, 4, 0)
        assert_equal([self.f.mem.read(ib+n*4, 4, 0) for n in range(5)],
                     [width, abs(height), width*4, 32, clear[0]], "original image descriptor and pitch")
        pixels = self.f.get(clear[0], clear[1]*clear[2])
        assert_equal(pixels, b"\xA5"*len(pixels), "host aggregate has not been cleared by a device model")
        ring = self.f.get(RING, 16)
        command_count = struct.unpack_from("<I", ring, 8)[0]
        assert_equal(command_count, 59, "exact stock clear word count")
        payload = self.f.get(slots[0], command_count*4)
        declared = struct.unpack(f"<{command_count}I", payload)
        packet = declared.index(0x48000001)
        assert_equal(declared[packet+1], clear[0], "stock packet carries the actual image address")
        rectangle = declared.index(0x48310004)
        assert_equal(declared[rectangle+1:rectangle+5], (0, 0, ((width-1)<<16)|(abs(height)-1), 1),
                     "stock clear packet contains the allocated extent")
        control = self.device_boundary(slots, ring, declared)
        assert_equal(self.f.mem.read(handle+20, 4, 0), 1, "stock VG image format")
        return {"format": 1, "image_handle": h(handle), "allocator_call": loc(0x9163CB70),
                "clear_rom": loc(0x9161D288), "ram": h(clear[0]),
                "pitch": clear[1], "height": clear[2], "color": clear[3], "steps_to_clear": len(trace),
                "full_image_instructions": len(full), "command_slots": [h(x) for x in slots],
                "command_allocator_steps": allocate_steps, "queued_words": [h(w) for w in declared],
                "independent_captured_submission": control, "unchanged_pixels_sha256": hashlib.sha256(pixels).hexdigest()}

    def command_slots(self):
        blank, _ = load_base(self.data)
        self.f.mem.map(MEMPOOL, blank, "rw")
        for a, b in ((0x9161F160, 0x9161F204), (0x91613880, 0x91613894)):
            self.code(a, b)
        for a in (0x91614578, 0x9161F278, 0x9161F27C):
            self.literal(a)
        self.f.mem.map(SLOT_TABLE, bytes(12), "rw")
        self.f.mem.map(0x10128BD4, bytes(52), "rw")
        self.f.mem.map(0x10138DCC, bytes(4), "rw")
        rc, trace = self.native(rt(0x9161F160), thumb=False, stop=rt(0x9161F204), preserved={6: GPU})
        assert_equal(rc, 1, "native command allocation succeeds")
        slots = struct.unpack("<3I", self.f.get(SLOT_TABLE, 12))
        assert_equal(slots, tuple(COMMAND_BASE+i*SLOT_BYTES for i in range(3)), "native command slot allocation")
        self.f.mem.map(slots[0], bytes(SLOT_BYTES*3), "rw")
        return slots, len(trace)

    def prepare_clear(self, clear):
        for a, b in ((0x9161D288, 0x9161D698), (0x9161F36C, 0x9161F424), (0x9161F48C, 0x9161F4BC),
                     (0x9161F61C, 0x9161F648), (0x9164F41C, 0x9164F42C),
                     (0x916528C8, 0x916528CC), (0x9164F4D4, 0x9164F504)):
            self.code(a, b)
        for a in (0x9161F270, 0x9161F648, 0x9161F650, 0x9164F6C4, 0x9161C8B4):
            self.literal(a)
        aperture, _ = gpu_static(self.data)
        state, _ = initialize(self.data, aperture)
        self.f.mem.map(DEV, state, "r")
        self.f.mem.map(clear[0], b"\xA5"*(clear[1]*clear[2]), "rw")

    def device_boundary(self, slots, ring, words):
        for a, b in ((0x916185D8, 0x916185EC), (0x91613764, 0x91613774), (0x9164F74C, 0x9164F764)):
            self.code(a, b)
        for a in (0x91617688, 0x9164F764):
            self.literal(a)
        try:
            self.native(rt(0x916185D8), thumb=False)
        except ProbeFault as exc:
            expected = f"unmapped/protected memory at 0xA1100020 (4 bytes), PC={h(rt(0x9164F754))}"
            assert_equal(str(exc), expected, "unmodeled stock hardware status register traps")
        else:
            raise ProbeFault("unmodeled hardware incorrectly accepted a GPU command")
        captured = submit(self.data, struct.pack("<3I", *slots), ring, words,
                          aperture=0xA1100000, command_memory=0)
        return {"unmodeled_status": "0xA1100020", "status_rom": loc(0x9164F754),
                "captured_registers_ready_fixture": captured["writes"]}

    def route_glyph(self, font, content):
        # Same actual line data and position. Stop at the real OpenVG glyph
        # entry, before an unverified painter may change image or display.
        self.code(0x902259D4, 0x902259D8, gui=False)
        self.literal(0x902259D8, gui=False)
        for a, b in ((0x915CB78A, 0x915CB7BE), (0x915CB6F4, 0x915CB78A), (0x915CD4E0, 0x915CD516)):
            self.code(a, b)
        self.f.put(SP, 0)
        first = content[0]
        regs = [CONTEXT, PARAM, POSITION, 0]+[0]*9+[SP, RETURN|1]
        cpu, arm, trace = run_cpu(self.f.mem, regs, 0x902F8C28, rt(0x915CFC66), tuple(self.windows),
                                  limit=LIMIT, vfp=True, wall_seconds=SECONDS)
        selector = cpu.reg_read(arm.UC_ARM_REG_R1)
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_R0), CONTEXT, "correct text context enters VG glyph path")
        assert_equal(selector, int(reference_glyph(font, first)["glyph_offset"], 16),
                     "native first stock glyph offset matches independent HIF parser")
        assert_equal(trace.count(rt(0x915CB724)), 1, "type-five dispatcher used OpenVG, not software raster")
        return {"text_unit": ord(first), "hif_offset": h(selector), "steps": len(trace),
                "openvg_entry": loc(0x915CFC66)}


def verify(data):
    seeded = []
    font, evidence = native_layout(data, profiles=seeded)
    case = evidence["captions"][-1]
    assert_equal(case["text"][0], "О", "case is the real localized lens warning")
    widget, metadata, _ = seeded[-1]
    parameters, style = stock_parameters(data, widget, metadata, case["scale_16_16"])
    fixture, windows, _, _ = paragraph(data, font, case, parameters)
    actual = Run(data, fixture, windows)
    ctx, reg, target, bootstrap = actual.context()
    glyph_aux = actual.font_aux(ctx, reg)
    selected_surface = actual.select_surface(*style["expanded_renderer_size"])
    font_handle = actual.create_glyph_handle(reg)
    image = actual.image(*style["expanded_renderer_size"])
    glyph = actual.route_glyph(font, case["text"])
    return {"image": {"size": SIZE, "sha256": SHA256}, "style": style,
            "bootstrap": bootstrap, "native_aux": glyph_aux, "surface": selected_surface,
            "native_font": font_handle, "stock_image": image, "first_glyph_route": glyph, "target": h(target),
            "limits": {"instructions_per_new_slice": LIMIT, "seconds_per_new_slice": SECONDS,
                       "device_executes_commands": False, "pixels_produced": False,
                       "glyph_dispatch_continued": False, "physical_display": False}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    with args.firmware.open("rb") as stream:
        try:
            print(json.dumps(verify(stream.read(SIZE+1)), indent=2))
        except (ProbeFault, ValueError) as exc:
            parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
